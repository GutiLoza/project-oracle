# Qwen3.5-4B CPU thread sweep

*December 2, 2026, 17:19–17:25 EST*

Four threads gave the highest prompt-processing and generation rates. Generation reached **7.89 tokens/s** at four threads, below the 8 tokens/s target. Three threads delivered **96%** of the four-thread generation rate and **78%** of its prompt-processing rate. Keep the deployed four-thread configuration for the current latency objective.

## Results

| Threads | 128-token prompt, mean ± SD tokens/s | 64-token generation, mean ± SD tokens/s | Mean guest CPU busy during generation |
| ---: | ---: | ---: | ---: |
| 1 | 11.50 ± 0.04 | 4.07 ± 0.02 | 25.1% |
| 2 | 22.29 ± 0.56 | 6.59 ± 0.05 | 50.3% |
| 3 | 32.94 ± 0.51 | 7.57 ± 0.06 | 75.0% |
| 4 | 42.39 ± 0.78 | 7.89 ± 0.04 | 100.0% |

The CPU busy percentage represents the guest aggregate for two-second `vmstat` intervals wholly within each generation case, including warmup. From three to four threads, generation improved about 4.2% and prompt processing improved about 28.7%. The sweep establishes scaling for this model and these workloads. It leaves the cause of diminishing generation gains and representative chat latency to further testing.

## Method and service recovery

The approved [maintenance plan](qwen35-4b-thread-sweep-plan.md) used the same verified Qwen3.5-4B Q4_K_M weights and llama.cpp v1.1.0 commit `1715275` as the standalone baseline. The installed `llama-bench` executable and private model copy passed checksum verification. The owner stopped the inference service through interactive sudo. The unprivileged benchmark ran separate 128-token prompt and 64-token generation cases with five repetitions at each thread count and zero GPU layers.

The service stopped at 17:19:58 EST and the benchmark finished at 17:25:53, an elapsed time of 5 minutes 55 seconds. The runner restored HTTP health at 17:25:55. Independent SSH verification confirmed that the service was active and enabled, the only inference listener was `127.0.0.1:8080`, no benchmark process remained, and the service reported zero automatic restarts since restoration.

## Resources and next comparison

During the heavier cases, the owner reported **12 GiB** of host available memory, 3.7 GiB of occupied swap, and zero swap-in and swap-out in five live intervals. Host idle CPU was 61–64% in those intervals. At the guest level, benchmark RSS peaked at **4.51 GiB** and available memory remained at or above **5.63 GiB** in the samples. Guest swap counters stayed flat through completion and service restoration.

The [raw throughput rows](../../benchmarks/results/qwen35-4b-thread-sweep-2026-12-02.jsonl) contain all 40 measurements. The [resource samples](../../benchmarks/results/qwen35-4b-thread-sweep-resources-2026-12-02.json) include guest measurements and the owner’s time-bounded host sample. The [Qwen3.5-2B comparison](qwen35-2b-comparison.md) records the next candidate’s throughput and the matched Spanish pilot.
