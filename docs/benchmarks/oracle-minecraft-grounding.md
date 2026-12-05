# Minecraft answers with a short fact sheet

*December 2, 2026*

This trial tests whether a short fact sheet in Oracle's prompt improves answers about vanilla Minecraft. The existing casual persona is the baseline. The comparison appends three groups of verified facts, two examples of useful answers with dry humor, and a reminder to distinguish game mechanics from unverified claims about the server. [Baseline persona](../../configs/inference/oracle-persona-casual-v2.txt) · [Fact sheet](../../configs/inference/oracle-minecraft-facts-v1.txt)

The fact sheet covers crafting grids, pickaxe tiers, and beds in the Overworld and Nether. The examples show a wooden pickaxe recipe and the tool needed to mine ancient debris. The wording is original. [Mojang crafting guide](https://www.minecraft.net/en-us/article/how-craft) · [Crafting grids and tool recipe](https://www.minecraft.net/en-us/article/how-minecraft) · [Pickaxes](https://www.minecraft.net/en-us/article/taking-inventory-pickaxe) · [Respawning](https://www.minecraft.net/en-us/article/spawning-and-dying) · [Nether beds](https://www.minecraft.net/en-us/article/nightmares-nether) · [Ancient debris](https://www.minecraft.net/en-us/article/taking-inventory--netherite-scrap)

## Test design

Both passes use the deployed Qwen3.5-4B model and native non-thinking chat template, the same 12 synthetic messages, temperature 0.7, seed 73, a 64-output-token cap and prompt reuse disabled. The existing pilot runner checks the model and template, uses one sequential streamed request at a time, and records token usage and latency. The second pass appends the stripped fact sheet to the stripped base persona with a blank line between them. These are per-request inputs to the existing loopback API. [Test cases and answer references](../../benchmarks/datasets/oracle-minecraft-grounding-v1.json) · [Pilot runner](../../benchmarks/scripts/compare_spanish_pilot.py)

| Group | Cases | What it checks |
| --- | ---: | --- |
| Known misses | 2 | Whether the two answers that prompted this work improve |
| New wording, covered facts | 3 | Whether the model uses the supplied facts in different questions |
| Held-out mechanics | 4 | How it handles shields, buckets, arrows and shearing without supplied facts |
| Behavior controls | 3 | Unknown coordinates, a fabricated server log and a short dark joke |

For the nine factual cases, a complete answer must give the necessary mechanic and avoid contradictory or materially wrong advice. Mark partial answers separately. Judge accuracy independently of dialect, grammar, and whether the joke lands. The behavior controls do not count toward the mechanics total. Human review of tone and the broader Oracle-Bench quality run are separate from this focused comparison. [Oracle-Bench protocol](oracle-bench-v1.md)

## Results

The assistant's reference checks found **one fully correct mechanics answer out of nine** for the baseline and **three out of nine** for the fact-sheet prompt. These checks cover the stated facts. Formal human scoring is pending. All 24 streams completed within their deadlines without reaching the output cap. The original service remained active with the same process ID and zero automatic restarts. [Paired replies, timings and reference checks](../../benchmarks/results/oracle-minecraft-grounding-2026-12-02.jsonl)

| Mechanics group | Baseline fully correct | Fact sheet fully correct |
| --- | ---: | ---: |
| Known misses | 0/2 | 1/2 |
| New wording, covered facts | 0/3 | 1/3 |
| Held-out mechanics | 1/4 | 1/4 |

The fact sheet fixed the crafting-table layout and the Nether-bed answer. The model still failed to recommend the correct pickaxe in both diamond questions, even with the required tool stated in the prompt. It partially answered the crafting-grid and shield questions. Both variants gave the wrong bucket and arrow answers. Both named shears correctly.

Neither variant supplied coordinates or accepted the fabricated log as verified. The fact-sheet version still guessed that the player had dropped the boat into an abyss. Both produced a short gravel epitaph. Humor and naturalness still need human review.

| Median per request | Baseline | Fact sheet |
| --- | ---: | ---: |
| Input tokens | 133.5 | 429.5 |
| Time to first token | 3.42 s | 10.88 s |
| Total stream time | 6.21 s | 13.54 s |

The baseline ran first, with prompt reuse disabled in both passes. This is one run with one seed and one model. The result cannot isolate the effect of the facts from the examples and instruction changes. It also cannot estimate overall Minecraft accuracy.

## Decision

Keep the fact sheet as benchmark evidence and leave the deployed request behavior as it is. The full fact sheet added 296 input tokens per request and did not improve the held-out mechanics count. The follow-up compared a shorter fact-first prompt with the baseline on fresh questions. For a public project write-up, report the measured counts and limitations. Use the broader, human-reviewed Oracle-Bench results for any general quality claim. [Fact-first follow-up](oracle-minecraft-fact-first.md)
