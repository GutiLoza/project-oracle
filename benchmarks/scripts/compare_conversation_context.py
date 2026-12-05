"""Compare Oracle's ordinary follow-ups over the guest's existing loopback listener."""

import argparse
import hashlib
import inspect
import json
from pathlib import Path
import re
import subprocess
import sys

from deployed_http_benchmark import service_process
from loopback_smoke import get_json, guest_resources, listeners, proc_fields, raise_timeout, read_json, stream_chat, verify_chat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from oracle_minecraft.conversation import RecentConversations
from oracle_minecraft.inference import CharacterPrompt, DEPLOYED_MODEL_ID, Inference, validated_reply
from oracle_minecraft.reference import FACTS
from oracle_minecraft.routing import detect_language


CASES = (
    ("es-power", "¿Cómo funciona una lámpara de redstone?", "Se enciende al recibir una señal de redstone.",
     "¿Y eso por qué?", "Explica que la señal activa la lámpara, sin cambiar de tema."),
    ("en-sapling", "Why won't my sapling grow?", "It needs enough light and room to grow.",
     "Could you explain that?", "Explains how light and clear space relate to sapling growth."),
    ("switch-water", "¿Cómo evito el daño por caída?", "Podés aterrizar dentro de agua.",
     "Can you give me an example?", "Gives an English example of landing in water to avoid fall damage."),
    ("es-light", "¿Por qué se llena mi mina de monstruos?", "Muchos aparecen en zonas oscuras.",
     "¿Me das un ejemplo?", "Da un ejemplo en español de un monstruo que aparece en una zona oscura."),
    ("en-compass-control", "Tell me about gravel.", "Gravel is a falling block.",
     "How do I craft a compass?", "Gives the unchanged recipe with central redstone and four iron ingots."),
)
SEED = 42
DEADLINE_S = 19.5
MIN_AVAILABLE_KIB = 4 * 1024 * 1024
SSH_DESTINATION = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9.-]*")


def make_requests():
    inference = Inference(None)
    for index, (case, old_question, old_reply, question, _) in enumerate(CASES):
        language = detect_language(question)
        fact = FACTS[language]["compass"] if case.endswith("-control") else ""
        context = RecentConversations()
        turn = context.begin("Fixture", old_question, 0, 20)
        context.acknowledge("Fixture", turn, old_question, old_reply, 1)
        followup = context.begin("Fixture", question, 2, 22)
        for offset in range(2):
            enabled = bool((index + offset) % 2)
            prompt = CharacterPrompt(language, question, fact, conversation=followup if enabled else None)
            body = json.loads(inference.request_body(prompt))
            yield {"case": case, "variant": "B" if offset else "A", "context": enabled,
                   "language": language, "messages": body["messages"]}


def run_on_guest(requests, model_id, template_sha256):
    signal.signal(signal.SIGALRM, raise_timeout)
    pid, restarts = service_process()
    if listeners() != ["127.0.0.1:8080"] or get_json("/health").get("status") != "ok":
        raise RuntimeError("Oracle loopback preflight failed")
    props = get_json("/props")
    context = props["default_generation_settings"]["n_ctx"]
    template = hashlib.sha256(props["chat_template"].encode()).hexdigest()
    if (props["total_slots"], context, template) != (1, 2048, template_sha256):
        raise RuntimeError("Oracle model settings differ from the pinned configuration")
    if get_json("/v1/models")["data"][0]["id"] != model_id:
        raise RuntimeError("Oracle reports an unexpected model ID")
    print(json.dumps({"type": "run", "model": Path(model_id).name, "template_sha256": template,
                      "context_tokens": context, "slots": 1, "build": props["build_info"],
                      "seed": SEED, "deadline_s": DEADLINE_S, "inter_request_pause_s": 1}), flush=True)
    for request in requests:
        if service_process() != (pid, restarts) or get_json("/health").get("status") != "ok":
            raise RuntimeError("Oracle service changed or failed a health check")
        before = guest_resources()
        if before["available_kib"] < MIN_AVAILABLE_KIB:
            raise RuntimeError("Oracle guest available memory is below 4 GiB")
        row = {key: request[key] for key in ("case", "variant", "context", "language")}
        started = time.monotonic()
        try:
            result = stream_chat(model_id, messages=request["messages"], max_tokens=64, seed=SEED, deadline_s=DEADLINE_S)
            verify_chat(result, max_tokens=64)
        except TimeoutError:
            row.update(outcome="timeout", ttft_s=None, final_s=time.monotonic() - started)
        else:
            row.update(outcome="completed", ttft_s=result["ttft_s"], final_s=result["end_to_end_s"],
                       finish_reason=result["finish_reason"], prompt_tokens=result["usage"]["prompt_tokens"],
                       completion_tokens=result["usage"]["completion_tokens"], reply=result["response"])
        after = guest_resources()
        row.update(guest_available_kib=after["available_kib"], guest_swap_in=after["pswpin"] - before["pswpin"],
                   guest_swap_out=after["pswpout"] - before["pswpout"])
        print(json.dumps(row, ensure_ascii=False), flush=True)
        if row["guest_swap_out"] > 0 or after["available_kib"] < MIN_AVAILABLE_KIB:
            raise RuntimeError("Stopped for guest memory pressure")
        time.sleep(1)
    if service_process() != (pid, restarts) or get_json("/health").get("status") != "ok":
        raise RuntimeError("Oracle service changed or failed its final health check")
    print(json.dumps({"type": "complete"}), flush=True)


