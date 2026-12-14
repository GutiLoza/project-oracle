# Phase 06 (Stage 2) — OracleCompanion Paper 26.3 plugin install proposal

**Stage 2 is deployed and verified live (Dec 13, 2026).** `OracleCompanion-0.1.0.jar` (`755fdc81…`) is installed on Paper 26.3, generated `plugins/OracleCompanion/config.yml` (`1128` bytes), and enabled cleanly (`OracleCompanion enabled for Citizens NPC ID 0.`, zero errors). The owner verified all live in-game checks: Oracle pauses and faces the player while `Misiones` is open via her click, resumes on close, ignores `/misiones` opened elsewhere, keeps browsing silent, and sends private `[Oracle]` accept and completion lines without firing on abandon.

## Purpose

Add a small, zero-dependency Paper 26.3 companion plugin (`OracleCompanion 0.1.0`, depending on `Citizens` and `Misiones`) that:

1. **Pauses Oracle while players view her mission menu (`OraclePauseController`):**
   - Tracks players who right-click Citizens NPC ID `0` (`Oracle`) and open `com.misiones.QuestMenu` within `1500 ms`.
   - Calls `npc.getNavigator().setPaused(true)` while one or more Oracle-initiated viewers have `QuestMenu` open, and faces the clicking player (`face-viewer-on-open: true`).
   - Ignores `/misiones` opened from elsewhere without clicking Oracle, and ignores other inventories (chests, crafting tables, etc.).
   - Resumes navigation (`setPaused(false)`) when the last viewer closes `QuestMenu`, disconnects, is kicked, Oracle despawns, or the plugin disables — backed by a 5-second safety sweep so Oracle can never remain stuck paused.
2. **Sends private Oracle dialogue on confirmed mission accept and completion (`OracleMissionDialogueListener`):**
   - Keeps menu open/browse/close silent.
   - Watches `MisionesPlugin.data().get(uuid)` (`PlayerData.active` and `PlayerData.completed`) for online players and sends a private `[Oracle]` line only when a quest transitions into `active` (accepted) or `completed` (finished & paid out).
   - Configured per-quest in `plugins/OracleCompanion/config.yml` (with `guardia_del_castillo` lines pre-populated and a `{quest}` fallback template for other quests), reloadable live via `/oraclecompanion reload`.

## Source Files

- [plugin.yml](../../oracle_companion/src/main/resources/plugin.yml)
- [config.yml](../../oracle_companion/src/main/resources/config.yml)
- [OracleCompanionPlugin.java](../../oracle_companion/src/main/java/dev/oracle/companion/OracleCompanionPlugin.java)
- [OraclePauseController.java](../../oracle_companion/src/main/java/dev/oracle/companion/OraclePauseController.java)
- [OracleMissionDialogueListener.java](../../oracle_companion/src/main/java/dev/oracle/companion/OracleMissionDialogueListener.java)
- [build_oracle_companion.sh](../../scripts/build_oracle_companion.sh)

## Pre-change Checklist (requires owner confirmation)

1. Confirm a clean VM snapshot or AMP backup of `<minecraft-vm>` exists before adding `OracleCompanion-0.1.0.jar` and restarting Paper 26.3.
2. Confirm host available memory remains `>= 4 GiB` with no sustained new swap activity.

## Build & Install Steps (for owner approval)

`mc-vm` already has Temurin OpenJDK `25.0.5.1` (`javac`), `paper-api-26.3.build.276-stable.jar`, `Citizens.jar`, and `Misiones-1.0.5.jar`, so no packages need to be installed.

**Built & verified artifact (zero warnings/errors with `javac --release 21 -Xlint:all,-classfile`):**
- `OracleCompanion-0.1.0.jar` — SHA-256 `755fdc8182b272a72e96b00055cfc61e6a8836548750e103b7b100c443be669f` (staged at `~/OracleCompanion-0.1.0.jar` on `<minecraft-vm>` and `build/OracleCompanion-0.1.0.jar` locally).

