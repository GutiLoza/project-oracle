# Oracle 4B thread sweep

The owner approved the maintenance window on December 2, 2026. The run completed and the service was restored. [Sweep report](qwen35-4b-thread-sweep.md)

## Purpose

Measure how the current Qwen3.5-4B Q4_K_M model scales from one to four CPU threads. The four-thread baseline measured 7.75–7.87 generation tokens/s and about 98% guest non-idle CPU. Use the same model, build, and guest resources to identify whether an alternative thread count improves generation or preserves near-baseline throughput with fewer busy vCPUs. Compare prompt processing and generation separately.

## Approved run

Use one approved maintenance window on the Oracle guest. Stop the inference service, run the two synthetic workloads with five repetitions per thread count, and start the service again. This makes eight workload rows and 40 measured samples. Use 128 prompt tokens and 64 generation tokens so both stages match raw baseline cases. The 12-minute cap applies to the benchmark process. Allow additional time for model readiness after service restart. [Pinned llama-bench thread syntax](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/llama-bench/README.md#different-numbers-of-threads)

```bash
/opt/oracle/llama.cpp/v1.1.0-1715275/bin/llama-bench \
  -m '<verified-model-path>/Qwen3.5-4B-Q4_K_M.gguf' \
  -p 128 -n 64 -r 5 -t 1,2,3,4 -ngl 0 -o jsonl
```

Use the existing [maintenance runner](../../benchmarks/scripts/standalone_llama_bench.sh) with its new `thread-sweep` profile. It verifies the binary and model checksums, checks that the service has stopped before loading weights, logs guest VM activity, and checks health and loopback bind after restoring the service. Run it in the owner’s SSH terminal so the approved stop and start use interactive sudo.

```bash
bash standalone_llama_bench.sh \
  '<verified-model-path>/Qwen3.5-4B-Q4_K_M.gguf' \
  '<new-private-results-directory>' thread-sweep
```

## Impact, verification, and rollback

Only the Oracle inference API will be offline during the planned maintenance. CPU load will vary with the tested thread count. Confirm host available memory, swap behavior, and production service health for the run. Stop if host available memory falls below 4 GiB, sustained new swapping develops, or production health deteriorates.

The runner attempts an immediate service restore if interrupted or timed out. If the sudo credential expires, it prompts for interactive authorization before starting the unit. If automatic restoration needs attention, run `sudo systemctl start oracle-inference.service`, confirm active and enabled state and the sole IPv4 loopback bind, and query `/health`. Keep partial benchmark records for diagnosis. Verify all 40 samples before comparing mean throughput, variation, and CPU utilization. The sweep leaves the deployed service settings as configured.
