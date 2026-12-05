# Oracle casual persona pilot

*December 2, 2026*

The owner wanted Oracle to sound like a friend in Minecraft chat, with relaxed grammar and drier, sometimes darker humor about the game. The retained [persona draft](../../configs/inference/oracle-persona-casual-v2.txt) gives a default range of 8–25 words, uses the player’s language, and includes two short examples of chat rhythm and uncertainty.

## Matched replay

The existing 4B service answered the same [eight synthetic pilot prompts](../../benchmarks/datasets/oracle-spanish-pilot-v1.json) for each variant. All trials used temperature 0.7, seed 73, a 96-token cap, reasoning off, and zero cross-request cached prompt tokens. Only the persona text varied by design. The runs were separated in time, so the latency figures describe these observations.

| Persona | Median reply words | Median prompt tokens | Median TTFT | Median total latency | Replies at token cap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original pilot | 32.5 | 111 | 2.81 s | 9.33 s | 0/8 |
| Longer instructions | 34.5 | 159 | 4.02 s | 10.01 s | 0/8 |
| Compact instructions | 51.5 | 102 | 2.66 s | 14.68 s | 5/8 |
| Draft with examples | 15 | 141 | 3.48 s | 6.33 s | 0/8 |

The version with examples produced the shortest replies. All eight landed between 11 and 18 words. Tone remained uneven and some jokes still felt forced. The crafting-table reply remained incorrect, and the reply about missing gold still speculated. Human tone and quality scoring remain open. The draft is a request-level system prompt. The running service completed the replay with the same process ID and zero restarts.

## Reproduction

Run the [pilot client](../../benchmarks/scripts/compare_spanish_pilot.py) and its existing helpers on the Oracle guest with the 4B already resident. Select a fresh output directory.

```bash
python3 -B compare_spanish_pilot.py \
  --dataset oracle-spanish-pilot-v1.json \
  --system-prompt oracle-persona-casual-v2.txt \
  --output '<new-private-results-directory>' \
  --model-name Qwen3.5-4B-Q4_K_M.gguf \
  --template-sha256 a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715
```

[Persona replay records](../../benchmarks/results/oracle-casual-persona-2026-12-02.jsonl) contain the three candidate prompts, their hashes, all 24 generated replies, and raw timing fields. The next comparison can reuse the retained draft across models.
