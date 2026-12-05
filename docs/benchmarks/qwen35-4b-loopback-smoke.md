# Qwen3.5-4B loopback smoke test

*December 2, 2026, 16:30 EST*

The primary Qwen3.5-4B Q4_K_M artifact loaded and served two complete streamed chat responses on CPU. Both returned “Hola, minero.” The temporary server listened only on `127.0.0.1:8080` and exited with status 0. A follow-up SSH check confirmed that the port was free, SSH, nftables and the guest agent were active, and systemd reported zero failed units.

## Scope and input

Downloaded only the approved 4B GGUF on the guest from its immutable HTTPS URL. The unprivileged download streamed to a disk-backed partial file and checked both byte count and an on-disk SHA-256 before promotion. Transfer and verification took 79.3 seconds. The retained file is administrator-owned with mode `0600`.

| Input | Verified value |
| --- | --- |
| Artifact | `ggml-org/Qwen3.5-4B-GGUF`, `Qwen3.5-4B-Q4_K_M.gguf` |
| Revision | `8d43d974efc48399cb58957ad49c8b26bf5a109c` |
| Size | 3,032,091,584 bytes |
| SHA-256 | `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14` |
| Engine | llama.cpp v1.1.0, `171527522610996f5f0acf12334e185156ca8f44` |
| Settings | 4 generation and 4 batch threads, 2,048-token context, one slot, maximum 128 generated tokens, temperature 0.7, reasoning off, prompt reuse disabled |

The server's embedded template SHA-256 matched the publisher's template metadata. The default rendered prompt matched explicit non-thinking mode and differed from the thinking-mode render. Both streamed replies contained zero reasoning characters and the server reported zero cached prompt tokens for each run.

## Measurements

| Request | First content | Complete stream | Prompt throughput | Generation throughput |
| --- | ---: | ---: | ---: | ---: |
| First request after readiness | 1.263 s | 1.888 s | 30.12 tokens/s | 8.00 tokens/s |
| Repeat on resident model | 1.098 s | 1.729 s | 34.66 tokens/s | 7.93 tokens/s |

Each request processed 38 prompt tokens and counted six completion tokens. Time to first content and stream completion used the guest's monotonic clock. Startup to HTTP readiness was 5.29 seconds with the host and guest page-cache state uncontrolled after checksum verification. The resident process measured 4.68 GiB RSS, 4.67 GiB PSS and zero process swap. Guest `MemAvailable` was about 5.46 GiB with the model resident. Guest swap-in and swap-out counters stayed at zero.

The two short responses establish basic compatibility and streaming behavior. The 7.93–8.00 tokens/s observation sits around the 8 tokens/s target. It is too small a sample to establish generation speed on longer responses, P95 latency, quality or reliability. Live host counters were unmeasured.

## Reproduction and evidence

Run the [loopback smoke script](../../benchmarks/scripts/loopback_smoke.py) on the approved Debian guest with the verified binary and weight. Use a fresh report directory. The script checks the bind address, caps each smoke request at 25 seconds, records timings and resources, and stops its temporary process on exit. The client deadline establishes a bound for this script. Cancellation of model work and queue behavior require separate validation.

```bash
python3 -B loopback_smoke.py \
  --server '<guest-build>/bin/llama-server' \
  --model '<verified-model-directory>/Qwen3.5-4B-Q4_K_M.gguf' \
  --template-sha256 a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715 \
  --report-dir '<new-report-directory>'
```

See the [raw smoke results](../../benchmarks/results/qwen35-4b-loopback-smoke-2026-12-02.json) and the [model manifest](../../configs/inference/models.json). The guest retains the model and the private server log. Permanent service activation and full benchmarking are pending.
