# Qwen3.5-2B and 4B comparison

*December 2, 2026, 17:34–17:38 EST*

The 2B candidate exceeded the generation target and cut median 128-token HTTP completion time from **18.39 s to 7.72 s**. Both candidates gave an incorrect answer to the crafting-table question in the Spanish pilot. The 4B service was restored and independently verified healthy. Model selection is pending human quality review.

## Verified candidate and runtime

The Unsloth Qwen3.5-2B Q4_K_M file matched its pinned Apache-2.0 declaration, **1,280,835,840 bytes**, and SHA-256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`. The immutable revision is `f6d5376be1edb4d416d56da11e5397a961aca8ae`. Its embedded Jinja template matched publisher metadata, and the default render matched explicit non-thinking mode. The comparison used the same llama.cpp v1.1.0 build and four-thread CPU settings as the 4B baseline. The pinned 4B and 2B artifacts have different quantization publishers. [Model manifest](../../configs/inference/models.json) · [Comparison commands and rollback](qwen35-2b-comparison-plan.md)

## Standalone throughput

Five repetitions per row. Values are means in tokens/s.

| Workload | Tokens | 4B Q4_K_M | 2B Q4_K_M |
| --- | ---: | ---: | ---: |
| Prompt processing | 128 | 40.77 | 124.30 |
| Prompt processing | 256 | 41.07 | 126.17 |
| Prompt processing | 512 | 38.90 | 126.21 |
| Generation | 32 | 7.75 | 18.70 |
| Generation | 64 | 7.87 | 18.99 |
| Generation | 128 | 7.82 | 18.92 |

The 2B generation means were about 2.4× the aligned 4B means. All 30 standalone samples completed. [2B raw throughput](../../benchmarks/results/qwen35-2b-llama-bench-2026-12-02.jsonl) · [4B standalone baseline](qwen35-4b-llama-bench.md)

## Warm HTTP benchmark

Both native templates produced 87 input tokens for the capped Spanish narrative prompt. Each model completed five streamed requests per cap. The 2B used the same temperature, seed, single slot, and prompt reuse settings as the 4B. Both runs streamed over guest IPv4 loopback.

| Output tokens | 4B median TTFT | 2B median TTFT | 4B median total | 2B median total |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 2.30 s | 0.83 s | 6.24 s | 2.50 s |
| 64 | 2.30 s | 0.86 s | 10.34 s | 4.24 s |
| 128 | 2.28 s | 0.84 s | 18.39 s | 7.72 s |

The 2B completed all 15 streams with zero errors, timeouts, or cached prompt tokens. The longest response took 7.77 seconds. The synthetic capped workload measures load and latency on one prompt. Representative request P95 and reliability remain unmeasured. [2B raw HTTP results](../../benchmarks/results/qwen35-2b-deployed-http-2026-12-02.jsonl) · [4B HTTP baseline](qwen35-4b-deployed-http.md)

## Spanish pilot

Both models answered the same eight synthetic Spanish and Spanglish prompts for human review. The 2B inventory response reached the 96-token cap. Both answers to the crafting-table prompt gave an incorrect recipe. The official guide specifies four planks in the inventory crafting grid. No human scores have been assigned. [Blind review sheet](oracle-spanish-pilot-blind-review.md) · [Official crafting guide](https://www.minecraft.net/en-us/article/how-craft)

## Maintenance and resources

The 4B service stopped at 17:34:37 EST. The 2B standalone run finished at 17:36:20. The temporary 2B server then handled the pilot and HTTP measurements and exited cleanly. The existing 4B service passed its restoration health check at 17:38:30. Independent SSH verification confirmed active and enabled status, one IPv4 loopback listener, the original 4B model, and zero automatic restarts.

The owner measured **12 GiB host memory available** and zero swap-in and swap-out in the five live intervals during the isolated window. The 2B temporary server measured **1.89 GiB RSS** and the guest reported **6.62 GiB available** with the candidate resident. Guest swap counters stayed flat during raw testing and HTTP. Between the end of the 2B tests and the check after restoring 4B, guest swap-out rose by 706 pages. The follow-up four live intervals showed zero swap activity. [Resource samples](../../benchmarks/results/qwen35-2b-comparison-resources-2026-12-02.json)
