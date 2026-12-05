# Qwen3.5-4B warm HTTP output-cap benchmark

*December 2, 2026, 16:53–16:57 EST*

Qwen3.5-4B Q4_K_M produced a median **7.87–7.89 tokens/s** across the three capped workloads, slightly below the 8 tokens/s target. Median complete-stream latency was 6.24 seconds at 32 tokens, 10.34 seconds at 64, and 18.39 seconds at 128. Every 128-token response exceeded 15 seconds.

## Workload and results

The resident llama.cpp v1.1.0 service (commit `1715275`) handled 15 sequential requests on guest IPv4 loopback. Each used the same synthetic Spanish narrative prompt, rendered to 87 input tokens, with five repetitions per output cap. The service used four generation and four batch threads, one slot, a 2,048-token context, temperature 0.7, and reasoning off. The client used fixed seed 42, disabled cross-request prompt reuse, and imposed a 25-second deadline. The run used two consecutive segments with rotating cap order and a one-second pause between requests.

| Output tokens | First streamed content, median (range) | Full stream, median (range) | Prompt tokens/s, median | Generation tokens/s, median (range) |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 2.30 s (2.20–2.43) | 6.24 s (6.06–6.33) | 37.78 | 7.88 (7.86–8.04) |
| 64 | 2.30 s (2.27–2.33) | 10.34 s (10.17–10.45) | 37.91 | 7.87 (7.76–7.98) |
| 128 | 2.28 s (2.21–2.29) | 18.39 s (18.22–18.46) | 38.13 | 7.89 (7.85–7.93) |

All 15 streams reached their assigned cap, finished cleanly, and reported zero cached prompt tokens. Every TTFT observation was within four seconds. Throughput comes from the server's prompt and decoding timers. TTFT and end-to-end time are client monotonic intervals from HTTP dispatch to first nonempty content and stream completion. These samples describe one synthetic prompt at three caps. Normal-request P95, cancellation, queueing, and reliability remain unmeasured.

## Resource and service checks

Average CPU utilization during individual requests was 99.1–99.9% of the four-vCPU guest. The service consumed a median 3.99 vCPUs during requests. The largest sampled service RSS was 4.69 GiB and the lowest sampled guest available memory was 5.45 GiB. Guest swap counters did not move. The latest owner-provided host sample before the run showed about 12 GiB available and no swap-in or swap-out during five live intervals. Host counters were unmeasured during the benchmark itself.

After the run, the same service process was active and enabled with zero restarts, bound only to `127.0.0.1:8080`. The test used the running model throughout.

## Reproduction

Run the [HTTP benchmark script](../../benchmarks/scripts/deployed_http_benchmark.py) with [its HTTP client helper](../../benchmarks/scripts/loopback_smoke.py) in the same directory on the guest. Use a fresh output path. Capture current host readings during the run for any sustained comparison.

```bash
python3 -B deployed_http_benchmark.py \
  --output '<new-results-file>.jsonl' \
  --template-sha256 a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715 \
  --repetitions 2
python3 -B deployed_http_benchmark.py \
  --output '<second-results-file>.jsonl' \
  --template-sha256 a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715 \
  --repetitions 3 --start-repetition 3
```

The [raw HTTP results](../../benchmarks/results/qwen35-4b-deployed-http-2026-12-02.jsonl) retain both segments, the exact prompt and settings, replies, timing fields and per-request CPU and memory samples. The [model manifest](../../configs/inference/models.json) records the revision and checksum.

The [standalone llama-bench baseline](qwen35-4b-llama-bench.md) isolated prompt and generation performance. A thread-count comparison and a 96-token HTTP cap are candidates for the next controlled tests with the same prompt and a representative workload.
