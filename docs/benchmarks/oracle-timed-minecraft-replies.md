# Timed Minecraft replies

*December 2, 2026*

This benchmark checks a chat behavior on two topics. An obvious crafting question gets a short reviewed answer with a sarcastic line. A question about regular zombie drops checks a small local reference. A reference check that is still pending after three seconds emits one prewritten joke. The benchmark starts the overall timer when it accepts the question and reserves 50 ms before the 17.5-second limit for cancellation and the fallback. A reference miss returns an honest reply as soon as the miss is known. [Runnable benchmark](../../benchmarks/scripts/timed_minecraft_replies.py)

The reviewed text lists common and rare item drops for regular vanilla zombies. It omits equipment and drop probabilities. The crafting reply specifies one wooden plank per slot in the 2×2 inventory grid. The benchmark uses strict English and Spanish patterns, with synthetic fixtures for unsupported phrasing, variants, modded drops and private server knowledge. [Mojang crafting guide](https://www.minecraft.net/en-us/article/how-craft) · [Rotten flesh](https://www.minecraft.net/en-us/article/taking-inventory--rotten-flesh) · [Carrots](https://www.minecraft.net/en-us/article/taking-inventory--carrot) · [Potatoes](https://www.minecraft.net/en-us/article/taking-inventory--potato) · [Iron ingots](https://www.minecraft.net/pt-br/article/taking-inventory--iron-ignot)

## Method

The prototype runs offline and emits timed events in the same process. Two cases inject a four-second and a 25-second wait to exercise the notice and cancellation. A separate comparison sends the first six questions, unchanged, to the current Qwen3.5-4B service with the accepted casual persona, temperature 0.7, seed 73, no prompt reuse and one sequential stream at a time. The baseline measures the existing persona's stream under its usual 25-second benchmark deadline. The prototype measures the new 17.5-second delivery path independently.

The withheld notice on fast replies, its single delivery on slow replies, and the final deadline are asserted by the benchmark. Simulated waits demonstrate local control flow. They cannot measure real inference queueing, Minecraft chat delivery, or whether a backend releases its inference slot after cancellation.

## Results

The assistant's reference checks found **4 of 4** correct reviewed replies and **0 of 4** fully correct live baseline replies on the matched zombie and crafting questions. The live model invented zombie drops and gave incorrect crafting instructions. The six live streams completed in a median **5.89 s**. The service stayed active with the same process ID and zero automatic restarts. [Timed events, baseline streams and reference checks](../../benchmarks/results/oracle-timed-minecraft-replies-2026-12-02.jsonl)

| Scenario | Interim joke | Final reply |
| --- | ---: | ---: |
| Reviewed answer available locally | None | Under 1 ms in-process |
| Simulated four-second reference check | 3.00 s | Reviewed answer at 4.00 s |
| Simulated stalled check | 3.00 s | Fallback at 17.45 s; pending task cancelled |
| Reference miss known immediately | None | Honest fallback under 1 ms in-process |

The English zombie reply was “Regular zombies can drop rotten flesh and, rarely, an iron ingot, carrot, or potato. Grim little grocery run.” The patterns recognized an alternate Spanish phrasing and abstained on modded drops, drowned, drop probabilities, and an unknown theft. The English question “Do zombies drop anything besides rotten flesh?” also fell outside the patterns even though the reference would have helped.

The pilot demonstrates the timing behavior and the accuracy benefit for two authored topics. Its in-process times exclude network and chat delivery. A follow-up widened the paraphrase set and checked for false matches. A later integration test can measure the 17.5-second cap from player-message arrival through actual queue wait and delivery, including backend cancellation. [Minecraft paraphrase benchmark](oracle-minecraft-matching.md)

## Elytra spelling check

A live human-review question used a misspelled item name. The live 4B reply treated the item as unknown, and a retry with the standard English spelling recognized it but gave incorrect advice. The offline prototype now treats `elytra`, `elytras`, `elitra` and `elitras` as spellings of the same item when the whole question asks where or how to get it. The reviewed reply directs the player to an item frame inside an End ship. Unclear terms, repair questions, custom-server conditions, and combined requests fall through to a short uncertainty joke. [Minecraft Help on End ships](https://help.minecraft.net/hc/en-us/articles/360059615491-Rare-Structures-in-Minecraft)

All 22 fixtures passed, including the original timing checks, five answerable spelling or phrasing variants, and five lookalikes that correctly fell through to the fallback. The owner's original question also returned the reviewed answer in a separate test. Its text is outside the recorded benchmark cases. This change applies to the offline prototype. [Spelling benchmark results](../../benchmarks/results/oracle-elytra-spelling-2026-12-02.jsonl)

## Bilingual fallback check

The prototype has three reviewed uncertainty lines in Spanish and three in English. The caller can select English explicitly. Spanish is used for Spanish, mixed, or unset language selections. When a reference lookup immediately misses, the prototype picks a line from the selected pool and sends it without waiting or asking the model. A slow check can still send its notice, and a deadline expiry uses a distinct timeout line. Random selection permits repeated lines across requests.

A seeded test repeated the same unsupported question 20 times for each of the four language selections. All three lines from the appropriate pool appeared in each group. The 24-case timed suite passed, including mixed and unset language inputs and the 17.5-second timeout. These checks use caller-supplied language labels. [Timed results](../../benchmarks/results/oracle-bilingual-fallbacks-2026-12-02.jsonl) · [Persona comparison](oracle-persona-language.md)
