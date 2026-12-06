# Phase 05 — Room context and server-log awareness

## Status

- **Initial install: done.** The room + logs bridge (`70e08ccd…`) was installed at 01:51 UTC on Dec 6. A preflight on Dec 6 confirmed the archive hash, the `.pre-room` backup, the drop-in, `NRestarts=0` and no `bridge_server_log_unavailable` events.
- **First live test (single player) found two bugs:**
  1. Spanish event questions matched only `hace poco`. `recién` fell through to the model, which produced an unhelpful, hostile reply.
  2. This server logs broadcast lines as `System chat: <player> joined the game`, so joins and leaves were never parsed. A typed spoof line (`<PlayerOne> PlayerOne joined the game`) was correctly ignored.
- **Fix: deployed and verified (Dec 6, 2026).** The owner installed `build/oracle-syschat.tgz` (`93959e98…`) and verified in-game that leaving, rejoining, and asking `Oracle, ¿quién entró recién?` returned the expected join reply.
- **Deaths:** confirmed `show_death_messages` (renamed from `showDeathMessages` in Java 1.21.11+) is `false` on the server, so death lines are not written to `latest.log`. Advancements under `System chat:` and live `latest.log` rotation remain untested.
- **Server version:** the owner confirmed staying on Minecraft `26.3` (with future plugins still undecided). The 35 fact cards remain frozen at Vanilla 1.21.2 until the final plugin set is chosen.

## Fix: `System chat:` prefix and `recién` wordings

Changes:

- `oracle_minecraft/server_log.py` strips one leading `System chat: ` and then applies the same exact-line patterns as before. The `<`, `[`, `*`, `/` and leading-space rejections still apply after the strip. Tests cover the captured spoof line and wrapped variants (`System chat: <Bob> …`, `Bob » …`, double prefix, extra space).
- `oracle_minecraft/player_events.py` accepts `hace poco`, `recién` and `recientemente` for join, leave and death questions.

## Artifacts (local, git-ignored)

| File | SHA-256 |
| --- | --- |
| `build/oracle-syschat.tgz` | `2c2d9c00959caa76617572bc6eb1a81fb5372171bcb360104201bc7e7c9c2737` |
| `oracle-minecraft-bridge-syschat.pyz` (inside) | `93959e98307c3b487116fb428ba03c2dfcb147383c58dd90041877498a9729de` |

Checked locally: installer `bash -n`, the packaged archive parses a `System chat:` join and routes `quien entro recien`.

## What the installer changes

1. It refuses to run unless the existing `server-log.conf` drop-in, the running archive, the log file and tunnel health are all present.
2. It saves the running archive as `/opt/oracle-bridge/oracle-minecraft-bridge.pyz.pre-syschat` (expected hash `70e08ccd…`) with a checksum file.
3. It swaps in the new archive atomically after verifying its checksum, runs `daemon-reload`, and restarts **only** `oracle-minecraft-bridge.service`.
4. It waits up to 60 s for a new invocation to log `bridge_listening`, then checks tunnel health.
5. On failure it restores the previous archive automatically. The drop-in and unit flags are not touched.

**Impact:** Oracle chat is unavailable for a few seconds, and per-player and room memory is cleared. Minecraft, AMP, the tunnel and the inference VM are not restarted.

## Install (Minecraft VM)

Transfer from the Mac over the existing SSH connection:

```bash
scp build/oracle-syschat.tgz <minecraft-vm>:~/
```

Then on the VM:

```bash
umask 077
syschat_dir=$(mktemp -d)
printf '%s  %s\n' 2c2d9c00959caa76617572bc6eb1a81fb5372171bcb360104201bc7e7c9c2737 \
    "$HOME/oracle-syschat.tgz" | sha256sum --check --status &&
    tar -xzf "$HOME/oracle-syschat.tgz" -C "$syschat_dir" &&
    sudo bash "$syschat_dir/oracle-syschat.sh" install
```

Expected output: `SYSCHAT_BRIDGE_READY (backup=70e08ccd…)`.

## Verification

```bash
sudo sha256sum /opt/oracle-bridge/oracle-minecraft-bridge.pyz   # expect 93959e98…
systemctl show oracle-minecraft-bridge.service -p ActiveState,NRestarts,ActiveEnterTimestamp
journalctl -u oracle-minecraft-bridge.service --since '-5 min' -o cat | grep -E 'bridge_listening|server_log|configuration_invalid'
```

In-game, alone:

1. Leave, rejoin, wait a few seconds, then ask `Oracle, ¿quién entró recién?`. Expected: `PlayerOne se conectó hace poco.`
2. Leave again, rejoin, then ask `Oracle, ¿quién salió recién?`. Expected: `PlayerOne se desconectó hace poco.` Oracle only answers the leave question after your own leave is recorded, which requires a second player or a quick rejoin.
3. Type `<PlayerOne> X joined the game` as plain chat and ask the join question again. Only real joins should be named.
4. Ask `Oracle, ¿qué le pasó a PlayerOne?` after dying. The result depends on the `showDeathMessages` finding.

Pass criteria: checks 1 and 3 behave as described, `NRestarts=0`, and no `bridge_server_log_unavailable`.

## Rollback

```bash
sudo bash "$syschat_dir/oracle-syschat.sh" rollback
```

This verifies the checksum of the `.pre-syschat` backup, restores it, restarts only the bridge and prints `SYSCHAT_ROLLBACK_READY`.

## Risks

- **Prefix trust:** the `System chat:` prefix is accepted for join, leave, death and advancement lines. A plugin that echoes player text unframed as `System chat: <text>` would let a player forge an exact event line. Observed player chat uses the `<Name>` frame, so this is not seen today. Revisit if the server's plugins change.
- **Unverified formats:** deaths and advancements under the new prefix have not been seen live.
- **Log rotation:** the tailer detects a replaced file by inode and size, and a unit test covers it, but it hasn't been observed live. Check the journal for `bridge_server_log_unavailable` after the next server restart.
