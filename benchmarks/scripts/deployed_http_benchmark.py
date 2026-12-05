"""Measure sequential capped chat streams against the running Oracle service."""

import argparse
from datetime import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import signal
import subprocess
import time

from loopback_smoke import (
    get_json, guest_resources, listeners, proc_fields, raise_timeout, stream_chat,
    verify_chat,
)


SERVICE = "oracle-inference.service"
CAPS = (32, 64, 128)
SEED = 42
MESSAGES = [
    {"role": "system", "content": "Eres Oracle, un personaje de Minecraft."},
    {
        "role": "user",
        "content": (
            "Escribe una historia ficticia en español de por lo menos 250 palabras. "
            "Narra cómo dos mineros se pierden en una cueva durante una tormenta, "
            "encuentran un puente de madera y deciden si cruzarlo. Empieza en plena "
            "acción, incluye diálogo y evita títulos o listas."
        ),
    },
]


def timestamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def service_process():
    output = subprocess.check_output(
        ["systemctl", "show", SERVICE, "-p", "MainPID", "-p", "NRestarts", "-p", "ActiveState"],
        text=True,
    )
    props = dict(line.split("=", 1) for line in output.splitlines())
    if props["ActiveState"] != "active" or int(props["MainPID"]) <= 0:
        raise RuntimeError("Oracle inference service is inactive")
    return int(props["MainPID"]), int(props["NRestarts"])


def sample(pid):
    stat = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
    cpu = [int(value) for value in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    return {
        **guest_resources(),
        "rss_kib": proc_fields(Path("/proc") / str(pid) / "status", {"VmRSS"})["VmRSS"],
        "guest_cpu_ticks": sum(cpu),
        "idle_or_iowait_ticks": cpu[3] + cpu[4],
        "server_cpu_ticks": int(stat[11]) + int(stat[12]),
    }


def utilization(before, after, elapsed):
    total = after["guest_cpu_ticks"] - before["guest_cpu_ticks"]
    idle = after["idle_or_iowait_ticks"] - before["idle_or_iowait_ticks"]
    server_ticks = after["server_cpu_ticks"] - before["server_cpu_ticks"]
    return {
        "guest_busy_percent": 100 * (total - idle) / total if total else None,
        "server_cpu_seconds": server_ticks / os.sysconf("SC_CLK_TCK"),
        "server_mean_vcpus": server_ticks / os.sysconf("SC_CLK_TCK") / elapsed,
        "guest_swap_in_pages": after["pswpin"] - before["pswpin"],
        "guest_swap_out_pages": after["pswpout"] - before["pswpout"],
    }


def add_record(output, record):
    output.write(json.dumps(record, ensure_ascii=False) + "\n")
    output.flush()


def run(args, process_status=service_process):
    pid, restarts = process_status()
    if listeners() != ["127.0.0.1:8080"] or get_json("/health")["status"] != "ok":
        raise RuntimeError("Oracle loopback service is not healthy")
    props = get_json("/props")
    context = props["default_generation_settings"]["n_ctx"]
    template_hash = hashlib.sha256(props["chat_template"].encode()).hexdigest()
    if (props["total_slots"], context, template_hash) != (1, 2048, args.template_sha256):
        raise RuntimeError("Oracle service settings changed")
    model = get_json("/v1/models")["data"][0]["id"]
    with args.output.open("x", encoding="utf-8") as output:
        add_record(output, {
            "type": "run",
            "at": timestamp(),
            "model": Path(props["model_path"]).name,
            "build": props["build_info"],
            "template_sha256": template_hash,
            "context": context,
            "slots": props["total_slots"],
            "generation_threads": 4,
            "requested_completion_caps": list(CAPS),
            "repetitions_per_cap": args.repetitions,
            "temperature": 0.7,
            "cache_prompt": False,
            "seed": SEED,
            "client_deadline_s": 25,
            "inter_request_pause_s": 1,
            "messages": MESSAGES,
        })
        for repetition in range(args.start_repetition, args.start_repetition + args.repetitions):
            offset = (repetition - 1) % len(CAPS)
            for cap in CAPS[offset:] + CAPS[:offset]:
                if process_status() != (pid, restarts):
                    raise RuntimeError("Oracle inference process changed during the run")
                at = timestamp()
                before = sample(pid)
                started = time.monotonic()
                result = {}
                error = None
                try:
                    result = stream_chat(model, messages=MESSAGES, max_tokens=cap, seed=SEED)
                    verify_chat(result, max_tokens=cap)
                except (OSError, http.client.HTTPException, KeyError, ValueError, RuntimeError) as exc:
                    error = {"type": type(exc).__name__, "message": str(exc)}
                elapsed = time.monotonic() - started
                after = sample(pid)
                add_record(output, {
                    "type": "request",
                    "at": at,
                    "repetition": repetition,
                    "requested_cap": cap,
                    "client_elapsed_s": elapsed,
                    "result": result,
                    "error": error,
                    "guest_before": before,
                    "guest_after": after,
                    "resource_delta": utilization(before, after, elapsed),
                })
                generated = result.get("usage", {}).get("completion_tokens")
                print(
                    f"repetition={repetition} cap={cap} generated={generated} "
                    f"elapsed={elapsed:.3f}s error={error}",
                    flush=True,
                )
                if error:
                    raise RuntimeError(f"Stopped after failed request: {error['type']}")
                time.sleep(1)
        if process_status() != (pid, restarts):
            raise RuntimeError("Oracle inference process changed during the run")
        add_record(output, {"type": "complete", "at": timestamp(), "guest_after": sample(pid)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--template-sha256", required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--start-repetition", type=int, default=1)
    args = parser.parse_args()
    if args.repetitions < 1 or args.start_repetition < 1:
        parser.error("Repetition count and starting number must be positive")
    signal.signal(signal.SIGALRM, raise_timeout)
    run(args)
