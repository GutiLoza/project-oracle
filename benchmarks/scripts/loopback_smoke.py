"""Verify one local llama.cpp process with a pinned GGUF and a synthetic chat."""

import argparse
import hashlib
import http.client
import json
from pathlib import Path
import signal
import subprocess
import time


HOST = "127.0.0.1"
PORT = 8080
MESSAGES = [
    {"role": "system", "content": "Eres Oracle, un personaje de Minecraft."},
    {"role": "user", "content": "Responde con exactamente esta frase: Hola, minero."},
]


def listeners():
    output = subprocess.check_output(
        ["ss", "-H", "-ltn", "sport = :8080"], text=True
    )
    return [line.split()[3] for line in output.splitlines()]


def read_json(path, body=None):
    connection = http.client.HTTPConnection(HOST, PORT, timeout=3)
    try:
        if body is None:
            connection.request("GET", path)
        else:
            connection.request(
                "POST", path, json.dumps(body), {"Content-Type": "application/json"}
            )
        response = connection.getresponse()
        return response.status, json.load(response)
    finally:
        connection.close()


def get_json(path, body=None):
    status, payload = read_json(path, body)
    if status != 200:
        raise RuntimeError(f"{path} returned HTTP {status}: {payload}")
    return payload


def wait_until_ready(process, started):
    while time.monotonic() - started < 90:
        if process.poll() is not None:
            raise RuntimeError(f"Server exited during startup: {process.returncode}")
        try:
            status, payload = read_json("/health")
            if status == 200 and payload.get("status") == "ok":
                return time.monotonic() - started
            if status != 503:
                raise RuntimeError(f"Unexpected /health response: {status}, {payload}")
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(0.1)
    raise TimeoutError("Server did not become ready within 90 seconds")


def raise_timeout(_signum, _frame):
    raise TimeoutError("Request exceeded its client deadline")


def exit_on_signal(signum, _frame):
    raise SystemExit(128 + signum)


def stream_chat(model_id, *, messages=MESSAGES, max_tokens=128, seed=None, deadline_s=25):
    payload = {
        "model": model_id,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_tokens": max_tokens,
        "temperature": 0.7,
        "cache_prompt": False,
    }
    if seed is not None:
        payload["seed"] = seed
    content = []
    reasoning = []
    first_content = None
    timings = {}
    usage = {}
    finish = None
    done = False
    connection = http.client.HTTPConnection(HOST, PORT, timeout=deadline_s)
    signal.setitimer(signal.ITIMER_REAL, deadline_s)
    started = time.monotonic()
    try:
        connection.request(
            "POST", "/v1/chat/completions", json.dumps(payload),
            {"Content-Type": "application/json", "Accept": "text/event-stream"},
        )
        response = connection.getresponse()
        if response.status != 200 or not response.getheader("Content-Type", "").startswith(
            "text/event-stream"
        ):
            raise RuntimeError(f"Expected a text event stream, got HTTP {response.status}")
        for line in response:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                done = True
                break
            event = json.loads(data)
            if "error" in event:
                raise RuntimeError(f"Stream error: {event['error']}")
            timings = event.get("timings") or timings
            usage = event.get("usage") or usage
            for choice in event.get("choices", []):
                finish = choice.get("finish_reason") or finish
                delta = choice.get("delta", {})
                if fragment := delta.get("content"):
                    if first_content is None:
                        first_content = time.monotonic() - started
                    content.append(fragment)
                if fragment := delta.get("reasoning_content"):
                    reasoning.append(fragment)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        connection.close()
    result = {
        "ttft_s": first_content,
        "end_to_end_s": time.monotonic() - started,
        "finish_reason": finish,
        "done": done,
        "response": "".join(content),
        "reasoning_content_chars": sum(map(len, reasoning)),
        "timings": timings,
        "usage": usage,
    }
    return result


def proc_fields(path, keys):
    fields = {}
    for line in path.read_text().splitlines():
        words = line.split()
        if words and (name := words[0].rstrip(":")) in keys:
            fields[name] = int(words[1])
    return fields


def guest_resources():
    return {
        "available_kib": proc_fields(Path("/proc/meminfo"), {"MemAvailable"})["MemAvailable"],
        **proc_fields(Path("/proc/vmstat"), {"pswpin", "pswpout"}),
    }


