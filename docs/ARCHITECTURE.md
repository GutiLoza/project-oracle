# Project Oracle — Architecture & Operations Guide

Oracle is a self-hosted, Spanish-first bilingual AI companion for a private Minecraft Java Edition server (up to 14 players; currently running version 26.3, with fact cards written for Vanilla 1.21.2). It runs 100% locally on CPU-only hardware with zero paid APIs, zero client mods, and zero external Python dependencies.

## System Topology

```text
+-----------------------------------+        SSH local forward (MaxSessions 0,
|  Oracle Inference VM (Debian 13)  |        PermitOpen 127.0.0.1:8080, mode 0600)
|  4 vCPU / 8 GiB RAM (CPU-only)    | <--------------------------------------------+
|                                   |                                              |
|  llama-server (v1.1.0, --parallel |                                              |
|  1, --cache-ram 256, --offline)   |                                              |
|  127.0.0.1:8080 (loopback only)   |                                              |
|  Model: Qwen3.5-4B-Q4_K_M.gguf    |                                              |
+-----------------------------------+                                              |
                                                                                   |
+----------------------------------------------------------------------------------+----+
|  Minecraft VM (CubeCoders AMP + Java server 26.3)                                     |
|                                                                                       |
|  oracle-model-tunnel.service  ---> /run/oracle-model-tunnel/model.sock (0600)         |
|  oracle-minecraft-bridge.service (unprivileged oracle-bridge user)                    |
|    |-- Persistent HTTP keep-alive ---> AMP loopback Core API (GetUpdates/GetStatus/   |
|    |                                   SendConsoleMessage: literal JSON tellraw)      |
|    |-- Native async Unix socket   ---> llama-server SSE stream (/v1/chat/completions) |
|    +-- Read-only bind mount       ---> /run/oracle-mc-logs/latest.log (joins, leaves, |
|                                        deaths, advancements; ProtectHome=tmpfs)       |
+---------------------------------------------------------------------------------------+
```

## Key Design Decisions

### 1. Security & Blast-Radius Control
- **Loopback-only inference:** `llama-server` binds strictly to `127.0.0.1:8080` with `--offline --no-agent --no-webui --reasoning off` under an unprivileged `oracle-inference` systemd account (`ProtectSystem=strict`, `NoNewPrivileges=yes`).
- **Restricted SSH Unix-socket transport:** The Minecraft VM connects via a dedicated tunnel-only account (`oracle-model-forward`) restricted by `sshd_config` (`MaxSessions 0`, `PermitOpen 127.0.0.1:8080`, `PermitTTY no`) to a `0600` socket inside a `0700` runtime directory verified by [local_socket.py](../oracle_minecraft/local_socket.py).
- **Safe Minecraft output:** [chat.py](../oracle_minecraft/chat.py) validates Java usernames (`[a-zA-Z0-9_]{1,16}`) and emits only JSON-serialized `tellraw` commands. [routing.py](../oracle_minecraft/routing.py) rejects control characters, `§` formatting codes, leading `/`, and URLs before delivery.
- **Unspoofable server events:** [server_log.py](../oracle_minecraft/server_log.py) tails vanilla `logs/latest.log` read-only from EOF (skipping pre-start history), rejects all `<Player>` / `[Not Secure]` / `[Server]` chat prefixes, and strips anvil-renamed weapon brackets (`using [...]`) so custom item names cannot prompt-inject death context.
- **No chat transcripts on disk:** Per-player exchanges and the ambient room-chat buffer live strictly in RAM (10-minute TTL, cleared on reconnect or restart) and are never logged to journald.

### 2. Grounding, Context & Conversational Design
- **Mention-anywhere & ambient room awareness:** [routing.py](../oracle_minecraft/routing.py) detects both direct prompts (`Oracle, ...`) and natural/third-person mentions (`porque no me respondes oracle`, `Oracle es demasiado molesta no crees tomas`), with a 5-second cooldown on indirect mentions. [conversation.py](../oracle_minecraft/conversation.py) maintains a RAM-only 8-line room buffer (10-minute TTL) plus per-player exchange history so Oracle stays silent until mentioned and then jumps in with context.
- **Zero-dependency Vanilla 1.21.2 FTS5 grounding + optional server lore:** [knowledge.py](../oracle_minecraft/knowledge.py) indexes [minecraft-facts-1.21.json](../configs/inference/minecraft-facts-1.21.json) and an optional owner-maintained `--server-lore` JSON file (see [server-lore.example.json](../configs/inference/server-lore.example.json)) in-memory using Python stdlib `sqlite3` FTS5 (<1 ms lookup). Curated server lore takes priority over vanilla defaults while forged-log attestation checks remain enforced.
- **Read-only known-player roster:** [roster.py](../oracle_minecraft/roster.py) optionally loads Minecraft `whitelist.json` / `usercache.json` via `--roster-file` (`O_NOFOLLOW`, auto-reloaded on file change) so roster list queries answer deterministically and "do you know `<player>`?" questions are grounded against real server players.
- **Deterministic fast paths:** Reviewed static answers (`crafting`, `zombie`, `elytra`), on-demand AMP `GetStatus` online counts, and recent join/leave lookups bypass the LLM completely (<50 ms) without consuming the single inference slot.
- **Calibrated personality:** [oracle-persona-casual-mood-v1.txt](../configs/inference/oracle-persona-casual-mood-v1.txt) (`temperature: 0.6`) uses feminine Spanish self-reference, respects premises in the player's message, and admits uncertainty (or uses obvious dry sarcasm) instead of pretending to know unlisted players or server events.

