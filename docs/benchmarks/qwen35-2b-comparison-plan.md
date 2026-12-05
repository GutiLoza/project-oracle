# Qwen3.5-2B candidate comparison

The comparison completed on December 2, 2026. The 4B service was restored and independently verified. [Measured results](qwen35-2b-comparison.md)

## Purpose

The four-thread Qwen3.5-4B baseline averaged 7.75–7.87 generation tokens/s. Compare the pinned Qwen3.5-2B Q4_K_M artifact at the same guest resources, four-thread CPU settings, and matched workloads. Evaluate the embedded native templates and hold the effective request settings fixed. The artifacts come from different quantization publishers, so the results are comparisons of the pinned artifacts. [Model manifest](../../configs/inference/models.json)

## Implementation

1. Download the approved 1,280,835,840-byte file from Unsloth revision `f6d5376be1edb4d416d56da11e5397a961aca8ae` into the Oracle guest’s private model staging directory. Recheck the publisher’s Apache-2.0 declaration, byte count, and expected SHA-256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`. Verify the on-disk file before promotion.
2. While the 4B service is active, capture one answer per prompt from the [eight-prompt Spanish pilot](../../benchmarks/datasets/oracle-spanish-pilot-v1.json). Use the same prompt messages, temperature `0.7`, seed `73`, and 96-token cap for both models. The crafting-table reference comes from the game’s official crafting guide. [Minecraft crafting guide](https://www.minecraft.net/en-us/article/how-craft)
3. With interactive sudo, stop the 4B inference service and verify no model server remains. Run the [maintenance runner](../../benchmarks/scripts/standalone_llama_bench.sh) in its `compare-2b` profile. The raw command uses `-p 128,256,512 -n 32,64,128 -r 5 -t 4 -ngl 0 -o jsonl`, aligned with the existing 4B baseline. Its timeout and that of the subsequent HTTP test share a 12-minute testing window.
4. Start the 2B temporarily on `127.0.0.1:8080` with four generation and batch threads, a 2,048-token context, one slot, reasoning off, and prompt reuse disabled. Verify the embedded template checksum and that default rendering matches explicit non-thinking mode. Capture the matched pilot and replay the 15-request 32/64/128-token HTTP matrix. The temporary server stops at completion.

```bash
bash standalone_llama_bench.sh \
  '<verified-2b-gguf>' '<new-private-results-directory>' compare-2b
```

Stage the [pilot runner](../../benchmarks/scripts/compare_spanish_pilot.py), [HTTP client](../../benchmarks/scripts/loopback_smoke.py), [HTTP benchmark](../../benchmarks/scripts/deployed_http_benchmark.py) and pilot JSON beside the maintenance runner. Publish model-independent labels in the review sheet. Keep the answer key and raw model-labeled responses outside the sheet. Record human scoring separately.

## Impact, verification, and rollback

The download uses about 1.28 GB of guest disk. The 4B remains the deployed model. Only Oracle’s loopback inference is affected during the isolated window. Check owner-reviewed host memory, swap activity, and production service health. Stop on host available memory below 4 GiB, sustained new swapping, or production impact. A health or template failure stops further requests.

The runner restores the existing 4B service after the candidate server exits, including failure or timeout. If restoration requires manual intervention, first confirm the candidate process stopped, then run `sudo systemctl start oracle-inference.service` and verify active and enabled state and `GET /health` at `127.0.0.1:8080`. Retain partial results for diagnosis. Verify 30 raw samples, 15 capped HTTP streams, matched pilot prompts, and restored service health before drawing a comparison.
