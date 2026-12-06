# Phase 05 — Known-player roster and server-lore install proposal

Status: **deployed and verified live (Dec 6, 2026).** The owner installed `build/oracle-roster-lore.tgz` (`9fc5c302…`) on the Minecraft VM and confirmed it is working in-game.

## Purpose

Deploy the bridge built from `f07ed45` (`oracle-minecraft-bridge-roster-lore.pyz`) to the Minecraft VM. It adds:

- Read-only known-player roster grounding from `whitelist.json` and `usercache.json` (`--roster-file`), giving deterministic roster lists (`<1 ms`) and verified yes/no player checks so Oracle never pretends to know nonexistent players.
- Optional curated `--server-lore` FTS5 grounding (activated automatically if `/etc/oracle-bridge/server-lore.json` exists; skipped otherwise so you can add lore whenever your rules/plugins are final).

## Preflight already confirmed

On December 6, 2026, the owner confirmed both `<AMP_INSTANCE>/Minecraft/whitelist.json` and `usercache.json` exist with mode `-rw-rw-r--` (`amp:amp`), so `oracle-bridge` can read them via read-only systemd bind mounts under `ProtectHome=tmpfs` without changing any AMP file permissions or groups.

## Artifacts (local, git-ignored)

| File | SHA-256 |
| --- | --- |
| `build/oracle-roster-lore.tgz` | `b4d464750e9252d244b577b028e274c7603f8efa8826a9630986c28da0a09361` |
| `oracle-minecraft-bridge-roster-lore.pyz` (inside) | `9fc5c3027e07ed07f27842c01c0bfba674db5ae0d387bfbfedf3f1dcaff7ad19` |

Checked locally: full unit test suite (74/74 OK), deterministic `.pyz` build, installer `bash -n`, and packaged module imports.

## What the installer changes

1. Verifies the candidate archive checksum, existing `server-log.conf` drop-in, `latest.log`, `whitelist.json`, `usercache.json`, active bridge, and tunnel health.
2. Backs up the running archive (`93959e98…`) as `/opt/oracle-bridge/oracle-minecraft-bridge.pyz.pre-roster-lore` (with `.sha256`) and backs up `server-log.conf` as `server-log.conf.pre-roster-lore`.
3. Updates `/etc/systemd/system/oracle-minecraft-bridge.service.d/server-log.conf` to add read-only bind mounts for **only** `whitelist.json` and `usercache.json` (leaving `server.properties` and the rest of the Minecraft directory inaccessible):
   - `BindReadOnlyPaths=<AMP_INSTANCE>/Minecraft/whitelist.json:/run/oracle-mc-roster/whitelist.json`
   - `BindReadOnlyPaths=<AMP_INSTANCE>/Minecraft/usercache.json:/run/oracle-mc-roster/usercache.json`
   - Appends `--roster-file /run/oracle-mc-roster/whitelist.json --roster-file /run/oracle-mc-roster/usercache.json` to `ExecStart` (plus `--server-lore /etc/oracle-bridge/server-lore.json` if that file exists).
4. Swaps in the new archive atomically, runs `daemon-reload`, restarts **only** `oracle-minecraft-bridge.service`, waits up to 60 s for `bridge_listening`, and verifies tunnel health.
5. Automatically restores both the previous archive and previous drop-in if startup fails.

**Impact:** Oracle chat is unavailable for a few seconds and RAM-only conversation/room buffers clear. Minecraft, AMP, the tunnel, and the inference VM are not restarted.

## Install (for owner approval)

1. **Transfer from Mac to Minecraft VM:**
```bash
scp build/oracle-roster-lore.tgz <minecraft-vm>:~/
```

2. **Verify and install on `<minecraft-vm>` (interactive sudo):**
```bash
umask 077
rl_dir=$(mktemp -d)
printf '%s  %s\n' b4d464750e9252d244b577b028e274c7603f8efa8826a9630986c28da0a09361 \
    "$HOME/oracle-roster-lore.tgz" | sha256sum --check --status &&
    tar -xzf "$HOME/oracle-roster-lore.tgz" -C "$rl_dir" &&
    sudo bash "$rl_dir/oracle-roster-lore.sh" install
```

Expected output: `ROSTER_LORE_BRIDGE_READY (backup=93959e98…)`.

## Verification

```bash
sudo sha256sum /opt/oracle-bridge/oracle-minecraft-bridge.pyz   # expect 9fc5c302…
systemctl show oracle-minecraft-bridge.service -p ActiveState,NRestarts,ActiveEnterTimestamp
sudo cat /etc/systemd/system/oracle-minecraft-bridge.service.d/server-log.conf
journalctl -u oracle-minecraft-bridge.service --since '-5 min' -o cat \
  | grep -E 'bridge_listening|configuration_invalid|roster_list'
```

In-game checks:
1. Ask `Oracle, ¿quiénes juegan en este servidor?` — expected instant deterministic reply listing known players from `whitelist.json`/`usercache.json` (and `roster_list` in journald).
2. Ask `Oracle, ¿conocés a Pepito?` — expected reply making clear Pepito is not on the server (no fabrication).
3. Ask `Oracle, ¿conocés a <real-player-name>?` — expected reply recognizing them as a player on the server.

## Rollback

```bash
sudo bash "$rl_dir/oracle-roster-lore.sh" rollback
```

Verifies the `.pre-roster-lore` archive checksum, restores both the previous archive and `server-log.conf`, restarts only the bridge, and prints `ROSTER_LORE_ROLLBACK_READY`.

## Risks

- **Single-file bind mount & atomic rewrites:** Vanilla Java updates `whitelist.json` and `usercache.json` in place (same inode), so auto-reload works without restarts. If a future plugin or server version replaces either file via temp-file rename, a bridge restart refreshes the bind mount.
- **Permission or JSON errors:** Any unreadable or malformed roster/lore file triggers exit code `78` (`RestartPreventExitStatus=78`) and automatic rollback by the installer.
