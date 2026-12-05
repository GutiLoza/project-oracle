# Minecraft paraphrase benchmark

*December 2, 2026*

The timed reply pilot already had a reviewed answer for regular zombie drops, but missed a player asking whether zombies drop anything besides rotten flesh. This follow-up compares its exact question patterns with broader whole-question patterns for regular zombie drops and crafting a crafting table. The replies themselves are the same. It runs locally without a model request. [Timed reply pilot](oracle-timed-minecraft-replies.md) · [Matcher and runner](../../benchmarks/scripts/minecraft_matching_benchmark.py)

## Method

The broader matcher accepts more English, Spanish and Spanglish phrasings. It requires the whole normalized question to match one topic. Extra details that could change the answer, such as a mob variant, a server modification, or a second question, can cause it to abstain. The comparison uses manually assigned topic and language labels. Language detection and the quality of the resulting chat message are outside this test.

The pattern-design set contains 36 questions available during implementation. The fresh challenge contains 18 additional questions written after the matcher was fixed, with no rule changes based on the challenge results. Both sets were authored for the benchmark. The strict matcher is the existing timing pilot baseline. That baseline recognizes its original fixtures. These suites deliberately exercise different wording. [Pattern-design questions](../../benchmarks/datasets/oracle-minecraft-matching-v1.json) · [Fresh challenge questions](../../benchmarks/datasets/oracle-minecraft-matching-challenge-v1.json)

## Results

| Set | Matcher | Correct matches | Missed matches | Correct abstentions | Wrong matches |
| --- | --- | ---: | ---: | ---: | ---: |
| Pattern design | Strict | 0/18 | 18 | 18/18 | 0 |
| Pattern design | Broader | 18/18 | 0 | 18/18 | 0 |
| Fresh challenge | Strict | 0/9 | 9 | 9/9 | 0 |
| Fresh challenge | Broader | 3/9 | 6 | 9/9 | 0 |

The broader matcher now recognizes “Do zombies drop anything besides rotten flesh?” It still misses natural wording such as “What ingredients do I need for a crafting table?” and “¿Qué me cae al matar a un zombi común?” The fresh challenge produced one correct match in each language group. Both matchers abstained on every unsupported case in these samples. These synthetic samples give no estimate of how often a wrong match would happen in real chat. [Per-question outputs](../../benchmarks/results/oracle-minecraft-matching-2026-12-02.jsonl)

## Intent-matching follow-up

The whole-question matcher abstains immediately when it cannot match all of the wording to a known pattern. It can have the right reviewed answer available and still miss the question. The fallback is a lookup decision, so waiting longer cannot change it.

The follow-up tests two alternatives. One recognizes the subject and request separately. The other adds checks for the table being used to make a different object, unsupported materials, specific drop items, and situations that change the loot question. Neither issues a model request or searches the web. The 24-question intent challenge was written after the first matcher was fixed. The checks in the second variant were informed by that run. The 18-question scoped challenge was written after those checks were fixed. Both are manually authored English, Spanish, and Spanglish cases. [Intent challenge](../../benchmarks/datasets/oracle-minecraft-intent-challenge-v1.json) · [Scoped challenge](../../benchmarks/datasets/oracle-minecraft-scoped-challenge-v1.json) · [Reproducible case outputs](../../benchmarks/results/oracle-minecraft-intent-2026-12-02.jsonl)

| Set | Matcher | Correct matches | Correct abstentions | Wrong matches |
| --- | --- | ---: | ---: | ---: |
| Prior fresh challenge | Whole-question patterns | 3/9 | 9/9 | 0 |
| Prior fresh challenge | Subject and request with checks | 8/9 | 9/9 | 0 |
| Intent challenge | Subject and request | 12/12 | 4/12 | 8 |
| Intent challenge | Subject and request with checks | 12/12 | 11/12 | 1 |
| Scoped challenge | Whole-question patterns | 0/9 | 9/9 | 0 |
| Scoped challenge | Subject and request with checks | 9/9 | 3/9 | 6 |

The subject-and-request method picked up “What ingredients do I need for a crafting table?” It also treated “Can I use a crafting table to make a shield?” as a request for the table recipe. The added checks caught that example, but the new challenge still produced wrong matches for non-wood materials, a second recipe in the same question, and loot conditions such as a zombie dying in a campfire.

## Decision

Keep using the conservative whole-question approach as the benchmark baseline. The more permissive variants remain offline. Their fresh challenge results leave too many confidently wrong replies for a casual chat feature. The next useful improvement is to add narrowly scoped paraphrases for common requests and test them alongside lookalikes on a fresh set. Search is a separate experiment for questions where the reference genuinely lacks the answer.
