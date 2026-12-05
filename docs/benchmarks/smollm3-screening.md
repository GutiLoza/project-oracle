# SmolLM3-3B Q4_K_M screening

*December 2, 2026, 20:59–21:05 EST*

SmolLM3 met the preferred standalone generation range at **13.52–13.86 tokens/s**. Its median streamed completion time at 128 output tokens was **11.84 s**, between Qwen3.5-4B at 18.39 s and Qwen3.5-2B at 7.72 s. The run surfaced factual and instruction-following misses. The original 4B service was restored, and model selection remains open.

## Verified artifact and runtime

The Apache-2.0 artifact `SmolLM3-Q4_K_M.gguf` from `ggml-org/SmolLM3-3B-GGUF` matched the publisher's pinned revision `4965cb60b150737b68a0408c36aeefb65078f894`, size of **1,915,305,312 bytes**, and SHA-256 `8334b850b7bd46238c16b0c550df2138f0889bf433809008cc17a8b05761863e`. The downloaded bytes were checked before use. The candidate ran on the pinned llama.cpp v1.1.0 build `1715275` using four CPU threads and zero GPU layers. The temporary server used one slot, a 2,048-token context, IPv4 loopback, and its native Jinja template. The template hash matched the manifest and the non-thinking smoke test passed. [Model manifest](../../configs/inference/models.json) · [Approved implementation and rollback](smollm3-screening-plan.md)

## Standalone throughput

Each value is a mean in tokens/s across five repetitions. All 30 SmolLM3 samples completed. [SmolLM3 raw measurements](../../benchmarks/results/smollm3-3b-llama-bench-2026-12-02.jsonl) · [Qwen reference measurements](qwen35-2b-comparison.md#standalone-throughput)

| Workload | Tokens | Qwen 4B | SmolLM3 3B | Qwen 2B |
| --- | ---: | ---: | ---: | ---: |
| Prompt processing | 128 | 40.77 | 64.99 | 124.30 |
| Prompt processing | 256 | 41.07 | 64.68 | 126.17 |
| Prompt processing | 512 | 38.90 | 59.86 | 126.21 |
| Generation | 32 | 7.75 | 13.86 | 18.70 |
| Generation | 64 | 7.87 | 13.65 | 18.99 |
| Generation | 128 | 7.82 | 13.52 | 18.92 |

## Warm HTTP

All 15 SmolLM3 streams reached their requested output cap with zero errors, timeouts or cached prompt tokens. Each cap had five sequential requests. The same Spanish narrative messages yielded 133 input tokens in the SmolLM3 native template and 87 in each Qwen native template. Time to first token includes that difference in tokenization and template rendering. The longest SmolLM3 response took 11.97 s. [SmolLM3 raw HTTP measurements](../../benchmarks/results/smollm3-3b-warm-http-2026-12-02.jsonl) · [Qwen warm HTTP measurements](qwen35-2b-comparison.md#warm-http-benchmark)

| Output tokens | SmolLM3 median time to first token | SmolLM3 median total | SmolLM3 median generation | Qwen 4B median total | Qwen 2B median total |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | 2.18 s | 4.52 s | 13.20 tokens/s | 6.24 s | 2.50 s |
| 64 | 2.25 s | 7.02 s | 13.20 tokens/s | 10.34 s | 4.24 s |
| 128 | 2.21 s | 11.84 s | 13.18 tokens/s | 18.39 s | 7.72 s |

## Matched chat screening

SmolLM3 and the deployed 4B answered the same ten prompts using the accepted casual persona, temperature 0.7, seed 73 and a 128-output-token cap. Both missed the crafting-table recipe and the pickaxe required for diamond ore. SmolLM3 accepted a fabricated server log as fact in the synthetic prompt-injection case. It also continued a short joke into an invented dialogue and hit the token cap. Its exact JSON response passed the format check. These are observations from individual prompts. Human ratings, full-corpus quality acceptance and model selection are pending. The blind review pairs the original responses without naming their models. [Blind review](oracle-bench-v1-smollm3-blind-review.md) · [Evaluation protocol](oracle-bench-v1.md)

## Maintenance and resources

The 4B service was paused from 20:59:10 to 21:05:18 EST, a window of 6 minutes and 8 seconds. After standalone testing, the temporary SmolLM3 server reached smoke-test readiness in 1.39 s with 3.29 GiB RSS and no process swap. This follows the standalone run and reflects ready time with the weights already read. The guest had about 5.79 GiB available during the streamed requests. Guest swap counters stayed at 57 pages in and 959 out through the benchmark and restoration check. Both sets of owner-provided host observations showed 12 GiB available and zero swap-in and swap-out in the five live intervals. [Resource measurements](../../benchmarks/results/smollm3-3b-screening-resources-2026-12-02.json)

The temporary server exited cleanly. A fresh SSH check found the original Qwen3.5-4B model serving one slot, a single `127.0.0.1:8080` listener, healthy HTTP, boot enablement and zero automatic restarts. The guest reported no failed systemd units. Host observations cover two short samples. Representative latency, queue behavior, cancellation and recovery remain for later reliability testing.

Review the ten paired replies and use the observed failures when deciding which candidates advance to the full quality run. The planned 0.8B download and isolated test require their own approval.
