"""Capture matched Spanish pilot answers and benchmark an isolated candidate."""

import argparse
import hashlib
import http.client
import json
from pathlib import Path
import signal
import subprocess
import sys
import time

import deployed_http_benchmark as http_bench
from loopback_smoke import (
    exit_on_signal, get_json, guest_resources, listeners, proc_fields, raise_timeout,
    server_command, stop_process, stream_chat, verify_chat, wait_until_ready,
)


def load_evidence(path, prompts):
    if path is None:
        return {}, None
    encoded = path.read_bytes()
    evidence = json.loads(encoded)
    prompt_ids = {item["id"] for item in prompts}
    if (not isinstance(evidence, dict) or not evidence or evidence.keys() - prompt_ids
            or any(not isinstance(fact, str) or not 0 < len(fact.strip()) <= 512 for fact in evidence.values())):
        raise ValueError("Evidence must map known prompt IDs to reviewed notes of up to 512 characters")
    return {key: fact.strip() for key, fact in evidence.items()}, hashlib.sha256(encoded).hexdigest()


def select_prompts(prompts, case_ids):
    if not case_ids:
        return prompts
    wanted = set(case_ids)
    selected = [prompt for prompt in prompts if prompt["id"] in wanted]
    if len(selected) != len(case_ids):
        raise ValueError("Each --case must be a distinct ID in the dataset")
    return selected


def make_request_plan(prompts, evidence, system_text, *, bridge_prompts, max_tokens):
    if bridge_prompts:
        root = Path(__file__).resolve().parents[2]
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from oracle_minecraft.inference import CharacterPrompt, Inference
        from oracle_minecraft.routing import detect_language

        inference = Inference(None, persona=system_text)
    plan = []
    for item in prompts:
        note = evidence.get(item["id"])
        question = item["prompt"]
        if bridge_prompts:
            route = CharacterPrompt(detect_language(question), question, note or "")
            body = json.loads(inference.request_body(route))
            messages, cap = body["messages"], body["max_tokens"]
        else:
            route = None
            instructions = f"{system_text}\n\nVerified Minecraft note: {note}" if note else system_text
            messages = [{"role": "system", "content": instructions}, {"role": "user", "content": question}]
            cap = max_tokens
        plan.append((item, messages, cap, route))
    return plan, inference.accepted_reply if bridge_prompts else None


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
    evidence, evidence_hash = load_evidence(args.evidence, pilot["prompts"])
    prompts = select_prompts(pilot["prompts"], args.case)
    if args.system_prompt:
        system_text = args.system_prompt.read_text(encoding="utf-8").strip()
        system_prompt_id = args.system_prompt.stem
    else:
        system_text = pilot.get("system_prompt", "")
        system_prompt_id = "dataset-default"
    if not system_text.strip():
        raise ValueError("Supply a nonempty --system-prompt for a dataset without an embedded persona.")
    plan, accept_reply = make_request_plan(prompts, evidence, system_text, bridge_prompts=args.bridge_prompts,
                                           max_tokens=pilot["max_tokens"])
    message_sets = [messages for _, messages, _, _ in plan]
    rendered_hash = hashlib.sha256(json.dumps(message_sets).encode()).hexdigest()
    # Exclude only the persona prefix so a persona A/B can verify all other messages.
    persona_prefix = system_text + "\n\n"
    without_persona = [
        [{**messages[0], "content": messages[0]["content"].removeprefix(persona_prefix)}, *messages[1:]]
        for messages in message_sets
    ]
    workload_hash = hashlib.sha256(json.dumps(without_persona).encode()).hexdigest()
    rendered = [
        get_json("/apply-template", {
            "messages": plan[0][1],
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
            "evidence_sha256": evidence_hash,
            "case_ids": [item["id"] for item in prompts],
            "cases_with_evidence": sum(item["id"] in evidence for item in prompts),
            "system_prompt_id": system_prompt_id,
            "system_prompt_sha256": hashlib.sha256(system_text.encode()).hexdigest(),
            "prompt_mode": "bridge" if args.bridge_prompts else "persona-only",
            "messages_sha256": rendered_hash,
            "messages_without_persona_sha256": workload_hash,
            "temperature": 0.7,
            "cache_prompt": False,
            "seed": pilot["seed"],
            "max_tokens": plan[0][2],
        })
        for item, messages, cap, route in plan:
            started = time.monotonic()
            try:
                result = stream_chat(
                    model_id, messages=messages, max_tokens=cap, seed=pilot["seed"],
                )
                row = {
                    "type": "answer", "id": item["id"], "prompt": item["prompt"], "grounded": item["id"] in evidence,
                    "result": result,
                }
                if accept_reply is not None:
                    row["bridge_accepted"] = (result["finish_reason"] == "stop"
                                              and accept_reply(route, result["response"]) is not None)
                http_bench.add_record(output, row)
                verify_chat(result, max_tokens=cap)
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

                if not args.skip_warm_http:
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
    parser.add_argument("--evidence", type=Path, help="Frozen JSON map of prompt IDs to separately reviewed facts")
    parser.add_argument("--case", action="append", help="Run one known synthetic case in dataset order. Repeat to select a subset.")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--model-name", required=True)
    parser.add_argument("--template-sha256", required=True)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--skip-warm-http", action="store_true", help="Capture quality replies without the isolated latency sweep")
    parser.add_argument("--bridge-prompts", action="store_true", help="Use the bridge's generated-reply rules and token cap")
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
