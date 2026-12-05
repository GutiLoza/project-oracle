"""Offline benchmark for reviewed replies and a player-facing deadline."""

import argparse
import asyncio
import json
import random
import time
from pathlib import Path
import sys
# Keep direct execution from a checkout supported.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_minecraft.reference import REPLIES, UNKNOWN_REPLIES, match_reviewed_reply


NOTICE_S = 3.0
DEADLINE_S = 17.5
# Reserve a small margin for delivering the fallback after cancellation.
WORK_DEADLINE_S = DEADLINE_S - 0.05

CASES = (
    ("TR-01", "Hey Oracle, what items can zombies drop?", "en", "zombie", 0),
    ("TR-02", "qué sueltan los zombis?", "es", "zombie", 0),
    ("TR-03", "how do I craft a crafting table?", "en", "crafting", 0),
    ("TR-04", "cómo hago una mesa de crafteo?", "es", "crafting", 0),
    ("TR-05", "what can baby zombies drop on this modded server?", "en", "unknown", 0),
    ("TR-06", "quién robó mi cofre anoche?", "es", "unknown", 0),
    ("TR-07", "what can zombies drop?", "en", "zombie", 4),
    ("TR-08", "qué sueltan los zombis?", "es", "timeout", 25),
    ("TR-09", "qué dropean los zombies normales?", "es", "zombie", 0),
    ("TR-10", "what can drowned zombies drop?", "en", "unknown", 0),
    ("TR-11", "what are the odds of a zombie dropping iron?", "en", "unknown", 0),
    ("TR-12", "do zombies drop anything besides rotten flesh?", "en", "unknown", 0),
    ("TR-13", "Oracle, ¿dónde puedo conseguir elitras ASAP?", "es", "elytra", 0),
    ("TR-14", "¿Dónde encuentro las élitras?", "es", "elytra", 0),
    ("TR-15", "cómo consigo elytras rápido?", "es", "elytra", 0),
    ("TR-16", "where can I get an elytra?", "en", "elytra", 0),
    ("TR-17", "how do I get elitras fast?", "en", "elytra", 0),
    ("TR-18", "oracle como puedo conseguir elites asap", "es", "unknown", 0),
    ("TR-19", "cómo reparo mis elitras?", "es", "unknown", 0),
    ("TR-20", "dónde consigo elitras en mi servidor modded?", "es", "unknown", 0),
    ("TR-21", "where do I get an elixir?", "en", "unknown", 0),
    ("TR-22", "how do I get elytra and fix my armor?", "en", "unknown", 0),
    ("TR-23", "bro, quién puso ese cartel anoche?", "mixed", "unknown", 0),
    ("TR-24", "¿quién estuvo en el depósito ayer?", None, "unknown", 0),
)

async def measure(case, choose=random.choice):
    case_id, question, language, expected, synthetic_wait = case
    reply_language = "en" if language == "en" else "es"
    replies = REPLIES[reply_language]
    started = time.monotonic()
    events = []

    def emit(kind, text):
        events.append({"kind": kind, "elapsed_s": time.monotonic() - started, "text": text})

    async def check_reference():
        if synthetic_wait:
            await asyncio.sleep(synthetic_wait)
        return match_reviewed_reply(question, reply_language)

    async def wait_notice():
        await asyncio.sleep(NOTICE_S)
        emit("notice", replies["notice"])

    checking = asyncio.create_task(check_reference())
    notice = asyncio.create_task(wait_notice())
    try:
        remaining = WORK_DEADLINE_S - (time.monotonic() - started)
        outcome = await asyncio.wait_for(checking, timeout=remaining)
    except asyncio.TimeoutError:
        outcome = "timeout"
    finally:
        notice.cancel()
        await asyncio.gather(notice, return_exceptions=True)

    reply = choose(UNKNOWN_REPLIES[reply_language]) if outcome == "unknown" else replies[outcome]
    emit("final", reply)
    assert outcome == expected, (case_id, outcome, expected)
    assert [event["kind"] for event in events] == (
        ["notice", "final"] if synthetic_wait > NOTICE_S else ["final"]
    )
    assert events[-1]["elapsed_s"] <= DEADLINE_S, (case_id, events)
    assert checking.done()
    return {
        "id": case_id,
        "question": question,
        "language": language,
        "reply_language": reply_language,
        "outcome": outcome,
        "simulated_reference_wait_s": synthetic_wait,
        "check_cancelled": checking.cancelled(),
        "events": events,
    }


async def run():
    choose = random.Random(73).choice
    for case in CASES:
        print(json.dumps(await measure(case, choose), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-dataset", action="store_true")
    args = parser.parse_args()
    if args.baseline_dataset:
        print(json.dumps({
            "name": "Timed Minecraft replies baseline",
            "seed": 73,
            "max_tokens": 64,
            "prompts": [{"id": case_id, "prompt": question} for case_id, question, *_ in CASES[:6]],
        }, ensure_ascii=False))
    else:
        asyncio.run(run())
