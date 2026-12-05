# Oracle loopback queue and cancellation checks

*December 2, 2026*

The existing Qwen3.5-4B service ran on its pinned native CPU-only llama.cpp build with one slot and one IPv4 loopback listener. The checks use synthetic prompts and at most two simultaneous loopback requests. The harness verifies the model, listener and health before the run and verifies health and the listener afterward. [Benchmark harness](../../benchmarks/scripts/loopback_reliability.py)

## Method

- Measure a standalone short probe.
- Begin a generation capped at 48 tokens. After its first streamed token, submit a short probe while the first stream is still open. Measure from both submissions on the same clock.
- Close a separate long stream as soon as the first token arrives. Immediately send a short follow-up probe.
- Give a separate long request a 0.5-second socket read timeout, close it on timeout, and immediately send another short probe.

Time before the queued probe's first token includes any time waiting for the sole slot and time to process its own prompt. The gap between the second submission and first stream completion estimates the time it spent waiting behind that stream. A responsive follow-up after a disconnect shows the slot became usable again. The harness observes client streams and does not measure the server's exact cancellation event. The read timeout is separate from the prototype's 17.5-second end-to-end deadline.

## Results

All three passes completed. In each overlap case, the second stream returned its first token after the first stream had finished. Every probe after an intentional disconnect or timeout completed. [Raw results](../../benchmarks/results/oracle-loopback-reliability-2026-12-02.jsonl)

| Check | Observed range |
| --- | ---: |
| Second request time behind the first stream | 5.89–6.09 s |
| Second request time to first token | 6.45–6.65 s |
| Second request time to stream completion | 6.83–7.03 s |
| Follow-up completion after closing a stream during generation | 1.08–1.19 s |
| Follow-up completion after a read timeout before the first token | 1.50–1.58 s |

The service stayed active on the same process with zero automatic restarts. Guest swap counters stayed at 57 pages in and 959 out. These are short two-client samples from the Oracle guest. They do not establish tail latency, behavior during process failure, or end-to-end chat delivery. The queue measurements reinforce counting queue time against any future chat deadline. Controlled process recovery and full human-reviewed quality evaluation remain open.
