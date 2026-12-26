# Phase 07 — 20-Mission Post-Nether Pool & Oracle Event Reactions (Install Proposal)

**Status:** Ready for owner review and deployment from your Mac to `<minecraft-vm>` (no Paper restart and no systemd unit edits required).

## Purpose

1. **Larger, endgame-tier mission pool (`v3`, 20 missions / 10-day cycle):**
   - Replaces the 10-mission Nether-prep ramp in [mission-pool.json](../../configs/missions/mission-pool.json) with 20 endgame challenges (`2/day`, `epoch_date: 2026-12-26`, `America/New_York`) tailored for Netherite-geared players: Bastions (`piglin_brute`), 12–16 Ancient Debris runs, Trial Chambers (`breeze`), Ocean Monuments (`elder_guardian`), Ominous Raids (`evoker`/`ravager`), Deep Dark (`warden`), Wither Boss (`wither`), Netherite template smithing, and multi-mob Nether gauntlets.
   - Adds `retired_quest_ids` support in [rotate_missions.py](../../scripts/rotate_missions.py) so upgrading from the v2 pool automatically removes any lingering v2 `*_YYYYMMDD` entries from `plugins/Misiones/quests.yml` while preserving permanent quests (`misiondia1`, `escudo`) untouched.
2. **Oracle reactions to player deaths and tough advancements (`challenge` + `goal`):**
   - Tags advancement log lines in [server_log.py](../../oracle_minecraft/server_log.py) with their vanilla tier (`task`, `goal`, `challenge`).
   - Reacts in character via `llama-server` in [amp_bridge.py](../../oracle_minecraft/amp_bridge.py) when a player dies or earns a `challenge` (`completed the challenge`) or `goal` (`reached the goal`) advancement—ignoring routine `task` advancements (`made the advancement`).
   - Enforces a **60 s per-player cooldown** and **20 s global cooldown**, yields immediately if Oracle's single inference slot is busy with player chat, matches the player's recent chat language (Spanish default), and silently drops timed-out/failed reactions without emitting unsolicited fallback text.
   - Enabled by default via `--event-reactions` (disable anytime with `--no-event-reactions`).

## Local Verification

- `python3 -B -m unittest discover -s tests` (includes updated `tests/test_mission_rotation.py` and new `tests/test_player_events.py` tests for advancement tier parsing, cooldowns, language matching, busy yielding, and silent error drops).
- `python3 -B scripts/build_bridge_pyz.py --output build/oracle-minecraft-bridge.pyz` (deterministic archive + self-test).

## Deployment Steps (for owner approval on Mac / `<minecraft-vm>`)

1. **Pull this branch on your Mac and build the bridge archive:**
   ```bash
   git pull
   python3 -B scripts/build_bridge_pyz.py --output build/oracle-minecraft-bridge.pyz
   sha256sum build/oracle-minecraft-bridge.pyz scripts/rotate_missions.py configs/missions/mission-pool.json
   ```
2. **Stage the updated files to `<minecraft-vm>`:**
   ```bash
   scp build/oracle-minecraft-bridge.pyz scripts/rotate_missions.py configs/missions/mission-pool.json <minecraft-vm>:~/
   ```
3. **Back up live files and install on `<minecraft-vm>` (interactive `sudo`):**
   ```bash
   # Back up existing live copies
   sudo cp /opt/oracle-missions/rotate_missions.py /opt/oracle-missions/rotate_missions.py.v2.bak
   sudo cp /etc/oracle-missions/mission-pool.json /etc/oracle-missions/mission-pool.json.v2.bak
   sudo cp /opt/oracle-bridge/oracle-minecraft-bridge.pyz \
     /opt/oracle-bridge/oracle-minecraft-bridge.pyz.prev.bak

   # Install mission rotator + v3 pool
   sudo install -m 0755 -o root -g root ~/rotate_missions.py /opt/oracle-missions/rotate_missions.py
   sudo install -m 0644 -o root -g root ~/mission-pool.json /etc/oracle-missions/mission-pool.json

   # Install updated bridge archive and restart bridge (zero Paper restart)
   sudo install -m 0644 -o root -g root ~/oracle-minecraft-bridge.pyz \
     /opt/oracle-bridge/oracle-minecraft-bridge.pyz
   sudo systemctl restart oracle-minecraft-bridge.service

   # Trigger immediate rotation + live Misiones/OracleCompanion reload
   sudo systemctl start oracle-mission-rotate.service
   ```

## Verification

```bash
# Confirm v3 rotation & live plugin reload
journalctl -u oracle-mission-rotate.service -n 20 -o cat
# Expect: ROTATED date=YYYY-MM-DD active=asalto_al_bastion_...,fiebre_de_netherita_... reloaded=true

# Confirm bridge is healthy and listening
systemctl status oracle-minecraft-bridge.service --no-pager
journalctl -u oracle-minecraft-bridge.service -n 20 -o cat
```

In-game:
- Right-click Oracle to confirm `misiondia1`, `escudo`, and today's 2 v3 missions appear with Spanish accept/complete lines.
- Trigger a test death (or `/advancement grant <player> only minecraft:nether/return_to_sender`) and confirm Oracle posts a single in-character reaction and respects the 60 s per-player / 20 s global cooldowns.

## Impact, Risks & Rollback

- **Impact:** Zero Paper restarts; only `oracle-minecraft-bridge.service` restarts (~2 s reconnect) and `oracle-mission-rotate.service` reloads `Misiones` + `OracleCompanion` in place.
- **Risks:** Mid-progress players on an outgoing v2 mission lose visibility of it at rotation time (safe—verified no NPE in `Misiones`). Event reactions use the single CPU inference slot only when idle and yield immediately to player chat.
- **Rollback:**
  ```bash
  sudo cp /opt/oracle-missions/rotate_missions.py.v2.bak /opt/oracle-missions/rotate_missions.py
  sudo cp /etc/oracle-missions/mission-pool.json.v2.bak /etc/oracle-missions/mission-pool.json
  sudo cp /opt/oracle-bridge/oracle-minecraft-bridge.pyz.prev.bak \
    /opt/oracle-bridge/oracle-minecraft-bridge.pyz
  sudo systemctl restart oracle-minecraft-bridge.service
  sudo systemctl start oracle-mission-rotate.service
  ```