def verify_chat(result, *, max_tokens=128):
    if not result["done"] or not result["finish_reason"] or result["ttft_s"] is None:
        raise RuntimeError("Incomplete or empty chat stream")
    if result["reasoning_content_chars"] or "<think>" in result["response"]:
        raise RuntimeError("The response emitted reasoning")
    if result["timings"].get("cache_n") != 0:
        raise RuntimeError("The response did not confirm zero reused prompt tokens")
    if not 0 < result["usage"]["completion_tokens"] <= max_tokens:
        raise RuntimeError("Completion token count fell outside the request bounds")


def stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def server_command(server, model):
    return [
        str(server.resolve(strict=True)), "--model", str(model.resolve(strict=True)),
        "--host", HOST, "--port", str(PORT), "--threads", "4", "--threads-batch", "4",
        "--ctx-size", "2048", "--n-predict", "128", "--temp", "0.7", "--parallel", "1",
        "--n-gpu-layers", "0", "--fit", "off", "--jinja", "--reasoning", "off",
        "--no-cache-prompt", "--cache-ram", "0", "--sleep-idle-seconds", "-1",
        "--offline", "--no-agent", "--no-webui", "--cors-origins", "localhost",
    ]


def run(args):
    if listeners():
        raise RuntimeError("Port 8080 is already occupied")
    args.report_dir.mkdir(mode=0o700)
    command = server_command(args.server, args.model)
    report = {"guest_before": guest_resources(), "requests": [], "status": "failed"}
    try:
        with (args.report_dir / "server.log").open("x") as log:
            started = time.monotonic()
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
            try:
                report["startup_ready_s"] = wait_until_ready(process, started)
                report["listeners_while_running"] = listeners()
                if report["listeners_while_running"] != [f"{HOST}:{PORT}"]:
                    raise RuntimeError("The HTTP listener did not match the IPv4 loopback configuration")
                props = get_json("/props")
                report["slots"] = props["total_slots"]
                report["context"] = props["default_generation_settings"]["n_ctx"]
                if (report["slots"], report["context"]) != (1, 2048):
                    raise RuntimeError("The server reported a different context or slot count")
                template = props["chat_template"]
                report["template_sha256"] = hashlib.sha256(template.encode()).hexdigest()
                if report["template_sha256"] != args.template_sha256:
                    raise RuntimeError("Embedded template differs from publisher metadata")
                prompt = get_json("/apply-template", {"messages": MESSAGES})["prompt"]
                explicit = get_json(
                    "/apply-template",
                    {"messages": MESSAGES, "chat_template_kwargs": {"enable_thinking": False}},
                )["prompt"]
                enabled = get_json(
                    "/apply-template",
                    {"messages": MESSAGES, "chat_template_kwargs": {"enable_thinking": True}},
                )["prompt"]
                report["default_renders_without_thinking"] = prompt == explicit and prompt != enabled
                if not report["default_renders_without_thinking"]:
                    raise RuntimeError("The default chat render did not match non-thinking mode")
                report["rendered_prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
                model_id = get_json("/v1/models")["data"][0]["id"]
                for _ in range(2):
                    result = stream_chat(model_id)
                    report["requests"].append(result)
                    verify_chat(result)
                report["model_process"] = proc_fields(
                    Path(f"/proc/{process.pid}/smaps_rollup"), {"Rss", "Pss", "Swap"}
                )
                report["guest_with_model"] = guest_resources()
            finally:
                stop_process(process)
                report["server_exit_code"] = process.returncode
        report["listeners_after"] = listeners()
        if report["listeners_after"]:
            raise RuntimeError("Port 8080 remained occupied after the smoke process stopped")
        report["status"] = "passed"
    finally:
        report["guest_after"] = guest_resources()
        (args.report_dir / "smoke.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--template-sha256", required=True)
    parser.add_argument("--report-dir", required=True, type=Path)
    signal.signal(signal.SIGALRM, raise_timeout)
    signal.signal(signal.SIGHUP, exit_on_signal)
    signal.signal(signal.SIGTERM, exit_on_signal)
    run(parser.parse_args())
