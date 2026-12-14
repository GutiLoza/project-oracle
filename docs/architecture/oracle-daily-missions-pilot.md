# Oracle daily mission pilot

## First manual mission

**Guardia del castillo** (`guardia_del_castillo`). A server admin defines and publishes this mission. Each player defeats five zombies after accepting it. The quest plugin must credit the kill to the participating player and keep progress per player. The reward is 2 `minecraft:iron_ingot` and 5 `minecraft:coal`, claimable once per player for this mission. Use a single run for the first pilot and leave automatic reset disabled.

Player-facing text: “El castillo necesita guardia. Aceptá la misión y derrotá a cinco zombis. Al completarla, podés cobrar dos lingotes de hierro y cinco de carbón una vez.”

The owner confirmed that Misiones created `guardia_del_castillo`. Its help lists `/misiones` as the player menu. Configure the two item stacks through `/misionadmin rewards guardia_del_castillo` once as an admin. To open the mission menu from Oracle, select her NPC ID in the AMP console, use `npc command` to check for an existing menu binding, then run `npc command add -r -p misiones` if needed. Citizens runs `misiones` as the clicking player with that player's normal permissions. Save with `citizens save` after the player test. To roll back the binding, use `npc command remove <menu-command-id>` and save. [Citizens click commands](https://wiki.citizensnpcs.co/NPC_Commands)

The owner verified that Oracle's right-click opens the menu after removing the obsolete command binding.

Read-only inspection of `Misiones-1.0.5.jar` (SHA-256 `85e4b5ae0ea913185dd5fb6941ee0b33ffbfa312765b64aa96b610260c2e0d05`, `api-version: 26.3`, custom plugin `com.misiones.MisionesPlugin` reporting `1.0.0`), live `plugins/Misiones/quests.yml`, and `logs/latest.log` resolved the earlier test anomalies:

- **Reward failure root cause (fixed in live `quests.yml`):** The earlier `QuestService.complete` `CommandException` was caused by a malformed `rewardcmd` that concatenated two commands on one line. The owner subsequently ran `clearrewards`, added `2x minecraft:iron_ingot` and `5x minecraft:coal` via `/misionadmin rewarditem guardia_del_castillo`, and set `repeatable: false`. Live `quests.yml` now has `reward.commands: []` and both item stacks stored directly.
- **Payout behavior:** `QuestService.complete` awards items automatically on completion (no separate claim click) using `PlayerInventory.addItem(item.clone())` and drops any overflow at the player's location via `World.dropItemNaturally(...)`.
- **Progress chat line (fixed in live `quests.yml`):** `QuestService.showProgress` formats `<quest.name> <objective> <cur>/<goal>` and sends it privately to the participating player only (never broadcast). The long kill text occurred before the owner shortened `guardia_del_castillo`'s `name` to `<gold>Guardia del castillo`.
- **Retesting without a fresh account:** `/misionadmin reset <player>` clears a connected player's `active` and `completed` sets in `plugins/Misiones/data/<uuid>.yml`. Because it resets all quests for that player, preserve or re-apply any other completed quests if testing on a main account. Confirm five ordinary zombie kills award both stacks once, and verify `repeatable: false` blocks a second completion.

## Oracle's mission interactions

Opening the menu, browsing, and closing it are silent. Oracle speaks privately when Misiones confirms a player accepted a mission or received its reward. For Guardia del castillo, the accepted line can be “Derrotá a cinco zombis y volvé cuando termines.” The reward line can be “Bien hecho. Ahí van tus dos lingotes de hierro y cinco de carbón.” Send the reward line only after a successful payout.

The owner confirmed that the generic click greeting is gone after removing the `oracle_npc_interact` binding. Live `plugins/Citizens/saves.yml` confirms the menu binding (`misiones:misiones`, right-click, as player), `navigator.speedmodifier: 0.65`, `wander` (`xrange: 6`, `yrange: 2`, curated castle `regionCentres`), and `pausepathfinding` (`rightclick: true`, `lockoutduration: 160`, `pauseticks: 0`). Restore the prior speed or binding if rolling back.

For the full pause, tie Oracle's pathfinding to the actual mission inventory opened through her click. Keep her stationary while any player is viewing it. Resume when the last viewer closes it or disconnects, and release stale pauses if the plugin disables or Oracle despawns. Verify that opening another inventory or browsing from elsewhere does not pause Oracle. A timer can stop her briefly but cannot determine when the last viewer leaves.

JAR inspection confirmed the exact integration surface on Paper 26.3:

- **Menu identity:** `com.misiones.QuestMenu` implements `org.bukkit.inventory.InventoryHolder`, so a companion Paper plugin can identify Oracle's mission inventory by holder class without fragile title-string matching or false pauses on other inventories.
- **Accept & completion signals:** `Misiones-1.0.5.jar` does not fire custom Bukkit events. Acceptance can be confirmed by pairing an `InventoryClickEvent` on `QuestMenu` with the quest ID appearing in `PlayerData.active`; confirmed payout can be tracked via `PlayerData.completed` / `active` state transitions after `QuestService.complete` finishes without exception. [Citizens Navigator API](https://jd.citizensnpcs.co/net/citizensnpcs/api/ai/Navigator.html) · [Paper inventory events](https://jd.papermc.io/paper/26.3/org/bukkit/event/inventory/package-summary.html)

## Future daily rotation & rotating mission pool

The rotation design uses pre-authored, admin-approved missions from a pool (e.g., ~10 missions) with 1–2 unlocked at a time on a schedule so players receive fresh missions even when admins are unavailable. Oracle-generated titles and announcements are deferred; the mission system owns objectives, progress, completion, and rewards.

JAR inspection of `Misiones-1.0.5.jar` established its exact capabilities and limits:

- **Supported objective types (`QuestType`):** `MINE`, `CRAFT`, `KILL`, `LOCATION`, `RAID`, `DELIVER`. There is **no `FISH` objective type** in `1.0.5`; a fishing-themed mission would require either a `DELIVER` objective (delivering caught fish to a designated chest) or extending the plugin.
- **Live rotation without Paper restarts:** `Misiones` has no per-quest `enabled` flag, but `/misionadmin reload` reloads `plugins/Misiones/quests.yml` live. A scheduled script can maintain the full pool separately, render the active 1–2 missions (plus any permanent quests) into `quests.yml`, and invoke `misionadmin reload` through AMP.
- **Repeatability across cycles:** `PlayerData.completed` is keyed by quest ID. To keep a mission one-time per active window (`repeatable: false`) while allowing players to run it again on a future rotation, assign a cycle/date suffix to the active quest ID (e.g., `guardia_del_castillo_20261214`). Before enabling automatic rotation, verify how active mid-progress quests behave when a quest ID is removed from `quests.yml` on reload.

### Fishing mission candidate

**Una vuelta por el muelle.** Catch five fish during the mission day. The reward is two iron ingots and five coal, claimable once per eligible player for that day's mission. Use a trusted fishing event that identifies the player and successful catch. Fish transferred between players or removed from storage give no progress. Start with America/New_York for the daily reset. Keep progress specific to the mission day and player UUID.

Fallback announcement for the pilot: “Una vuelta por el muelle. Pescá cinco peces hoy y ganá dos lingotes de hierro y cinco de carbón. Podés cobrar una vez.”

## Integration requirements

- Use Misiones for the mission and loot if the installed version supports server-verified fishing progress, a shared daily reset, and durable per-player reward claims. Verify which of those capabilities exist before configuring the pilot.
- Load the same owner-approved objective and reward for every player. The authoritative mission record supplies the target, reward, and expiration displayed to players. Oracle's generated text is limited to flavor and falls back to a reviewed line if generation fails.
- Let the existing mission system deliver the fixed reward. Verify how it handles full inventories, concurrent claims, and interrupted payouts. When payout is uncertain, hold the claim for review before any retry.

## Verification before live rewards

1. Check the installed plugin's author or website and inspect an existing mission definition or the default example generated by the installed plugin. Verify the schema and permissions for fishing objectives, reset, and claim persistence. Keep private server data in the homelab.
2. Use two test players. Verify each player starts at zero, the fifth successful catch makes only that player eligible, and a transferred fish produces no progress.
3. Verify each player receives one reward. Check repeated claims, a full inventory, a restart after payout, and the transition to a new mission day in a test environment.
4. Verify Oracle's announcement matches the registered mission. If Oracle generation fails, the reviewed announcement still gives the correct objective and reward.

For the reward check, compare inventory totals before and after claiming. The first eligible claim adds exactly 2 `minecraft:iron_ingot` and 5 `minecraft:coal`. Repeat claims add zero of both, including after reconnect and restart. Check that a full inventory preserves the player's ability to receive the entire bundle without duplicating a partial payout. Check the daily rollover with two players so one player's claim time cannot shift the shared reset.

Live configuration and scheduling are pending. Once the installed plugin is identified, record the exact configuration, affected services, approval requirements, verification commands, and rollback. Disable the pilot mission if reward behavior diverges from the verified rules and retain claim evidence for reconciliation.
