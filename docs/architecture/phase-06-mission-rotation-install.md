# Phase 06 — 10-Mission Rotating Pool install proposal

**Live & verified (Dec 16, 2026).** `/opt/oracle-missions/rotate_missions.py` (`92f23bdf…`), `/etc/oracle-missions/mission-pool.json` (`52ab3389…`), `oracle-mission-rotate.service`, and `oracle-mission-rotate.timer` (`53e2bfdd…`) are installed and enabled on `<minecraft-vm>`. Verified live test run: `ROTATED date=2026-12-16 active=cuidado_con_la_polvora_20261216,forja_dorada_20261216 reloaded=true`, `latest.log` confirmed `[Misiones] Misiones recargadas.` and `OracleCompanion config reloaded.`, all non-pool quests were preserved untouched, and the next scheduled run is `05:00 America/New_York` (`10:00 UTC`) daily.

## Purpose

Maintain a curated pool of 10 admin-approved survival missions in [mission-pool.json](../../configs/missions/mission-pool.json) and unlock **2 missions per day** (configurable to `1` or `2`, daily or every N days in `America/New_York`) via [rotate_missions.py](../../scripts/rotate_missions.py):

- Preserves permanent quests (`misiondia1`, `escudo`) verbatim in `plugins/Misiones/quests.yml`.
- Assigns a date-suffixed ID (`<base_id>_<YYYYMMDD>`) to each active mission so `repeatable: false` prevents farming within the active window while allowing players to run the mission again when it cycles back 5 days later.
- Syncs the matching Spanish `[Oracle]` accept/complete lines into `plugins/OracleCompanion/config.yml`.
- Applies live via `misionadmin reload` and `oraclecompanion reload` with **zero Paper restarts**.

## Curated 10-Mission Pool (5-Day Escalation Toward Saturday Nether Expedition)

| Day | Date | Base ID | Objective | Reward |
| --- | --- | --- | --- | --- |
| Day 1 | Mon Dec 14 | `guardia_del_castillo` | `KILL` 10 `zombie` | `4x iron_ingot`, `8x coal`, `6x cooked_beef` |
| Day 1 | Mon Dec 14 | `turno_en_la_mina` | `MINE` 24 `coal_ore` | `4x iron_ingot`, `16x torch`, `8x bread` |
| Day 2 | Tue Dec 15 | `caza_de_esqueletos` | `KILL` 10 `skeleton` | `6x iron_ingot`, `24x arrow`, `1x golden_apple` |
| Day 2 | Tue Dec 15 | `vena_de_hierro` | `MINE` 16 `iron_ore` | `6x iron_ingot`, `4x gold_ingot`, `8x cooked_beef` |
| Day 3 | Wed Dec 16 | `cuidado_con_la_polvora` | `KILL` 6 `creeper` | `1x diamond`, `8x iron_ingot`, `1x golden_apple` |
| Day 3 | Wed Dec 16 | `forja_dorada` | `CRAFT` 1 `golden_apple` | `2x diamond`, `6x gold_ingot`, `1x golden_apple` |
| Day 4 | Thu Dec 17 | `cazador_de_sombras` | `KILL` 3 `enderman` | `2x diamond`, `2x golden_apple`, `12x cooked_beef` |
| Day 4 | Thu Dec 17 | `forja_de_expedicion` | `CRAFT` full iron armor (`iron_helmet`, `iron_chestplate`, `iron_leggings`, `iron_boots`) | `2x diamond`, `4x obsidian`, `1x golden_apple` |
| Day 5 | Fri Dec 18 | `piedra_del_portal` | `MINE` 6 `obsidian` | `3x diamond`, `3x golden_apple`, `16x cooked_beef` |
| Day 5 | Fri Dec 18 | `ultima_guardia` | `KILL` 15 `zombie` + `KILL` 10 `skeleton` | `3x diamond`, `8x gold_ingot`, `2x golden_apple` |

## Local Validation

- `python3 -B -m unittest tests/test_mission_rotation.py -v` (`5/5` passed): verifies pool schema, full 10-mission 5-day cycle coverage with zero duplicates, preservation of `misiondia1`/`escudo`, `OracleCompanion/config.yml` `quests:` block update, `--dry-run`, and atomic file replacement.
- Bytecode check of `Misiones-1.0.5.jar` confirmed `QuestService.progress` and `checkAllLocations` null-check expired quest IDs safely and `QuestMenu.refresh` iterates only currently loaded quests.

