"""Compare two Oracle joke prompts through the private model-only SSH socket."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import subprocess
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from oracle_minecraft.amp import AMP_DELIVERY_MARGIN_S
from oracle_minecraft.engine import DEADLINE_S
from oracle_minecraft.inference import Inference
from oracle_minecraft.routing import route_question


SEED = 73
CASES = (
    "contame un chiste sobre grava",
    "tell me a joke about gravel",
    "contame un chiste sobre lava",
    "tell me a joke about lava",
    "contame un chiste sobre creepers",
    "tell me a joke about creepers",
)
EXAMPLES = {
    "es": "Ejemplo de tono seco con otro tema: «Mi pico duró tres bloques. Lo voy a recomendar para un puesto de supervisión.»",
    "en": "Example of dry humor on another topic: “My pickaxe lasted three blocks. I’m recommending it for management.”",
}
SPANISH_FOLLOWUP_SEEDS = (73, 211)
SPANISH_FOLLOWUP_EXAMPLE = (
    "Ejemplo de tono seco con otro tema: «Mi pico de madera duró dos bloques. "
    "Ya le hice una placa. Duró más que él.»"
)


class BenchmarkInference(Inference):
    def __init__(self, socket_path, variant, *, seed=SEED, examples=None):
        super().__init__(socket_path)
        self.variant = variant
        self.seed = seed
        self.examples = EXAMPLES if examples is None else examples

    def request_body(self, route):
        body = json.loads(super().request_body(route))
        body["seed"] = self.seed
        if self.variant == "example":
            body["messages"][0]["content"] += "\n\n" + self.examples[route.language]
        return json.dumps(body).encode()


def check_health(socket):
    response = subprocess.check_output([
        "curl", "-q", "-fsS", "--max-time", "3", "--unix-socket", str(socket),
        "http://127.0.0.1:8080/health",
    ], timeout=4)
    if json.loads(response)["status"] != "ok":
        raise RuntimeError("Oracle inference is unhealthy")


def save(output, record):
    print(json.dumps(record, ensure_ascii=False), file=output, flush=True)


async def compare(socket, output, *, spanish_followup=False):
    loop = asyncio.get_running_loop()
    Inference(socket).verify_socket()
    variants = ("baseline", "example")
    if spanish_followup:
        questions = CASES[::2]
        seeds = SPANISH_FOLLOWUP_SEEDS
        examples = {"es": SPANISH_FOLLOWUP_EXAMPLE}
    else:
        questions = CASES
        seeds = (SEED,)
        examples = EXAMPLES
    cases = [(question, seed) for seed in seeds for question in questions]
    models = {(variant, seed): BenchmarkInference(socket, variant, seed=seed, examples=examples)
              for seed in seeds for variant in variants}
    orders = [variants, variants[::-1]] * (len(cases) // 2)
    random.Random(SEED).shuffle(orders)
    save(output, {
        "type": "run", "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seeds": seeds, "deadline_s": DEADLINE_S - AMP_DELIVERY_MARGIN_S, "examples": examples,
    })
    for case, ((question, seed), order) in enumerate(zip(cases, orders), 1):
        route = route_question(question)
        if route.kind != "joke":
            raise ValueError(f"Sample {case} no longer routes to a joke")
        for label, variant in zip(("A", "B"), order):
            check_health(socket)
            started = loop.time()
            first = None

            def first_token():
                nonlocal first
                first = round(loop.time() - started, 3)

            model = models[variant, seed]
            record = {"case": case, "label": label, "language": route.language, "topic": route.value}
            try:
                reply = await model.reply(route, started + DEADLINE_S - AMP_DELIVERY_MARGIN_S, first_token)
            except Exception as error:
                save(output, {**record, "variant": variant, "error": str(error) or type(error).__name__,
                              "elapsed_s": round(loop.time() - started, 3)})
                raise
            result = {**record, "first_token_s": first, "elapsed_s": round(loop.time() - started, 3),
                      "reply": reply}
            save(output, {**result, "variant": variant, "request": json.loads(model.request_body(route))})
            print(json.dumps(result, ensure_ascii=False), flush=True)
    check_health(socket)
    save(output, {"type": "completed", "health": "ok"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-socket", type=Path, required=True)
    parser.add_argument("--private-output", type=Path, required=True, help="new file for results and variant labels")
    parser.add_argument("--spanish-followup", action="store_true",
                        help="compare the revised Spanish example on three topics and two seeds")
    args = parser.parse_args()
    with os.fdopen(os.open(args.private_output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   "w", encoding="utf-8") as output:
        asyncio.run(compare(args.model_socket, output, spanish_followup=args.spanish_followup))


if __name__ == "__main__":
    main()