### 3. Measured CPU Performance (`Qwen3.5-4B-Q4_K_M`, 4 vCPU Intel i7-8700)

Enabling bounded KV prompt-prefix caching (`--cache-ram 256` on `llama-server` + `"cache_prompt": true` in live bridge requests) cut median TTFT by **8.5×** and median end-to-end reply time by **3.3×** at a cost of ~66 MiB guest RAM:

| Case (synthetic Spanish, `max_tokens=48`) | Uncached TTFT | Cached TTFT | Uncached Total | Cached Total | Cached Tokens (`cache_n`) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single-turn chat 1 | 5.451 s | **0.742 s** | 7.220 s | **2.516 s** | 185 |
| Single-turn chat 2 | 5.158 s | **0.731 s** | 8.095 s | **3.657 s** | 185 |
| 1-turn conversation follow-up | 7.085 s | **0.665 s** | 9.088 s | **2.465 s** | 256 |
| 2-turn conversation follow-up | 8.013 s | **1.272 s** | 9.400 s | **2.658 s** | 274 |
| **Median** | **6.268 s** | **0.736 s** | **8.591 s** | **2.587 s** | — |

Reproduce anytime with [benchmark_prefix_cache.py](../benchmarks/scripts/benchmark_prefix_cache.py).

## Known Limits (Dec 2026)

- **Server version:** the live server runs Minecraft 26.3 with plugins still undecided. The 35 fact cards target Vanilla 1.21.2 Survival and are frozen until the version and plugin set are final. Recipes, mob behavior and gamerule names may differ.
- **Log format:** this server logs broadcasts as `System chat: <player> joined the game`. [server_log.py](../oracle_minecraft/server_log.py) strips that one prefix and still rejects `<Player>` chat. A version or plugin change can alter these formats without raising an error. Re-test joins after any server update.
- **Deaths:** with `show_death_messages` set to `false` (renamed from `showDeathMessages` in 1.21.11), vanilla writes no death lines, so Oracle cannot report deaths. Joins and leaves work. Advancement lines are untested on this version.
- **Tone:** the model sometimes turns dry sarcasm into hostility on questions it cannot answer. The persona is unchanged pending a benchmark.
- **Hardware:** the i5-12500 clone comparison with the prefix cache was not run. Oracle stays on its current host until a measured performance problem appears.

## Active Production Configs vs. Historical Benchmarks

- **Active production files:**
  - [models.json](../configs/inference/models.json) — pinned GGUF & `llama.cpp` revisions, SHA-256 digests, and licenses
  - [oracle-persona-casual-mood-v1.txt](../configs/inference/oracle-persona-casual-mood-v1.txt) — active persona prompt
  - [minecraft-facts-1.21.json](../configs/inference/minecraft-facts-1.21.json) — Vanilla 1.21.2 Survival fact catalog
  - [server-lore.example.json](../configs/inference/server-lore.example.json) — placeholder template for a private owner-maintained `--server-lore` file
  - [oracle-inference.service](../configs/systemd/oracle-inference.service), [oracle-model-tunnel.service](../configs/systemd/oracle-model-tunnel.service), [oracle-minecraft-bridge.service](../configs/systemd/oracle-minecraft-bridge.service) — systemd unit templates
- **Historical benchmark personas:** `oracle-persona-casual-v2/v3/v4`, `fact-first-v1`, `direct-v1`, `warm-v1`, `premise-v1`, and `oracle-minecraft-facts-v1.txt` remain in `configs/inference/` to preserve links from the Phase 02–04 benchmark reports.

## Building & Testing Locally

```bash
# Run the full regression suite (binds local loopback & /tmp Unix sockets)
python3 -B -m unittest discover -s tests -v

# Build and smoke-test a deterministic .pyz deployment archive
python3 -B scripts/build_bridge_pyz.py --output build/oracle-minecraft-bridge.pyz
```
