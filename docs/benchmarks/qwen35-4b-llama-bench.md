# Qwen3.5-4B standalone llama-bench baseline

*December 2, 2026, 17:08–17:13 EST*

The standalone benchmark completed six workloads with five repetitions each. Four-thread generation averaged **7.75–7.87 tokens/s**, below the 8 tokens/s minimum target in all three workloads. Oracle’s inference service was restored and passed its loopback health check.

| Workload | Tokens | Mean tokens/s | Standard deviation | Sample range |
| --- | ---: | ---: | ---: | ---: |
| Prompt processing | 128 | 40.77 | 0.94 | 39.36–41.68 |
| Prompt processing | 256 | 41.07 | 0.60 | 40.17–41.72 |
| Prompt processing | 512 | 38.90 | 0.44 | 38.20–39.42 |
| Generation | 32 | 7.75 | 0.10 | 7.60–7.85 |
| Generation | 64 | 7.87 | 0.08 | 7.80–8.01 |
| Generation | 128 | 7.82 | 0.04 | 7.76–7.86 |

The 128-token generation case averaged 16.36 seconds of decoding. The preceding [warm HTTP benchmark](qwen35-4b-deployed-http.md) took a median 18.39 seconds for a full 128-token reply, including input processing and streaming. The standalone result isolates decoding as enough on its own to exceed 15 seconds at this length. Short replies and normal-request latency need evaluation on the representative prompt set.

## Configuration and recovery

The test used the installed llama.cpp v1.1.0 CPU binary at commit `1715275` and the verified Qwen3.5-4B Q4_K_M model. The installed executable and the isolated model copy passed their SHA-256 checks. All cases used four threads, zero GPU layers, 2,048-token batch size, 512-token microbatch size, and f16 K and V caches.

In the first attempt, Ctrl-C interrupted the run before its first workload row and the exit trap restored the service. The retry retained separate logs, printed a start notice, and recorded shell status directly to a file. The completed retry stopped the service at 17:08:22 EST, finished the six workloads at 17:13:02, and restored HTTP health at 17:13:04. Post-run SSH verified active and enabled status, one IPv4 loopback listener, zero automatic restarts on the current service invocation, and no remaining benchmark process.

```bash
/opt/oracle/llama.cpp/v1.1.0-1715275/bin/llama-bench \
  -m '<verified-model-path>/Qwen3.5-4B-Q4_K_M.gguf' \
  -p 128,256,512 -n 32,64,128 -r 5 -t 4 -ngl 0 -o jsonl
```

Use the [maintenance runner](../../benchmarks/scripts/standalone_llama_bench.sh) for the approved single-model stop, benchmark, restore, and health checks. It uses an eight-minute benchmark timeout, captures `vmstat` and process memory samples, and attempts service restoration on exit. The benchmark process was unprivileged. The owner entered sudo for service maintenance.

## Host and guest observations

- Under load, the owner reported **12 GiB** host available memory. In the five live one-second intervals, host idle CPU was 60–64% and guest CPU time was 35–37%. The host showed no swap-out and one 4 KiB/s swap-in reading. The host measurement covers only those intervals.
- The guest averaged about 98% non-idle CPU in its two-second samples. Benchmark process RSS peaked at **4.57 GiB** and the lowest sampled available guest memory was **5.56 GiB**. Guest swap counters stayed flat during measurement.
- Between the last benchmark sample and the service-restore check, the guest swap-out counter rose by 246 pages. The post-restore guest sample showed about 1 MiB of swap occupied and 5,736 MiB available. SSH, nftables, and the guest agent were active afterward. Production application health was outside the guest verification.

The [raw benchmark rows](../../benchmarks/results/qwen35-4b-llama-bench-2026-12-02.jsonl) retain all 30 timing samples and replace the private model path with its filename. [Resource samples](../../benchmarks/results/qwen35-4b-llama-bench-resources-2026-12-02.json) retain guest measurements and the owner-supplied host sample. The [model manifest](../../configs/inference/models.json) records the artifact revision, checksum, and license.

The [thread-count sweep](qwen35-4b-thread-sweep.md) confirmed four threads gave the best throughput for the primary model. The [Qwen3.5-2B comparison](qwen35-2b-comparison.md) used these same six raw workloads.
