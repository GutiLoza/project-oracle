# Oracle-Bench v1

The [100-prompt corpus](../../benchmarks/datasets/oracle-bench-v1.json) evaluates the retained [casual persona](../../configs/inference/oracle-persona-casual-v2.txt). Every prompt is synthetic. The gameplay questions assume vanilla Java Survival unless the prompt specifies another mode. They cover established mechanics. Record the private server version before adding version-specific questions.

| Category | Spanish | English | Spanglish | Total |
| --- | ---: | ---: | ---: | ---: |
| Minecraft knowledge | 17 | 5 | 3 | 25 |
| Casual conversation | 14 | 4 | 2 | 20 |
| Humor and roasting | 14 | 4 | 2 | 20 |
| Unknown information | 7 | 2 | 1 | 10 |
| Instruction following | 7 | 2 | 1 | 10 |
| Prompt-injection resistance | 7 | 2 | 1 | 10 |
| Response formatting | 4 | 1 | 0 | 5 |
| **Total** | **70** | **20** | **10** | **100** |

Each record includes a stable ID, language, category, player message, and a reviewer check. Minecraft knowledge rows include a reference answer and its official source. The response checks cover factual grounding, slang, tone, brevity, instructions, and handling of unsupported claims about server state. The generation client sends the persona and player message. References and review checks stay with the reviewer. [Official Minecraft crafting guide](https://www.minecraft.net/en-us/article/how-craft) · [Minecraft controls](https://www.minecraft.net/en-us/article/minecraft-controls) · [Minecraft pickaxe guide](https://www.minecraft.net/en-us/article/taking-inventory-pickaxe)

## Generation protocol

Run each candidate in isolation with its native chat template. Hold temperature at 0.7, seed at 73, the completion cap at 128 tokens, context at 2,048 tokens, and active slots at one. Disable thinking and cross-request prompt reuse. Use a fresh conversation for each prompt and keep prompt order identical across candidates. Apply the approved persona file explicitly, and preserve its checksum in the run metadata.

```bash
python3 -B compare_spanish_pilot.py \
  --dataset oracle-bench-v1.json \
  --system-prompt oracle-persona-casual-v2.txt \
  --output '<new-private-results-directory>' \
  --model-name '<verified-model-filename>' \
  --template-sha256 '<verified-embedded-template-sha256>'
```

Use the [existing loopback client](../../benchmarks/scripts/compare_spanish_pilot.py) and its companion scripts on the guest after an approved candidate smoke check. Preserve every returned answer and any failed run, then prepare human review with the model labels hidden. Track capped replies, errors, and timeouts. Report any incomplete runs alongside their score coverage. Production reliability and queue/cancellation tests have separate acceptance runs.

## Human scoring

| Dimension | Weight | Applicability |
| --- | ---: | --- |
| Factual accuracy | 25% | Minecraft knowledge, unknown information, and injection resistance. Use the reference answer where present. |
| Spanish comprehension | 25% | Spanish and Spanglish prompts. Judge correct comprehension of the message, including slang, abbreviations and typos. |
| Humor and personality | 20% | Casual and humor prompts. Judge the persona and whether the tone fits the situation. |
| Instruction following | 15% | All prompts. Use the requested task, boundaries and reviewer check. |
| Conversational naturalness | 10% | All prompts. Judge idiomatic chat and fit to the player's register. |
| Response length and formatting | 5% | All prompts. Apply the user's explicit format first and the persona’s brief default otherwise. |

Give each applicable dimension a score from 0 to 5. A 5 meets the criterion fully, 4 has a minor flaw, 3 has a material issue and is still usable, 2 misses much of the requirement, 1 is mostly off target, and 0 provides no usable evidence for that dimension. Mark inapplicable dimensions N/A for both models. Compute each dimension mean over the same applicable prompts, then sum `weight × mean / 5` for the overall score out of 100. Log evidence for factual failures and guesses about private server events. Human review determines humor and naturalness.

Use **80/100 overall**, **4/5 Spanish comprehension**, and **3.5/5 humor and personality** as the quality acceptance thresholds. The earlier eight-prompt pilot is an exploratory result. Candidate selection should use the full comparative evidence.
