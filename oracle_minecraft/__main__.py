"""Run the vanilla Java console adapter under the Minecraft service account."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import signal
import sys
import threading

from .engine import Oracle
from .inference import Inference
from .chat import tellraw


CHAT_LINE = re.compile(
    rb"\[(?:[0-9]{2}:){2}[0-9]{2}\] \[Server thread/INFO\]: "
    rb"(?:\[Not Secure\] )?<([a-zA-Z0-9_]{1,16})> ([^\r\n]*)\r?\n"
)


def player_chat(line):
    match = CHAT_LINE.fullmatch(line)
    if match:
        try:
            return match[1].decode("ascii"), match[2].decode("utf-8")
        except UnicodeDecodeError:
            pass
    return None


def chat_command(player, text):
    return (tellraw(player, text) + "\n").encode("utf-8")


def report(**event):
    print(json.dumps({"oracle": event}), file=sys.stderr, flush=True)


async def run(command, socket_path):
    inference = Inference(socket_path)
    read_fd, write_fd = os.pipe()
    os.set_blocking(write_fd, False)
    atomic_bytes = os.fpathconf(write_fd, "PC_PIPE_BUF")
    # Closing or signaling the adapter asks Minecraft to save and stop via its console.
    try:
        child = await asyncio.create_subprocess_exec(
            *command,
            stdin=read_fd,
            stdout=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
    except BaseException:
        os.close(write_fd)
        raise
    finally:
        os.close(read_fd)
    loop = asyncio.get_running_loop()
    stopping = False
    shutdown_task = None

    def write_console(line):
        try:
            # A complete write to the pipe or an immediate failure, with no deferred reply.
            return os.write(write_fd, line) == len(line)
        except (BlockingIOError, BrokenPipeError):
            return False

    def send(player, text, deadline):
        line = chat_command(player, text)
        return not stopping and len(line) <= atomic_bytes and loop.time() < deadline and write_console(line)

    oracle = Oracle(inference, send, report)

    async def shutdown():
        while child.returncode is None and not write_console(b"stop\n"):
            await asyncio.sleep(0.05)
        await oracle.close()

    def stop():
        nonlocal stopping, shutdown_task
        if not stopping:
            stopping = True
            shutdown_task = asyncio.create_task(shutdown())

    async def relay_operator(command_line):
        if len(command_line) > atomic_bytes:
            report(event="operator_command_too_long")
            return
        while not stopping and child.returncode is None and not write_console(command_line):
            await asyncio.sleep(0.05)

    def read_operator():
        # Read the descriptor directly so shutdown never contends for Python's stdin lock.
        buffered = b""
        try:
            while chunk := os.read(sys.stdin.fileno(), 4096):
                *lines, remainder = chunk.split(b"\n")
                for line in lines:
                    if buffered is not None and not loop.is_closed():
                        command_line = buffered + line + b"\n"
                        future = asyncio.run_coroutine_threadsafe(relay_operator(command_line), loop)
                        future.result()
                    buffered = b""
                if buffered is not None:
                    buffered += remainder
                    if len(buffered) >= atomic_bytes:
                        buffered = None
        except (OSError, RuntimeError):
            return

    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop)
    threading.Thread(target=read_operator, name="minecraft-console-input", daemon=True).start()
    try:
        await relay_output(child.stdout, oracle, sys.stdout.buffer)
        status = await child.wait()
        return status if status >= 0 else 128 - status
    finally:
        stopping = True
        await oracle.close()
        if shutdown_task:
            shutdown_task.cancel()
            await asyncio.gather(shutdown_task, return_exceptions=True)
        if child.returncode is None:
            write_console(b"stop\n")
        os.close(write_fd)
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.remove_signal_handler(signum)


async def relay_output(stdout, oracle, output):
    # Mirror stdout unchanged. Only retain a bounded prefix of any incomplete log line.
    buffered = b""
    for_clock = asyncio.get_running_loop().time
    while chunk := await stdout.read(8192):
        started = for_clock()
        *lines, remainder = chunk.split(b"\n")
        for line in lines:
            if buffered is not None:
                chat = player_chat(buffered + line + b"\n")
                if chat:
                    oracle.submit(*chat, started)
            buffered = b""
        if buffered is not None:
            buffered += remainder
            if len(buffered) > 4096:
                buffered = None
        output.write(chunk)
        output.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inference-socket", required=True, type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply the Minecraft launch command after --")
    return asyncio.run(run(command, args.inference_socket))


if __name__ == "__main__":
    raise SystemExit(main())
