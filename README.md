# Project Oracle

Oracle is a Spanish-first bilingual character for a private Minecraft server. Phase 02 establishes CPU-only inference and measures performance, quality, and reliability on a dedicated Debian VM. Phase 03 starts with an offline-tested adapter for direct chat from vanilla Java clients.

| Phase 02 work | Status |
| --- | --- |
| Guest discovery and fresh key-based SSH | Verified |
| Clean pre-inference snapshot | Owner verified on December 2, 2026 |
| Pinned llama.cpp build | Batch 1 complete and binaries verified |
| Primary model download and temporary loopback smoke | Passed |
| Persistent inference service | Active, enabled at boot, and verified |
| Primary model warm HTTP output-cap benchmark | 15 sequential requests complete |
| Primary model standalone throughput baseline | Six workloads and 30 samples complete |
| Primary model thread-count sweep | Eight workloads and 40 samples complete |
| Qwen3.5-2B candidate comparison | Throughput and HTTP complete, Spanish pilot ready for review |
| SmolLM3-3B candidate screening | Throughput and HTTP complete, ten matched replies ready for blind review |
| Oracle-Bench v1 corpus | 100 synthetic prompts and human scoring protocol ready |
| Minecraft fact-sheet pilot | 24 matched requests complete, factual gains limited |
| Minecraft fact-first follow-up | 22 matched requests complete, covered facts improved |
| Timed Minecraft reply pilot | Local deadline and fallback verified, six live baseline streams |
| Elytra spelling check | Five offline matches and five correct fallback cases |
| Minecraft paraphrase benchmark | 54 offline cases, broader matching improved coverage |
| Minecraft intent follow-up | 96 offline cases across four sets, flexible matching still misroutes lookalikes |
| Qwen3.5-0.8B and formal quality runs | Pending |
| Single-slot queue, client timeout and disconnect checks | Three live loopback passes complete |
| Controlled process recovery | Automatic restart and streamed response verified |
| Final reliability validation | Pending |

- [Read-only discovery and Batch 1 build results](docs/phase-02-discovery.md)
- [Primary model smoke-test report](docs/benchmarks/qwen35-4b-loopback-smoke.md)
- [Primary model warm HTTP benchmark](docs/benchmarks/qwen35-4b-deployed-http.md)
- [Primary model standalone throughput benchmark](docs/benchmarks/qwen35-4b-llama-bench.md)
- [Primary model thread-sweep report](docs/benchmarks/qwen35-4b-thread-sweep.md)
- [Qwen3.5-2B and 4B comparison](docs/benchmarks/qwen35-2b-comparison.md)
- [Blinded Spanish pilot](docs/benchmarks/oracle-spanish-pilot-blind-review.md)
- [Casual persona pilot](docs/benchmarks/oracle-casual-persona.md)
- [Persona language and uncertainty comparison](docs/benchmarks/oracle-persona-language.md)
- [Oracle-Bench v1 corpus and scoring](docs/benchmarks/oracle-bench-v1.md)
- [Minecraft factual accuracy and latency pilot](docs/benchmarks/oracle-minecraft-grounding.md)
- [Minecraft fact-first follow-up](docs/benchmarks/oracle-minecraft-fact-first.md)
- [Timed Minecraft reply pilot](docs/benchmarks/oracle-timed-minecraft-replies.md)
- [Minecraft paraphrase benchmark](docs/benchmarks/oracle-minecraft-matching.md)
- [Loopback queue and cancellation checks](docs/benchmarks/oracle-loopback-reliability.md)
- [Automatic restart recovery](docs/benchmarks/oracle-restart-recovery.md)
- [SmolLM3-3B screening report](docs/benchmarks/smollm3-screening.md)
- [SmolLM3-3B blind chat review](docs/benchmarks/oracle-bench-v1-smollm3-blind-review.md)
- [Build commands and deployment plan](docs/architecture/phase-02-deployment.md)
- [Batch 3 service activation, verification, and rollback](docs/architecture/phase-02-systemd-approval.md)
- [Pinned model artifacts and checksums](configs/inference/models.json)
- [License register](licenses/README.md)

## Phase 03 Minecraft integration

- [Local prototype, validation, and approval scope](docs/architecture/phase-03-minecraft-prototype.md)

## Phase 04 Minecraft context

- [Local follow-ups, online count prototype, and live validation plan](docs/architecture/phase-04-minecraft-context.md)
