# Project Oracle

Oracle is a self-hosted, Spanish-first bilingual AI companion for a private Minecraft Java Edition server (up to 14 players; targeting Paper 26.3, with Survival fact cards audited for 26.3 and staged plugin lore). It runs locally on CPU-only hardware (`llama.cpp` + `Qwen3.5-4B-Q4_K_M`) with zero paid APIs, zero client mods, and zero third-party Python dependencies.

- **[Architecture & Operations Guide](docs/ARCHITECTURE.md)** — system topology, security boundaries, KV prefix-cache benchmarks, active configs, and build/test commands.

## Highlights

- **Fast CPU-only local inference:** `Qwen3.5-4B-Q4_K_M` on 4 vCPUs (Intel i7-8700) with bounded KV prefix caching (`--cache-ram 256`) achieves **0.736 s median TTFT** and **2.587 s median end-to-end reply time** (down from 6.268 s / 8.591 s uncached), even with 2-turn conversation memory.
- **Natural server interaction:** Responds when addressed directly (`Oracle, ...`) or mentioned naturally/in third person (`porque no me respondes oracle`, `Oracle es demasiado molesta...`), backed by a RAM-only 10-minute ambient chat window and per-player memory.
- **Grounded Java 26.3 & plugin knowledge:** Uses an in-memory Python stdlib `sqlite3` FTS5 index over [35 curated Survival fact cards](configs/inference/minecraft-facts-1.21.json) and staged [Paper 26.3 plugin lore](configs/inference/server-lore-paper-26.3.json) (<1 ms lookup), plus instant deterministic paths for reviewed replies and on-demand AMP online player counts.
- **Unspoofable game-event awareness:** Tails vanilla `logs/latest.log` read-only via a systemd bind mount (`ProtectHome=tmpfs`) to track recent joins, leaves, deaths, and advancements while rejecting `<Player>` chat spoofing and anvil-renamed weapon injections.
- **Hardened homelab transport:** `llama-server` listens exclusively on `127.0.0.1:8080` (`--offline --no-agent --no-webui`), forwarded via a restricted `MaxSessions 0` SSH Unix socket (`0600`) to a persistent HTTP keep-alive bridge (`oracle_minecraft`).

## Quick Local Verification

```bash
# Run the full unit & integration test suite
python3 -B -m unittest discover -s tests -v

# Build a deterministic, smoke-tested bridge archive
python3 -B scripts/build_bridge_pyz.py --output build/oracle-minecraft-bridge.pyz
```

## Project Documentation & Benchmark History

### Architecture & Deployment
- [Architecture & Operations Guide](docs/ARCHITECTURE.md)
- [Phase 02 guest discovery & Batch 1 build](docs/phase-02-discovery.md)
- [Phase 02 build commands & deployment plan](docs/architecture/phase-02-deployment.md)
- [Phase 02 systemd activation & rollback](docs/architecture/phase-02-systemd-approval.md)
- [Phase 03 Minecraft integration prototype](docs/architecture/phase-03-minecraft-prototype.md)
- [Always-on Minecraft bridge deployment](docs/architecture/minecraft-bridge-deployment.md)
- [Phase 04 Minecraft context, grounding & live pilots](docs/architecture/phase-04-minecraft-context.md)
- [Pinned model artifacts & checksums](configs/inference/models.json) · [License register](licenses/README.md)

### Benchmarks & Quality Reviews
- [Primary model smoke-test](docs/benchmarks/qwen35-4b-loopback-smoke.md) · [Warm HTTP](docs/benchmarks/qwen35-4b-deployed-http.md) · [Standalone `llama-bench`](docs/benchmarks/qwen35-4b-llama-bench.md) · [Thread sweep](docs/benchmarks/qwen35-4b-thread-sweep.md)
- [Qwen3.5-2B vs 4B comparison](docs/benchmarks/qwen35-2b-comparison.md) · [Blinded Spanish pilot](docs/benchmarks/oracle-spanish-pilot-blind-review.md)
- [SmolLM3-3B screening](docs/benchmarks/smollm3-screening.md) · [SmolLM3 blind chat review](docs/benchmarks/oracle-bench-v1-smollm3-blind-review.md)
- [Oracle-Bench v1 corpus & persona screens](docs/benchmarks/oracle-bench-v1.md) · [Casual persona](docs/benchmarks/oracle-casual-persona.md) · [Language & uncertainty](docs/benchmarks/oracle-persona-language.md)
- [Minecraft grounding pilot](docs/benchmarks/oracle-minecraft-grounding.md) · [Fact-first follow-up](docs/benchmarks/oracle-minecraft-fact-first.md) · [Paraphrase matching](docs/benchmarks/oracle-minecraft-matching.md) · [Timed replies](docs/benchmarks/oracle-timed-minecraft-replies.md)
- [Loopback queue & cancellation](docs/benchmarks/oracle-loopback-reliability.md) · [Automatic restart recovery](docs/benchmarks/oracle-restart-recovery.md)

## License

Project code is released under the [MIT License](LICENSE). Model weights and `llama.cpp` carry their own licenses; see the [license register](licenses/README.md).
