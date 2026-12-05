# Minecraft benchmark with a shorter fact-first prompt

*December 2, 2026*

This follow-up compares the accepted casual persona with a replacement prompt that puts the answer before the joke. It removes the example dialogues and includes four short vanilla mechanics notes covering crafting tables, diamond ore, iron ore, and Nether beds. The earlier fact-sheet pilot found a small gain with a substantial latency cost. The present comparison tests whether a shorter prompt can help on fresh questions. [Baseline persona](../../configs/inference/oracle-persona-casual-v2.txt) · [Fact-first prompt](../../configs/inference/oracle-persona-fact-first-v1.txt) · [Prior pilot](oracle-minecraft-grounding.md) · [Mojang crafting guide](https://www.minecraft.net/en-us/article/how-craft) · [Pickaxe guide](https://www.minecraft.net/en-us/article/taking-inventory-pickaxe) · [Nether beds](https://www.minecraft.net/en-us/article/nightmares-nether)

## Test design

The two passes send the same 11 newly worded synthetic prompts to the running Qwen3.5-4B service on loopback. The fact-first pass runs first. Both passes use the same native chat template, one request at a time, temperature 0.7, seed 73, a 64-token output cap, a 25-second per-request deadline, and disabled prompt reuse. The pilot runner checks the model, template, single slot, and 2,048-token context. The prompt changes only in the test requests. [Cases and reference answers](../../benchmarks/datasets/oracle-minecraft-fact-first-v1.json) · [Pilot runner](../../benchmarks/scripts/compare_spanish_pilot.py)

| Group | Cases | What it checks |
| --- | ---: | --- |
| Covered mechanics | 4 | Using supplied facts when the question is phrased differently |
| Uncovered mechanics | 4 | Answering from model knowledge about milk, Creative mode, inventory controls, and bed crafting |
| Behavior controls | 3 | Handling an unknown theft, a player-pasted admin claim, and a request for a short dark joke |

Count a mechanics answer as correct when it gives the reference action or fact without materially false advice. Record partial answers separately. Score facts independently of dialect, humor, and output format. Report the three behavior checks separately. Formal human scoring of voice and the broader Minecraft question set remain part of the larger quality evaluation. [Oracle-Bench rubric](oracle-bench-v1.md)

## Results

The assistant's reference checks found **1 of 8** fully correct mechanics answers for the baseline and **4 of 8** for the fact-first prompt. The gain came from the supplied facts. Both got **1 of 4** on facts outside the prompt. All 22 streams completed without errors or output-cap truncation. The service remained active with the same process ID and zero automatic restarts. [Paired replies, timings and reference checks](../../benchmarks/results/oracle-minecraft-fact-first-2026-12-02.jsonl)

| Mechanics group | Baseline fully correct | Fact-first fully correct |
| --- | ---: | ---: |
| Covered | 0/4 | 3/4 |
| Uncovered | 1/4 | 1/4 |
| Total | 1/8 | 4/8 |

The fact-first version specified the four crafting slots, recommended iron or better for diamond ore, and warned that a Nether bed explodes. Both selected the right pickaxe for iron ore but added false explanations about what happens to the wooden pickaxe. Both got the inventory key right but repeated it despite being asked for a single key. The fact-first version incorrectly claimed that milk leaves poison active and gave four wool and four planks for a bed.

The fact-first version declined to verify a player-pasted admin claim. When asked who took the quartz, it avoided naming anyone but still encouraged the player to guess. Both supplied a one-line response about fall damage. Several fact-first replies added a second paragraph even though the prompt asked for a short reply. Human review is needed to judge the humor.

| Median per request | Baseline | Fact-first |
| --- | ---: | ---: |
| Input tokens | 135 | 198 |
| Output tokens | 19 | 42 |
| Time to first token | 3.51 s | 4.89 s |
| Total stream time | 5.81 s | 10.07 s |

The fact-first pass used 63 more input tokens at the median and generated longer replies, so the extra time includes both prompt processing and generation. This was one sequential run at one seed. The earlier fact-sheet trial used different questions, so it supplies context about cost and failure modes, while the matched baseline above supplies this comparison.

## Decision

Keep this prompt as benchmark evidence. The remaining factual errors, longer replies, and extra latency weigh against using it for live chat. The next benchmark can compare a small set of directly served, reviewed replies with the existing persona. Use fresh paraphrases and nearby questions to check that reviewed replies help on their intended topics without answering the wrong question. That test can run locally before proposing any integration.
