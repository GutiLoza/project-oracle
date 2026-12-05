# Oracle language matching and uncertain replies

*December 2, 2026*

The owner asked for Oracle to generally use the player's language and have more than one way to say it does not know. The v3 prompt gives separate guidance for English, Spanish, and mixed messages, includes one English and one Spanish example, and gives the model room to make a short joke when it lacks a fact. The prompt keeps the 8–25-word default and asks the model to avoid inventing server facts or claiming actions it cannot take. [Baseline persona](../../configs/inference/oracle-persona-casual-v2.txt) · [Candidate persona](../../configs/inference/oracle-persona-casual-v3.txt)

The comparison uses the same pinned Qwen3.5-4B, native non-thinking template, temperature 0.7, seed 73, 128-token cap, and disabled prompt reuse. Each prompt starts a fresh conversation. Five owner-provided questions were replayed with v3 and v4 and compared with their earlier v2 replies. Three new synthetic questions were sent to all three prompts. Only the synthetic text is included in the benchmark output. V4 emphasized the limits on server access, a short answer, and a joke tied to the question. Humor and naturalness remain human judgments. [Second candidate](../../configs/inference/oracle-persona-casual-v4.txt)

| Measure | v2 baseline | v3 | v4 |
| --- | ---: | ---: | ---: |
| English questions answered in English | 0/4 | 3/4 | 1/4 |
| Spanish or mixed questions answered in Spanish or mixed register | 4/4 | 4/4 | 4/4 |
| Median total time on the five owner questions | 5.42 s | 8.07 s | 9.71 s |

V3 matched all three English owner questions but answered the new English item in Spanish. It used several ways to express uncertainty, and also invented a server-log check on one item and guessed at the cause of a server event on another. V4 matched one of the three English owner questions and answered the new English item in Spanish. Its uncertainties tended to sound formal or repeat claims about unavailable records. The Spanish or mixed tally treats either Spanish or Spanglish as a fit for a mixed question. One v3 mixed reply also slipped into Portuguese. Neither candidate fixed the wither-skeleton factual error. [Synthetic replies and latency](../../benchmarks/results/oracle-persona-language-2026-12-02.jsonl)

Keep v2 as the reference persona. V3 is the better candidate of the two for language matching in this sample. Its gains came with longer replies and worse guesses on some unknown server-state questions.

The timed offline prototype now takes the reply language from the caller. An explicit English selection gets English; Spanish, mixed, and unset selections get Spanish. A known lookup miss uses a randomly selected line from a reviewed pool of three in that language. Each line acknowledges uncertainty and adds a short joke without asserting server state. Timeouts have their own wording, and neither type of fallback invokes the model. This tests fallback delivery after language selection. It does not measure automatic language recognition or ordinary model replies. [Offline fallback benchmark](oracle-timed-minecraft-replies.md#bilingual-fallback-check)
