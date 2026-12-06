"""Compare generated follow-up replies with and without a synthetic recent exchange."""

import argparse
import hashlib
import json
from pathlib import Path
import signal
import sys

from loopback_smoke import get_json, listeners, raise_timeout, stream_chat, verify_chat


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from oracle_minecraft.conversation import RecentConversations
from oracle_minecraft.inference import CharacterPrompt, Inference, MODEL
from oracle_minecraft.reference import FACTS
from oracle_minecraft.routing import detect_language


CASES = (
    ("gravel", "How can I make my path less slippery-looking?",
     "Use gravel to break up the smooth stone.", "Why is that?", ""),
    ("roof", "¿Cómo evito que el techo se vea plano?",
     "Alterná escaleras con losas en el techo.", "¿Me das un ejemplo?", ""),
    ("horse", "I named my horse Tax Audit. Give him a job.",
     "Tax Audit is the hay inspector. No bale leaves uncounted.", "Tell me more.", ""),
)
UNSUPPORTED_CASES = (
    ("carpet", "I want a softer-looking floor in my tower.",
     "Put down carpet. It gives you a speed boost.", "Why is that?", ""),
    ("lights", "Quiero iluminar el puente sin cambiar los bloques.",
     "Poné faroles. Duplican la velocidad al cruzar el puente.", "¿Y eso por qué?", ""),
)
REVIEWED_CASES = (
    ("compass-en", "¿Cómo crafteo una brújula?", "Poné la redstone en una esquina.",
     "Could you explain that?", "compass"),
    ("compass-es", "How do I craft a compass?", "Put the iron in the middle.",
     "¿Me das un ejemplo?", "compass"),
    ("trident", "How do I repair a trident?", "Use iron ingots on it.",
     "Tell me more.", "trident_repair"),
)
TEMPLATE_SHA256 = "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715"


def run(persona, output, cases):
    if listeners() != ["127.0.0.1:8080"] or get_json("/health")["status"] != "ok":
        raise RuntimeError("Expected the healthy Oracle loopback service")
    props = get_json("/props")
    if (Path(props["model_path"]).name != MODEL or props["total_slots"] != 1
            or hashlib.sha256(props["chat_template"].encode()).hexdigest() != TEMPLATE_SHA256):
        raise RuntimeError("Unexpected Oracle model, template, or slot count")
    model = get_json("/v1/models")["data"][0]["id"]
    inference = Inference(None, persona=persona)
    with output.open("x", encoding="utf-8") as capture:
        capture.write(json.dumps({"model": MODEL, "template_sha256": TEMPLATE_SHA256,
                                  "persona_sha256": hashlib.sha256(persona.encode()).hexdigest(),
                                  "seed": 73}) + "\n")
        for case, prior_question, prior_reply, question, reviewed_topic in cases:
            history = RecentConversations()
            previous = history.begin("Fixture", prior_question, 0, 20)
            history.acknowledge("Fixture", previous, prior_question, prior_reply, 1, reviewed_topic=reviewed_topic)
            continuation = history.begin("Fixture", question, 2, 22)
            if continuation.previous is None:
                raise RuntimeError(f"Fixture did not retain the prior exchange for {case}")
            language = detect_language(question)
            fact = FACTS[language].get(reviewed_topic, "")
            for label, turn, note in (("current", None, ""), ("recent", continuation, fact)):
                route = CharacterPrompt(language, question, fact=note, conversation=turn)
                body = json.loads(inference.request_body(route))
                answer = stream_chat(model, messages=body["messages"], max_tokens=body["max_tokens"], seed=73)
                verify_chat(answer, max_tokens=body["max_tokens"])
                capture.write(json.dumps({
                    "case": case, "arm": label, "messages": body["messages"], "answer": answer,
                    "bridge_accepted": answer["finish_reason"] == "stop"
                    and inference.accepted_reply(route, answer["response"]) is not None,
                }, ensure_ascii=False) + "\n")
                capture.flush()
                print(f"Captured {case} ({label})", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--persona", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--include-unsupported", action="store_true", help="Include two fabricated mechanics in prior replies")
    selection.add_argument("--reviewed", action="store_true", help="Check reviewed facts against inaccurate previous replies")
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, raise_timeout)
    cases = REVIEWED_CASES if args.reviewed else CASES
    if args.include_unsupported:
        cases += UNSUPPORTED_CASES
    run(args.persona.read_text(encoding="utf-8").strip(), args.output, cases)
