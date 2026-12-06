"""Prepare a blind review from two matched Oracle-Bench captures."""

import argparse
import hashlib
import json
from pathlib import Path
import random


MATCH_FIELDS = ("dataset_sha256", "evidence_sha256", "case_ids", "system_prompt_sha256",
                "temperature", "cache_prompt", "seed", "max_tokens")
PROMPT_FIELDS = ("prompt_mode", "messages_sha256")


def capture(path):
    with path.open(encoding="utf-8") as stream:
        run = json.loads(next(stream, "{}"))
        if run.get("type") != "run" or any(key not in run for key in MATCH_FIELDS):
            raise ValueError(f"Missing comparison metadata in {path.name}")
        answers = {}
        errors = set()
        for line in stream:
            row = json.loads(line)
            case = row["id"]
            if row["type"] == "answer":
                if case in answers:
                    raise ValueError(f"Duplicate answer for {case}")
                result = row["result"]
                if "bridge_accepted" in row:
                    result["bridge_accepted"] = row["bridge_accepted"]
                answers[case] = result
            elif row["type"] == "error":
                errors.add(case)
    return run, answers, errors


def make_review(first, second, prompts, *, compare_personas=False):
    left, right = first[0], second[0]
    fields = MATCH_FIELDS + PROMPT_FIELDS
    if compare_personas:
        workload = "messages_without_persona_sha256"
        if (left.get("prompt_mode") != "bridge" or not left.get(workload)
                or not all(run.get(field) for run in (left, right)
                           for field in ("model", "template_sha256", "system_prompt_id"))
                or left.get("system_prompt_sha256") == right.get("system_prompt_sha256")):
            raise ValueError("Persona comparison requires two distinct personas with bridge workload metadata")
        fields = tuple(key for key in fields if key not in ("system_prompt_sha256", "messages_sha256"))
        fields += ("model", "template_sha256", workload)
    if any(left.get(key) != right.get(key) for key in fields):
        raise ValueError("The two captures used different evaluation settings or case order")
    rng = random.SystemRandom()
    models = {}
    subject = "persona" if compare_personas else "model"
    review = [f"# Oracle-Bench blind {subject} review\n\n"
              "Mark each pair A, B, tie, or neither. Note factual, language, tone, and instruction issues.\n\n"]
    for case in first[0]["case_ids"]:
        prompt = prompts[case]
        arms = [first, second]
        rng.shuffle(arms)
        criterion = prompt.get("review_check") or prompt["reference"]["answer"]
        review.append(f"## {case}\n\n{prompt['prompt']}\n\nReview focus — {criterion}\n\n")
        models[case] = {}
        for label, (run, results, errors) in zip(("A", "B"), arms):
            models[case][label] = run["system_prompt_id"] if compare_personas else run["model"]
            result = results.get(case)
            if case in errors:
                answer = "Capture failed."
            elif result is None:
                answer = "No capture."
            else:
                answer = result["response"] or "Empty answer."
                if result["finish_reason"] == "length":
                    answer += "\n\nOutput cap reached."
                if result.get("bridge_accepted") is False:
                    answer += "\n\nThe bridge would withhold this reply."
            review.append(f"**{label}**\n\n{answer}\n\n")
    return "".join(review), models


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "second", "dataset", "review", "key"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--compare-personas", action="store_true", help="Compare two personas on the same bridge model and workload")
    args = parser.parse_args()
    first, second = capture(args.first), capture(args.second)
    data = args.dataset.read_bytes()
    if hashlib.sha256(data).hexdigest() != first[0]["dataset_sha256"]:
        parser.error("The supplied corpus differs from the captured corpus")
    review, key = make_review(first, second, {p["id"]: p for p in json.loads(data)["prompts"]},
                              compare_personas=args.compare_personas)
    if args.review == args.key or args.review.exists() or args.key.exists():
        parser.error("Provide two distinct new paths in private storage")
    with args.review.open("x", encoding="utf-8") as stream:
        stream.write(review)
    with args.key.open("x", encoding="utf-8") as stream:
        json.dump(key, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