def worker_source(requests):
    helpers = (listeners, read_json, get_json, service_process, proc_fields, guest_resources,
               raise_timeout, stream_chat, verify_chat, run_on_guest)
    header = (
        "import hashlib, http.client, json, signal, subprocess, time\nfrom pathlib import Path\n"
        "HOST, PORT, SERVICE, MESSAGES = '127.0.0.1', 8080, 'oracle-inference.service', []\n"
        f"SEED, DEADLINE_S, MIN_AVAILABLE_KIB = {SEED!r}, {DEADLINE_S!r}, {MIN_AVAILABLE_KIB!r}\n"
    )
    template = json.loads((ROOT / "configs/inference/models.json").read_text())["models"][0]["chat_template"]
    digest = template["publisher_repository_metadata_sha256"]
    return header + "\n".join(inspect.getsource(helper) for helper in helpers) + (
        f"\nrun_on_guest({list(requests)!r}, {DEPLOYED_MODEL_ID!r}, {digest!r})\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh-target", required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True, help="JSON Lines without generated text")
    parser.add_argument("--review", type=Path, required=True, help="private blind review Markdown")
    args = parser.parse_args()
    if not SSH_DESTINATION.fullmatch(args.ssh_target):
        parser.error("--ssh-target must be the authorized username@host")
    if args.metrics.exists() or args.review.exists() or args.metrics == args.review:
        parser.error("metrics and review paths must be distinct new files")
    command = [
        "ssh", "-T", "-S", "none", "-i", str(args.identity), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
        "-o", "PreferredAuthentications=publickey", "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no",
        "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", "-o", "ClearAllForwardings=yes",
        "-o", "ConnectTimeout=5", args.ssh_target, "python3 -B -",
    ]
    rows = []
    with args.metrics.open("x", encoding="utf-8") as metrics:
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8") as ssh:
            with ssh.stdin:
                ssh.stdin.write(worker_source(make_requests()))
            for line in ssh.stdout:
                row = json.loads(line)
                raw = row.pop("reply", None)
                if "case" in row:
                    reply = validated_reply(raw, row["language"]) if raw and row.get("finish_reason") == "stop" else None
                    if raw is not None:
                        row["outcome"] = "generated" if reply else "model_abstained"
                    rows.append((row["case"], row["variant"], reply, row["outcome"]))
                    print(f"{row['case']} {row['variant']}: {row['outcome']} in {row['final_s']:.2f}s", flush=True)
                print(json.dumps(row, ensure_ascii=False), file=metrics, flush=True)
        status = ssh.returncode
    with args.review.open("x", encoding="utf-8") as review:
        print("# Ordinary follow-up blind review\n", file=review)
        for case, old_question, old_reply, question, criterion in CASES:
            print(f"## {case}\n\n- Earlier question and answer: {old_question} / {old_reply}\n"
                  f"- Test question: {question}\n- Human scoring criterion: {criterion}\n", file=review)
            for row_case, variant, reply, outcome in rows:
                if row_case == case:
                    print(f"- **{variant}** — {reply or outcome}", file=review)
            print(file=review)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
