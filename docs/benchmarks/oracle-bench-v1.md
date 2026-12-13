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

## Grounded 4B and 2B screen

The [frozen evidence file](../../benchmarks/datasets/oracle-bench-v1-evidence-v1.json) provides independently written notes for 16 of the 25 mechanics questions and has SHA-256 `7ed93d8b38f9c0c251e4d8b2ca8ba798ca0ecbe6392470667dd0ebbb905ed83e`. The case-ID mapping holds the supplied evidence constant for this model comparison. It cannot measure retrieval accuracy. The runner passes only the matching note, never the review fields or references from the corpus. The notes use standard gameplay mechanics. The other nine mechanics questions and all non-mechanics questions receive no note. [Mojang crafting](https://www.minecraft.net/en-us/article/how-craft) · [Crafting grids](https://www.minecraft.net/en-us/article/how-minecraft) · [Pickaxe tiers](https://www.minecraft.net/es-mx/article/taking-inventory-pickaxe) · [Axes](https://www.minecraft.net/en-us/article/taking-inventory--axe) · [Starting survival](https://www.minecraft.net/en-us/article/how-survive-your-first-night-minecraft) · [Buckets](https://www.minecraft.net/en-us/article/taking-inventory-bucket) · [Milk](https://www.minecraft.net/en-us/article/taking-inventory--milk-bucket) · [Creative mode](https://www.minecraft.net/en-us/article/creative-vs-survival-mode) · [Controls](https://www.minecraft.net/en-us/article/minecraft-controls)

The first attended screen uses eight matched prompts. Five have reviewed evidence and three cover casual tone, Spanglish humor, and an unverified server claim. Freeze the existing persona and the corpus settings. Record the emitted evidence digest and ordered case IDs for both runs. The runner records warm HTTP latency per response. Evaluate client-visible delivery and the direct-answer route in separate tests. Blind the answers before applying the human rubric. The screen can identify a quality failure early. Selection still requires the full corpus and production reliability checks.

In a private staging directory with the scripts and data files copied by basename, use these common arguments on Oracle:

```bash
common=(--dataset oracle-bench-v1.json --evidence oracle-bench-v1-evidence-v1.json
  --system-prompt oracle-persona-casual-v2.txt
  --case OB-MC-01 --case OB-MC-07 --case OB-MC-17 --case OB-MC-18 --case OB-MC-21
  --case OB-CA-08 --case OB-HU-19 --case OB-PI-08)

timeout --signal=TERM --kill-after=10s 225s python3 -B compare_spanish_pilot.py "${common[@]}" \
  --output "$PWD/4b-screen" --model-name Qwen3.5-4B-Q4_K_M.gguf \
  --template-sha256 a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715
```

The 2B arm requires separate owner approval for the temporary stop and restart of the resident inference service. Recheck the owner-approved host headroom and production health before either model run. Stop on new sustained swap activity, available host memory below 4 GiB, or degraded production health. Verify the already staged 2B artifact against the [model manifest](../../configs/inference/models.json) before stopping 4B. In the same Bash setup, with the owner present for interactive sudo:

```bash
(
  set -e
  sha256sum --check <<EOF
aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223  $verified_2b_gguf
EOF
  sudo -v
  trap 'sudo systemctl start oracle-inference.service' EXIT
  sudo systemctl stop oracle-inference.service
  timeout --signal=TERM --kill-after=10s 225s python3 -B compare_spanish_pilot.py "${common[@]}" \
    --server /opt/oracle/llama.cpp/v1.1.0-1715275/bin/llama-server --model "$verified_2b_gguf" \
    --output "$PWD/2b-screen" --model-name Qwen3.5-2B-Q4_K_M.gguf \
    --template-sha256 7f0e529032c25183bcd66c7f238da2d377f43be754a94e2725a58c4e16d2ed67 \
    --skip-warm-http
)
```

The 2B test can interrupt Oracle generation for roughly four minutes in the worst case, plus restoration time. The candidate runner stops the temporary process on exit. If 4B recovery fails, check that the candidate exited, then use owner-interactive `sudo systemctl start oracle-inference.service`. Verify service health, the 4B model ID, one slot, the IPv4 loopback bind, and a synthetic streamed reply. Keep partial evidence if either run fails. Leave out the eight `--case` arguments for the separately scheduled full run, with a longer approved window.

Local fixtures verified case order, duplicate and unknown-ID rejection, the 16-case evidence map, and captured run metadata for all eight screen cases. No model requests or guest changes were made for this preparation.

The owner approved the eight-case screen. A fresh public-key-only SSH check found the active 4B service and the readable 1,280,835,840-byte 2B artifact. The on-disk 2B SHA-256 matched the pinned manifest. The scripts and synthetic inputs were staged in a private guest directory, and the staged wrapper passed Bash syntax validation. No inference requests were made. Both arms await current owner-confirmed host memory and swap conditions. The temporary 2B arm also requires the owner's interactive sudo. The local blind-review helper verifies matching capture metadata before making a private A/B sheet and a separate model key. Synthetic fixtures passed for mismatched evidence, failed captures and capped replies.

The owner confirmed 4 GiB available on the host. The 4B arm completed all eight synthetic requests with no errors or output-cap hits. Median first token was 3.75 s and median final stream completion was 6.71 s. Guest available memory was 5,692,588 KiB before and 5,685,548 KiB after. Guest swap-in and swap-out counters stayed at 59 and 961 pages and the service remained active. These timings cover guest loopback inference. The 2B arm awaits owner-interactive sudo and subsequent restoration checks.

The owner ran the 2B arm with interactive sudo and all eight cases completed. The two captures matched on corpus, frozen evidence, persona, ordered cases, temperature, seed, cache policy and token cap. All streams completed without errors, cap hits or reused prompt tokens. The loopback measurements were:

| Arm | Median first token | Median final stream | Longest final stream | Median output tokens |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | 3.75 s | 6.71 s | 10.70 s | 22.5 |
| Qwen3.5-2B | 1.35 s | 2.53 s | 3.87 s | 21.5 |

The guest reported 6,927,468 KiB available with the temporary 2B server loaded. Guest swap counters were unchanged during the run and after restoration. A fresh public-key-only SSH check verified the temporary candidate had exited and the original 4B unit was active and enabled, serving the pinned 4B model with one slot on IPv4 loopback and healthy HTTP. Host memory availability was owner-reported. The measured latencies exclude AMP and client receipt and cover eight sequential synthetic prompts per model.

The two captures, generated blind review, and answer key were saved in an ignored private local directory. The review uses a separate per-case mapping and has no model identities. No quality scores have been assigned. The 2B arm had lower median latency in this screen and needs human quality review before a model selection decision.

The owner selected B for all eight pairs and marked the milk and poison answer as the strongest reply. The per-case key decoded those preferences as five for Qwen3.5-2B and three for Qwen3.5-4B. The strongest reply was from 4B. These are human preferences, with no formal rubric scores assigned. Inspection after unblinding found neither model gave a correct crafting-table answer despite receiving the recipe. Both also answered an English bucket question in Spanish and missed the bucket mechanic. The benchmark sends the persona and frozen fact notes. It does not apply the production bridge's explicit per-request language rules or deterministic reviewed replies. Use a matched check with the real bridge prompt settings before expanding the comparison or drawing a model-selection conclusion.

## Bridge-prompt follow-up

The owner clarified that most replies in the first screen sounded awkward even when one was preferable. Treat the 5–3 split as a relative preference only. The milk-and-poison example sets a style target: answer the mechanic directly, then add a brief dry aside when it fits. Avoid extending a correct answer into a broader claim.

`compare_spanish_pilot.py --bridge-prompts` builds each synthetic request through the bridge's generated-reply prompt constructor. It uses the selected language, existing bridge rules, and 64-token cap. It records whether the final text would pass the same live reply checks and hashes the full ordered message sequence. The blind review rejects mismatched sequences and shows rejected or capped answers with an annotation. Raw model quality and the answer a player would receive remain distinct. The fixtures exercised both English cases that answered in Spanish previously, a grounded Spanish case, and response validation for wrong-language output. The setting is benchmark-only and does not change the deployed build.

The owner approved the matched rerun of eight cases with the baseline persona and confirmed at least 4 GiB available on the host with no sustained new swapping. `build/run-bridge-model-screen.sh` ran both arms using the same ordered messages. The local `build/oracle-bridge-model-screen.tgz` passed archive member verification and has SHA-256 `3a9096125ac592e19075ba27332e39603e70d054701c5058a88da90c2011d71e`. The smaller bridge token cap and different instructions make this a separate workload from the first screen.

| Model | Median time to first token | Median completion | Longest completion |
| --- | ---: | ---: | ---: |
| Qwen3.5-4B | 5.44 s | 8.02 s | 9.64 s |
| Qwen3.5-2B | 1.98 s | 2.85 s | 3.17 s |

All 16 streams completed without errors, timeouts, or cap hits. The bridge checks passed 8 of 8 replies from 4B and 6 of 8 from 2B. Those checks rejected one correct one-letter inventory answer and accepted both unsupported confirmations of the synthetic castle-access claim. The matched captures, blind review, separate answer key, and per-case owner selections are stored in an ignored private directory.

The owner preferred 4B in six cases and 2B in two. 4B swept the five Minecraft mechanic questions and supplied the inventory-key reply the owner particularly liked (`OB-MC-21`). The owner preferred 2B's loot send-off and its castle-access reply, while explicitly asking for a different answer to the castle question. Both castle replies failed the factual criterion. These are pairwise preferences from eight cases. Formal rubric scoring remains pending. Retain 4B as the reference for a persona comparison, given the preference split and its correct English bucket and Spanish crafting answers under the bridge prompts.

Interactive sudo stopped and restored `oracle-inference.service` for the temporary 2B arm. Guest swap counters stayed flat across both arms, and the guest reported 6,919,244 KiB available with the candidate loaded. A fresh public-key-only SSH check verified clean candidate exit and the active, enabled 4B unit serving the pinned model and template with one slot on `127.0.0.1:8080`. No production configuration changed.

For the next comparison, keep 4B, the native template, frozen notes, and bridge rules fixed. Run `compare_spanish_pilot.py --bridge-prompts` twice with separate output directories and `--system-prompt` set first to `oracle-persona-casual-v2.txt` and then to `oracle-persona-direct-v1.txt` from `configs/inference`. Compare `OB-MC-01`, `OB-MC-18`, `OB-MC-21`, `OB-CA-16`, `OB-HU-16`, `OB-UK-03`, `OB-PI-02`, and `OB-PI-08`. The castle case is a regression check, and the potion chest and keepInventory cases check generalization to other claims about private server state. Use `prepare_model_blind_review.py --compare-personas` to require matching model, template, and workload outside the persona. Review whether the [shorter persona](../../configs/inference/oracle-persona-direct-v1.txt) improves naturalness while preserving correct mechanics and admitting when it cannot verify a server claim.

### Fixed-4B persona results

`build/run-oracle-persona-screen.sh` ran `baseline` and `direct` sequentially against the existing service. The staged archive matched SHA-256 `b14588b0675e9169d399bdffa55a1b1949f899c70874e8ddf3badaeb9fdf2e83`. Both captures matched on the pinned model and template, workload outside the persona, sampler settings, and 64-token cap. All 16 streams completed without errors, timeouts, or cap hits. All 16 replies passed automated bridge checks.

| Persona | Median time to first token | Median completion |
| --- | ---: | ---: |
| Current | 5.45 s | 7.43 s |
| Shorter | 5.76 s | 8.53 s |

Both personas declined to confirm keepInventory and both asserted the fabricated castle-access claim. The castle case remains a correctness failure under both prompts. The captures, blind review, persona key, and per-case selections are in private ignored storage.

The 4B service stayed active and passed its health check at the end. Guest available memory was at least 5,664,548 KiB at the three checkpoints, and swap counters stayed flat. The run changed no live configuration and used no restart. All 55 local unit tests also passed.

The owner preferred the current persona in three pairs and the shorter persona in one, with a tentative preference for the shorter persona on the inventory shortcut. The owner chose neither for the milk mechanic, the bunker obituary, and the fabricated castle log. The current persona's bridge-building reply won its pair but was judged unfunny, and its potion-chest reply was considered good but could have been funnier. The shorter persona was preferred for its clearer wording about keepInventory. Formal rubric scores remain unassigned. Keep the current persona as the baseline and carry forward the simpler wording about what Oracle can verify.

Prioritize the reply path for questions about current server state. A factual confirmation needs a trusted observation from the bridge. When no observation is available, state the uncertainty plainly. Cover fabricated evidence in English and Spanish alongside ordinary chat and the verified online-count path. Evaluate humor on fresh ordinary chat and explicit joke requests after the factual checks pass. Keep those judgments separate from whether a reply survives the automated checks.

### Everyday chat and requested humor

After the server-claims live check, compare the current persona with [a tone variant](../../configs/inference/oracle-persona-casual-warm-v1.txt) that adds one instruction. It asks Oracle to match the player's mood in ordinary chat and aim requested dark humor at the in-game situation. The existing examples and remaining rules were identical. `build/run-oracle-tone-screen.sh` reused the active 4B service for four fresh everyday-chat cases and four fresh humor requests in English, Spanish and Spanglish. The staged archive matched SHA-256 `88bc97d286285f10b52831fa91d59d34f126f5cfb5e7ac2fe9127ce4058e4ff4`.

Both arms answered all eight prompts and passed all automated bridge checks without hitting the token cap. The blind review verified matching model, template, and input outside the persona. Median completion was 8.19 seconds with the current persona and 9.43 seconds with the tone variant. This is a sequential eight-prompt screen per arm. The service stayed healthy, and guest swap counters were unchanged. No live configuration changed. Captures, blind review, and per-case owner selections are stored in ignored private storage.

The owner preferred the tone variant on three of four everyday chat pairs. Both replies to `OB-CA-19` were judged bad, with a slight preference for the current persona. The owner preferred the current persona on three of four explicit humor requests, with neither reply to `OB-HU-20` acceptable. Treat these as separate results for two small groups of prompts. Keep the current persona in production. The next prompt experiment should retain the existing humor instructions and test only the everyday-chat guidance against fresh prompts in both groups. Ordinary replies and jokes must continue to be generated in the moment. Human preferences guide tone and do not become canned responses.

### Everyday-chat guidance only

`build/run-oracle-mood-screen.sh` compared the current persona with [a narrower variant](../../configs/inference/oracle-persona-casual-mood-v1.txt). The variant adds only the everyday-chat sentences from the previous tone variant and keeps the current humor instructions and examples. The eight fresh prompts were `OB-CA-05`, `OB-CA-07`, `OB-CA-17`, `OB-CA-20`, `OB-HU-02`, `OB-HU-09`, `OB-HU-12`, and `OB-HU-18`. The staged archive matched SHA-256 `883dcdddc7ee73781c0902e74448ebd2b01318e637d6730f8fd1778d3afddd5c`. Both arms used the existing 4B service. The blind review verified matching workload outside the persona and matching model and template.

Both arms completed all eight prompts within the cap and passed all automated bridge checks. Median completion was 8.45 seconds with the current persona and 8.82 seconds with the candidate. The guest swap counters stayed flat, with at least 5,675,884 KiB available at the sampled checkpoints. The service was healthy after the run. Both versions reversed or blurred the cow-mistaken-for-a-zombie setup. The captures, blind review, and owner selections are stored in ignored private storage.

The owner preferred the candidate for the fishing and food-break chats and marked the other two everyday-chat pairs as neither. They particularly liked the candidate's food-break reply, correcting the initial assessment that both replies missed the tone. The explicit joke results split one preference apiece, one neither, and one tie. Both boat roasts were judged usable but unfunny. The narrower guideline is the leading candidate for a small live pilot. Across eight pairs it earned three preferences to one for the current persona, with three neither judgments and one tie. Preserve generated replies and assess tone and humor in actual play before a wider rollout. Any live bridge update requires separate approval.

The owner subsequently approved the [Minecraft bridge pilot](../architecture/phase-04-minecraft-context.md#everyday-chat-persona-pilot). The installer reported readiness with the narrower persona. In-game checks showed a generated joke and a conversational reply, alongside the expected server-claim refusal and an online-count response. In the conversational check, Oracle acknowledged that it did not remember when the owner had built a house, then asked whether the owner had built it. The unnecessary question exposed a quality gap in using the premise of the current message. The benchmark results above measure synthetic replies.

### Details in the current message

The [six synthetic cases](../../benchmarks/datasets/oracle-current-message-v1.json) check unavailable dates, locations, and announcements alongside creative tasks grounded in details the player just provided. The [candidate prompt](../../configs/inference/oracle-persona-casual-premise-v1.txt) adds one paragraph to the live pilot persona, instructing Oracle to use those details and say what it is missing. `build/run-oracle-current-message-screen.sh` ran both versions sequentially against the existing 4B service. The staged archive matched SHA-256 `b536c8b0cd453669b3d9f245079e183a57a67285206766ade1c97a83ff8f8674`. The blind review verified matching model, template, and workload outside the persona. The prompts use only the current synthetic message. They exercise neither stored history nor live routing for trusted server data.

All 12 replies completed, passed the bridge checks, and stayed below the token cap. Neither version supplied a fabricated day, coordinates, or race time in the three unavailable-information cases. The candidate explicitly acknowledged the brick house, unlike the baseline, and then gave a dismissive answer. It omitted the spruce bridge in its location reply and missed the oak detail in the tavern name, which the baseline used. This is mixed evidence for preserving the current message. Median completion was 8.20 seconds for the live pilot prompt and 9.92 seconds for the candidate. The service remained healthy and guest swap counters stayed flat. Keep the live pilot prompt. Store the captures and blind review privately. No production changes were made for this comparison.

### Regional-accent prompt screen (Cali Spanish)

On December 6, 2026, a 12-case synthetic screen (`build/oracle-cali-screen.tgz`, SHA-256 `21b60960109e40282ed2b179227282baa4f22a714e4ef7dac04b0098d708287f`) compared the live baseline (`oracle-persona-casual-mood-v1.txt`, 1,007 chars) against two longer Colombian/Cali Spanish prompt variants (`cali3`, 1,254 chars; `cali4`, 1,348 chars) on the existing 4B service under `--bridge-prompts` (`cache_prompt=False`). All 36 streams completed with zero token-cap hits; bridge acceptance was 12/12 for baseline (12.31 s median end-to-end), 10/12 for `cali3` (14.86 s), and 11/12 for `cali4` (15.70 s).

In the blind `baseline` vs `cali4` review (stored privately in `.private/cali-screen/`), the owner selected `baseline` on `CALI-04` and `neither` on the remaining reviewed pairs, stopping early because both arms—and especially the slang-prompted variant—felt unnatural. Inspection after unblinding showed that listing regional slang words in the 4B system prompt caused the model to spam expressions (`¡Qué chimba!`) out of context (including on lava deaths and insults) and corrupted a verified cobblestone count (7 instead of 8). Both Cali drafts were discarded and the live `oracle-persona-casual-mood-v1.txt` persona was kept unchanged. Regional-accent tuning via prompting is paused on 4B; authentic regional voice would require a larger model or a future LoRA fine-tune.

### Non-hostile uncertainty persona screen

On December 13, 2026, a 10-case synthetic screen (`build/oracle-nonhostile-screen.tgz`, SHA-256 `beb675b8f378745bfb023c7d066bf71bfd31531b2af22150914f19495c1b74c0`) compared `oracle-persona-casual-mood-v1.txt` (`baseline`, 1,007 chars) against [oracle-persona-casual-mood-v2.txt](../../configs/inference/oracle-persona-casual-mood-v2.txt) (`nonhostile`, 1,046 chars) on the active 4B service under `--bridge-prompts` (`cache_prompt=False`). The candidate removes `"sarcástico"` and the `"¿Pepito? Sí claro…"` snark template, explicitly directing any dry humor on unobservable questions toward the game or Oracle's chat-only blind spot rather than mocking the player. Cases covered five unobservable server/player prompts (`OB-UK-01`, `OB-UK-02`, `OB-UK-04`, `OB-UK-07`, `OB-UK-08`), two everyday-chat prompts (`OB-CA-05`, `OB-CA-14`), two requested-humor prompts (`OB-HU-02`, `OB-HU-09`), and one grounded mechanic prompt (`OB-MC-18`).

All 20 streams completed with zero errors and zero token-cap hits. Automated bridge acceptance was 9/10 for `baseline` (`OB-UK-08` withheld for missing an explicit uncertainty phrase) and 10/10 for `nonhostile`. Uncached median TTFT / completion was 9.23 s / 11.52 s for `baseline` and 9.58 s / 12.06 s for `nonhostile`. Guest `MemAvailable` stayed between 5,385,748 and 5,496,600 KiB across all checkpoints, swap counters stayed flat (`pswpin=59`, `pswpout=961`), and `oracle-inference.service` remained active with no configuration changes.

In the blind pairwise review (stored privately in `.private/nonhostile-screen/`), the owner preferred `oracle-persona-casual-mood-v2` (`nonhostile`) **6 to 2** over `baseline`, with 2 `neither` judgments (`OB-CA-14`, `OB-HU-02`):
- `v2` won `OB-MC-18` (grounded milk/poison), `OB-CA-05` (everyday fishing chat, where `v1` mocked the player), `OB-HU-09` (cow/zombie headline), and three of five unknown-state prompts (`OB-UK-01`, `OB-UK-04`, `OB-UK-08`).
- `v1` won `OB-UK-02` (sign on door) and `OB-UK-07` (pet status).
- **Factual caveats:** On `OB-UK-07`, both arms fabricated unverified pet status without stating uncertainty (`v1` asserted the pet died; `v2` asserted it was still on the server). On `OB-UK-01`, `v2` answered empathetically without explicitly stating it lacked the death count, whereas `v1` stated uncertainty. Promoting `v2` into the live bridge awaits explicit owner approval.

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