1. **Stage source and build script from Mac to a temp directory on `<minecraft-vm>` and compile:**
   ```bash
   # On Mac:
   tar -czf build/oracle-companion-src.tgz oracle_companion scripts/build_oracle_companion.sh
   scp build/oracle-companion-src.tgz <minecraft-vm>:~/

   # On <minecraft-vm> (unprivileged build in temp dir):
   umask 077
   oc_dir=$(mktemp -d)
   tar -xzf "$HOME/oracle-companion-src.tgz" -C "$oc_dir"
   bash "$oc_dir/scripts/build_oracle_companion.sh" \
       <AMP_INSTANCE>/Minecraft \
       "$oc_dir/OracleCompanion-0.1.0.jar"
   ```
   Record the resulting `OracleCompanion-0.1.0.jar` SHA-256 checksum.

2. **Install into AMP's plugins folder (`amp:amp`, `0644`) with interactive `sudo`:**
   ```bash
   sudo install -o amp -g amp -m 0644 \
       "$oc_dir/OracleCompanion-0.1.0.jar" \
       <AMP_INSTANCE>/Minecraft/plugins/OracleCompanion-0.1.0.jar
   ```

3. **Restart Paper 26.3 cleanly through the AMP UI** during a quiet window (~15–30 s disconnect for online players).

## Impact & Risks

- **Impact:** Requires **one Paper 26.3 restart** in AMP to load `OracleCompanion-0.1.0.jar`. Leaves the inference VM, SSH tunnel, and `oracle-minecraft-bridge.service` untouched.
- **Risks & Mitigations:**
  - *Oracle stuck paused if a viewer crashes or a menu event is missed:* Mitigated by `PlayerQuitEvent`, `PlayerKickEvent`, `NPCDespawnEvent`, `onDisable()` cleanup, and a 100-tick safety sweep that verifies every tracked viewer is still online with `QuestMenu` open.
  - *Conflict with Citizens `pausepathfinding` trait:* Verified `saves.yml` currently has `pauseticks: 0`; `OraclePauseController` tracks `pausedByUs` so it only unpauses navigators it paused.
  - *Compile or API mismatch:* Mitigated by compiling directly against the live `paper-api-26.3.build.276-stable.jar`, `Citizens.jar`, and `Misiones-1.0.5.jar` with `-Xlint:all`.

## Verification

1. **Startup log check:** Confirm `latest.log` shows `OracleCompanion enabled for Citizens NPC ID 0.` with zero `ERROR` or `ClassNotFoundException` traces, and `plugins` lists `OracleCompanion` in green.
2. **Pause behavior (in-game):**
   - Right-click Oracle while she is walking: confirm she stops walking and faces you while `Misiones` is open.
   - Close the `Misiones` menu: confirm she resumes walking.
   - Walk away and run `/misiones` directly (or open a chest): confirm Oracle does **not** pause.
   - Optional 2-player check: have two players open Oracle's menu; confirm she stays paused when the first closes it and resumes when the second closes it.
3. **Private Oracle mission lines:**
   - Opening, browsing, and closing `Misiones` produces **no** Oracle chat line.
   - Accepting a mission (e.g., `guardia_del_castillo` after `/misionadmin reset <player>`) sends `[Oracle] Derrotá a cinco zombis para completar la misión.` privately to that player only.
   - Completing the 5th kill sends `[Oracle] Bien hecho. Ahí van tus dos lingotes de hierro y cinco de carbón.` privately to that player only.
   - Abandoning a mission sends **no** completion line.

## Rollback

Remove the JAR and restart Paper 26.3 in AMP:

```bash
sudo rm -f <AMP_INSTANCE>/Minecraft/plugins/OracleCompanion-0.1.0.jar
```

Optionally remove `<AMP_INSTANCE>/Minecraft/plugins/OracleCompanion/` if discarding the generated `config.yml`.
