"""Measure single-slot queueing and client cancellation on the existing guest."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from threading import Event
import time

from loopback_smoke import get_json, guest_resources, listeners


HOST = "127.0.0.1"
PORT = 8080
LONG_PROMPT = (
    "Escribe una historia ficticia larga en español sobre dos mineros perdidos. "
    "Incluye diálogo y describe su camino por la cueva."
)
PROBE_PROMPT = "Responde únicamente con la palabra piedra."


def chat(model_id, prompt, cap, origin, first_token=None, abort=False, deadline=20):
    started = time.monotonic()
    first = None
    finish = None
    outcome = None
    connection = HTTPConnection(HOST, PORT, timeout=deadline)
    try:
        connection.request("POST", "/v1/chat/completions", json.dumps({
            "model": model_id,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "max_tokens": cap,
            "temperature": 0.7,
            "seed": 73,
            "cache_prompt": False,
        }), {"Content-Type": "application/json"})
        with connection.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f"Unexpected HTTP status {response.status}")
            for line in response:
                if not line.startswith(b"data:"):
                    continue
                data = line[5:].strip()
                if data == b"[DONE]":
                    outcome = "completed"
                    break
                event = json.loads(data)
                if "error" in event:
                    raise RuntimeError("Unexpected stream error")
                for choice in event.get("choices", []):
                    finish = choice.get("finish_reason") or finish
                    if first is None and choice.get("delta", {}).get("content"):
                        first = time.monotonic() - origin
                        if first_token is not None:
                            first_token.set()
                if abort and first is not None:
                    outcome = "client_disconnected"
                    break
    except TimeoutError:
        outcome = "client_read_timeout"
    finally:
        connection.close()
    return {
        "started_s": started - origin,
        "first_token_s": first,
        "closed_s": time.monotonic() - origin,
        "finish_reason": finish,
        "outcome": outcome,
    }


def require_completion(record):
    if record["outcome"] != "completed" or record["first_token_s"] is None:
        raise RuntimeError(f"Expected a complete stream, got {record}")


def queue_probe(model):
    origin = time.monotonic()
    started_streaming = Event()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(chat, model, LONG_PROMPT, 48, origin, started_streaming)
        if not started_streaming.wait(timeout=10):
            raise RuntimeError("First stream never reached generation")
        second = pool.submit(chat, model, PROBE_PROMPT, 16, origin)
        a, b = first.result(), second.result()
    require_completion(a)
    require_completion(b)
    if not a["first_token_s"] <= b["started_s"] < a["closed_s"]:
        raise RuntimeError("Requests failed to overlap")
    return {"case": "queue_overlap", "long": a, "queued_probe": b}


def cancellation_probe(model, case, **options):
    origin = time.monotonic()
    interrupted = chat(model, LONG_PROMPT, 128, origin, **options)
    expected = "client_disconnected" if options.get("abort") else "client_read_timeout"
    if interrupted["outcome"] != expected:
        raise RuntimeError(f"Expected {expected}, got {interrupted}")
    probe = chat(model, PROBE_PROMPT, 16, origin)
    require_completion(probe)
    return {"case": case, "interrupted": interrupted, "next_probe": probe}


def emit(record):
    print(json.dumps(record), flush=True)


def main():
    if listeners() != ["127.0.0.1:8080"] or get_json("/health")["status"] != "ok":
        raise RuntimeError("Oracle loopback service is unavailable")
    props = get_json("/props")
    if props["total_slots"] != 1 or props["model_path"].rsplit("/", 1)[-1] != "Qwen3.5-4B-Q4_K_M.gguf":
        raise RuntimeError("Unexpected model or slot count")
    model = get_json("/v1/models")["data"][0]["id"]
    emit({"case": "preflight", "resources": guest_resources()})
    origin = time.monotonic()
    reference = chat(model, PROBE_PROMPT, 16, origin)
    require_completion(reference)
    emit({"case": "sequential_probe", "probe": reference})
    emit(queue_probe(model))
    emit(cancellation_probe(model, "disconnect_after_first_token", abort=True))
    emit(cancellation_probe(model, "timeout_before_first_token", deadline=0.5))
    health = get_json("/health")["status"]
    if health != "ok" or listeners() != ["127.0.0.1:8080"]:
        raise RuntimeError("Service failed its post-run health check")
    emit({"case": "postflight", "health": health, "resources": guest_resources()})


if __name__ == "__main__":
    main()
