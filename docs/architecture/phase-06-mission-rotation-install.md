# Phase 06 — 10-Mission Rotating Pool install proposal

## Purpose

Maintain a curated pool of 10 admin-approved survival missions in [mission-pool.json](../../configs/missions/mission-pool.json) and unlock **2 missions per day** (configurable to `1` or `2`, daily or every N days in `America/New_York`) via [rotate_missions.py](../../scripts/rotate_missions.py):

- Preserves permanent quests (`misiondia1`, `escudo`) verbatim in `plugins/Misiones/quests.yml`.
- Assigns a date-suffixed ID (`<base_id>_<YYYYMMDD>`) to each active mission so `repeatable: false` prevents farming within the active window while allowing players to run the mission again when it cycles back 5 days later.
- Syncs the matching Spanish `[Oracle]` accept/complete lines into `plugins/OracleCompanion/config.yml`.
- Applies live via `misionadmin reload` and `oraclecompanion reload` with **zero Paper restarts**.

## Curated 10-Mission Pool

| # | Base ID | Objective | Reward |
| --- | --- | --- | --- |
| 1 | `guardia_del_castillo` | `KILL` 5 `zombie` | `2x iron_ingot`, `5x coal` |
| 2 | `caza_de_esqueletos` | `KILL` 5 `skeleton` | `2x iron_ingot`, `12x arrow` |
| 3 | `limpieza_de_aracnidos` | `KILL` 5 `spider` | `2x iron_ingot`, `6x string` |
| 4 | `cuidado_con_la_polvora` | `KILL` 3 `creeper` | `3x iron_ingot`, `4x torch` |
| 5 | `turno_en_la_mina` | `MINE` 16 `coal_ore` | `2x iron_ingot`, `4x cooked_beef` |
| 6 | `vena_de_hierro` | `MINE` 8 `iron_ore` | `2x gold_ingot`, `8x torch` |
| 7 | `cosecha_de_roble` | `MINE` 24 `oak_log` | `2x iron_ingot`, `8x bread` |
| 8 | `piedra_para_la_muralla` | `MINE` 32 `stone` | `2x iron_ingot`, `6x coal` |
| 9 | `provisiones_del_horno` | `CRAFT` 6 `bread` | `2x iron_ingot`, `4x cooked_beef` |
| 10 | `antorchas_para_la_noche` | `CRAFT` 16 `torch` | `2x iron_ingot`, `4x coal` |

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
3. **Optional daily automation (requires separate approval for persistent systemd timer):**
   - Add a `systemd` timer at `05:00 America/New_York` that runs `rotate_missions.py` as `amp` and sends `misionadmin reload` + `oraclecompanion reload` through AMP's console API.

## Impact, Risks & Rollback

- **Impact:** Zero Paper restarts; only updates `quests.yml` and `OracleCompanion/config.yml` atomically and reloads both plugins in place.
- **Risks:** Mid-progress players on an expired mission lose visibility of it at rotation time (safe — no NPE in `Misiones`). Mitigated by scheduling rotation at a quiet hour (`05:00 America/New_York`) or using `cycle_days: 2`.
- **Rollback:** Restore the `.bak` copies of `quests.yml` and `OracleCompanion/config.yml`, then run `misionadmin reload` and `oraclecompanion reload` in AMP Console.
