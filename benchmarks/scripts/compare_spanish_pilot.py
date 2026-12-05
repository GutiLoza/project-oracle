"""Capture matched Spanish pilot answers and benchmark an isolated candidate."""

import argparse
import hashlib
import http.client
import json
from pathlib import Path
import signal
import subprocess
import time

import deployed_http_benchmark as http_bench
from loopback_smoke import (
    exit_on_signal, get_json, guest_resources, listeners, proc_fields, raise_timeout,
    server_command, stop_process, stream_chat, verify_chat, wait_until_ready,
)


def capture(args):
    if listeners() != ["127.0.0.1:8080"] or get_json("/health")["status"] != "ok":
        raise RuntimeError("Oracle loopback service is not healthy")
    props = get_json("/props")
    model_filename = Path(props["model_path"]).name
    template_hash = hashlib.sha256(props["chat_template"].encode()).hexdigest()
    if model_filename != args.model_name or template_hash != args.template_sha256:
        raise RuntimeError("Model or chat template differs from the selected revision")
    if (props["total_slots"], props["default_generation_settings"]["n_ctx"]) != (1, 2048):
        raise RuntimeError("Unexpected runtime context or slot count")
    dataset_bytes = args.dataset.read_bytes()
    pilot = json.loads(dataset_bytes)
    if args.system_prompt:
        system_text = args.system_prompt.read_text(encoding="utf-8").strip()
        system_prompt_id = args.system_prompt.stem
    else:
        system_text = pilot.get("system_prompt", "")
        system_prompt_id = "dataset-default"
    if not system_text.strip():
        raise ValueError("Supply a nonempty --system-prompt for a dataset without an embedded persona.")
    system = {"role": "system", "content": system_text}
    first = [{"role": "user", "content": pilot["prompts"][0]["prompt"]}]
    rendered = [
        get_json("/apply-template", {
            "messages": [system, *first],
            **options,
        })["prompt"]
        for options in (
            {},
            {"chat_template_kwargs": {"enable_thinking": False}},
            {"chat_template_kwargs": {"enable_thinking": True}},
        )
    ]
    if rendered[0] != rendered[1] or rendered[0] == rendered[2]:
        raise RuntimeError("Default chat prompt differs from explicit non-thinking mode")

    model_id = get_json("/v1/models")["data"][0]["id"]
    with (args.output / "pilot.jsonl").open("x", encoding="utf-8") as output:
        http_bench.add_record(output, {
            "type": "run",
            "at": http_bench.timestamp(),
            "model": model_filename,
            "template_sha256": template_hash,
            "pilot": pilot["name"],
            "dataset_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
            "system_prompt_id": system_prompt_id,
            "system_prompt_sha256": hashlib.sha256(system_text.encode()).hexdigest(),
            "temperature": 0.7,
            "cache_prompt": False,
            "seed": pilot["seed"],
            "max_tokens": pilot["max_tokens"],
        })
        for item in pilot["prompts"]:
            started = time.monotonic()
            try:
                result = stream_chat(
                    model_id, messages=[system, {"role": "user", "content": item["prompt"]}],
                    max_tokens=pilot["max_tokens"], seed=pilot["seed"],
                )
                http_bench.add_record(output, {
                    "type": "answer", "id": item["id"], "prompt": item["prompt"], "result": result,
                })
                verify_chat(result, max_tokens=pilot["max_tokens"])
            except (OSError, http.client.HTTPException, KeyError, ValueError, RuntimeError) as error:
                http_bench.add_record(output, {
                    "type": "error", "id": item["id"], "prompt": item["prompt"],
                    "elapsed_s": time.monotonic() - started,
                    "error": {"type": type(error).__name__, "message": str(error)},
                })
                raise
            print(f"{model_filename} answered {item['id']}", flush=True)


def run_candidate(args):
    if listeners():
        raise RuntimeError("Stop the resident Oracle model before starting the candidate")
    report = {"guest_before": guest_resources(), "status": "failed"}
    try:
        with (args.output / "candidate-server.log").open("x") as log:
            started = time.monotonic()
            process = subprocess.Popen(
                server_command(args.server, args.model), stdout=log, stderr=subprocess.STDOUT
            )
            try:
                report["startup_ready_s"] = wait_until_ready(process, started)
                capture(args)

                def process_status():
                    if process.poll() is not None:
                        raise RuntimeError(f"Candidate server exited: {process.returncode}")
                    return process.pid, 0

                http_bench.run(argparse.Namespace(
                    output=args.output / "warm-http.jsonl",
                    template_sha256=args.template_sha256,
                    repetitions=5,
                    start_repetition=1,
                ), process_status=process_status)
                report["candidate_process_kib"] = proc_fields(
                    Path(f"/proc/{process.pid}/smaps_rollup"), {"Rss", "Pss", "Swap"}
                )
                report["guest_with_candidate"] = guest_resources()
            finally:
                stop_process(process)
                report["server_exit_code"] = process.returncode
        report["listeners_after"] = listeners()
        if report["listeners_after"]:
            raise RuntimeError("Candidate listener remained after shutdown")
        report["status"] = "passed"
    finally:
        report["guest_after"] = guest_resources()
        (args.output / "candidate-smoke.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--system-prompt", type=Path, help="Override the dataset's persona prompt")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--model-name", required=True)
    parser.add_argument("--template-sha256", required=True)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--model", type=Path)
    args = parser.parse_args()
    if bool(args.server) != bool(args.model):
        parser.error("Supply both --server and --model to run an isolated candidate.")
    signal.signal(signal.SIGALRM, raise_timeout)
    signal.signal(signal.SIGHUP, exit_on_signal)
    signal.signal(signal.SIGTERM, exit_on_signal)
    args.output.mkdir(mode=0o700)
    if args.server:
        run_candidate(args)
    else:
        capture(args)
