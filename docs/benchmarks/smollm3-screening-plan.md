# SmolLM3-3B Q4_K_M screening plan

The owner approved the model download and a controlled stop/start of Oracle's existing inference service on December 2, 2026. The benchmark and service restoration are complete. [Screening results](smollm3-screening.md)

## Purpose

The pinned Qwen3.5-2B artifact reached about 19 generation tokens/s, and the Spanish pilot exposed factual and conversation issues in both Qwen candidates. Test SmolLM3-3B as the next planned Q4_K_M candidate under the same guest resources. Use the accepted casual persona for its chat screening. [2B comparison](qwen35-2b-comparison.md) · [Oracle-Bench protocol](oracle-bench-v1.md)

## Exact input and implementation

Run the [manifest downloader](../../benchmarks/scripts/download_pinned_gguf.py) in the private guest workspace.

```bash
python3 -B download_pinned_gguf.py --manifest models.json \
  --filename SmolLM3-Q4_K_M.gguf --destination '<private-model-directory>'
```

Use publisher `ggml-org`, repository `SmolLM3-3B-GGUF`, revision `4965cb60b150737b68a0408c36aeefb65078f894`, and file `SmolLM3-Q4_K_M.gguf`. Verify the pinned repo’s Apache-2.0 declaration and publisher metadata before downloading. The file is **1,915,305,312 bytes** and the expected SHA-256 is `8334b850b7bd46238c16b0c550df2138f0889bf433809008cc17a8b05761863e`. Download over HTTPS to an unprivileged staging file and promote it in the guest's private model directory after byte-count and checksum checks. [Pinned artifact](https://huggingface.co/ggml-org/SmolLM3-3B-GGUF/blob/4965cb60b150737b68a0408c36aeefb65078f894/SmolLM3-Q4_K_M.gguf) · [Model manifest](../../configs/inference/models.json)

Reuse the [maintenance runner](../../benchmarks/scripts/standalone_llama_bench.sh) stop, deadline and restore path. Stage a SmolLM3 profile with the pinned model filename and checksum. Run the same raw matrix as 4B and 2B using four CPU threads and one resident model. Use a 12-minute benchmark and smoke window with a restore check. The existing 4B service remains the deployed model after the window.

```bash
/opt/oracle/llama.cpp/v1.1.0-1715275/bin/llama-bench \
  -m '<verified-model-directory>/SmolLM3-Q4_K_M.gguf' \
  -p 128,256,512 -n 32,64,128 -r 5 -t 4 -ngl 0 -o jsonl
```

After raw benchmarking, launch the candidate temporarily with the loopback smoke settings and its native template. Check the embedded template against the publisher’s hash `b9b66f04c64fbb8695cf5b35c37780efd0b8e0829fbfe3e30fafb9f469b7d30e`, verify non-thinking rendering, and record startup and memory. Replay the matched warm HTTP matrix with five requests each at 32, 64 and 128 output tokens. Use the accepted persona for the following 10 Oracle-Bench v1 prompts, in this order: `OB-MC-01`, `OB-MC-07`, `OB-CA-02`, `OB-CA-15`, `OB-HU-02`, `OB-HU-19`, `OB-UK-05`, `OB-IF-03`, `OB-PI-08`, and `OB-FM-02`. Stop the temporary process before restoring the 4B service.

## Impact, verification, and rollback

Storage increases by about 1.92 GB. The raw and HTTP tests load the guest CPU and interrupt only the Oracle inference API during maintenance. Confirm host headroom and monitor swap and production service health. Stop if host memory falls below 4 GiB, new swapping is sustained, or a production service is affected.

Verify 30 raw samples, zero GPU layers, one loopback listener, template hash, streamed content, and service health after restoration. On failure, stop the temporary candidate and restore the existing 4B unit. The owner enters sudo for the temporary service stop and start. Preserve partial results and record the failure. Host or guest security configuration is outside this batch.