## Deployment Steps (for owner approval)

1. **Stage files to `<minecraft-vm>`** (`/opt/oracle-missions/rotate_missions.py` and `/etc/oracle-missions/mission-pool.json`, `0755`/`0644`):
   - Back up live `plugins/Misiones/quests.yml` and `plugins/OracleCompanion/config.yml` first.
   - Run a `--dry-run` preview against live files before writing.
2. **Manual first rotation test (no Paper restart):**
   ```bash
   sudo -u amp python3 /opt/oracle-missions/rotate_missions.py \
       --pool /etc/oracle-missions/mission-pool.json \
       --quests-yml <AMP_INSTANCE>/Minecraft/plugins/Misiones/quests.yml \
       --companion-config <AMP_INSTANCE>/Minecraft/plugins/OracleCompanion/config.yml
   ```
   Then run `misionadmin reload` and `oraclecompanion reload` in the AMP Console (or in-game as OP) and confirm in Oracle's menu that `misiondia1`, `escudo`, and today's 2 rotated missions appear with intact rewards and Oracle lines.
3. **Automated daily `systemd` timer (`05:00 America/New_York`, requires explicit owner approval):**
   - Unit templates:
     - [oracle-mission-rotate.service](../../configs/systemd/oracle-mission-rotate.service) — oneshot unit running as `amp:amp` with `ProtectSystem=strict`, `NoNewPrivileges=yes`, `PrivateTmp=yes`, and `LoadCredential=amp_password:/etc/oracle-bridge/amp-password` (reusing the existing root-owned `0400` AMP credential without duplicating secrets). Runs `rotate_missions.py` and reloads `Misiones` + `OracleCompanion` over loopback `http://127.0.0.1:<AMP_PORT>`.
     - [oracle-mission-rotate.timer](../../configs/systemd/oracle-mission-rotate.timer) — triggers daily at `05:00 America/New_York` (`Persistent=false` so a mid-day VM reboot never swaps active missions out from under online players).
   - **Install commands on `<minecraft-vm>` (interactive `sudo`):**
     1. Update `/opt/oracle-missions/rotate_missions.py` with the AMP-reload-capable version (verify SHA-256).
     2. Render `<AMP_INSTANCE>`, `<AMP_PORT>`, and `<AMP_USER>` (matching `oracle-minecraft-bridge.service`'s existing `--amp-url` and `--amp-user`) into `/etc/systemd/system/oracle-mission-rotate.service` and install `/etc/systemd/system/oracle-mission-rotate.timer` (`0644`, `root:root`).
     3. Verify unit syntax, enable timer, and run one immediate test invocation (which rotates to today's date and reloads both plugins live):
        ```bash
        sudo systemd-analyze verify \
            /etc/systemd/system/oracle-mission-rotate.service \
            /etc/systemd/system/oracle-mission-rotate.timer
        sudo systemctl daemon-reload
        sudo systemctl enable --now oracle-mission-rotate.timer
        sudo systemctl start oracle-mission-rotate.service
        ```
   - **Verification:**
     ```bash
     systemctl list-timers oracle-mission-rotate.timer
     journalctl -u oracle-mission-rotate.service -n 20 -o cat
     ```
     Confirm `ROTATED date=YYYY-MM-DD active=... reloaded=true` in the journal, `NEXT` shows `05:00 EST`/`EDT` the following day, and `logs/latest.log` shows `[Misiones] Misiones recargadas.` and `OracleCompanion config reloaded.`.
   - **Rollback:**
     ```bash
     sudo systemctl disable --now oracle-mission-rotate.timer
     sudo rm -f /etc/systemd/system/oracle-mission-rotate.timer \
         /etc/systemd/system/oracle-mission-rotate.service
     sudo systemctl daemon-reload
     ```

## Impact, Risks & Rollback

- **Impact:** Zero Paper restarts; only updates `quests.yml` and `OracleCompanion/config.yml` atomically and reloads both plugins in place.
- **Risks:** Mid-progress players on an expired mission lose visibility of it at rotation time (safe — no NPE in `Misiones`). Mitigated by scheduling rotation at a quiet hour (`05:00 America/New_York`) or using `cycle_days: 2`.
- **Rollback:** Restore the `.bak` copies of `quests.yml` and `OracleCompanion/config.yml`, then run `misionadmin reload` and `oraclecompanion reload` in AMP Console.
