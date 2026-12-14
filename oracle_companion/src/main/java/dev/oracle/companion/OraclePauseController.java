package dev.oracle.companion;

import com.misiones.QuestMenu;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import net.citizensnpcs.api.CitizensAPI;
import net.citizensnpcs.api.ai.Navigator;
import net.citizensnpcs.api.event.NPCDespawnEvent;
import net.citizensnpcs.api.event.NPCRightClickEvent;
import net.citizensnpcs.api.npc.NPC;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryCloseEvent;
import org.bukkit.event.inventory.InventoryOpenEvent;
import org.bukkit.event.player.PlayerKickEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.inventory.Inventory;
import org.bukkit.scheduler.BukkitTask;

/**
 * Pauses Oracle's Citizens Navigator while at least one player is viewing a
 * Misiones QuestMenu opened by right-clicking Oracle.
 */
public final class OraclePauseController implements Listener {

    private final OracleCompanionPlugin plugin;
    private final Map<UUID, Long> pendingClickAtMs = new HashMap<>();
    private final Set<UUID> activeViewers = new HashSet<>();
    private boolean pausedByUs = false;
    private BukkitTask sweepTask;

    public OraclePauseController(OracleCompanionPlugin plugin) {
        this.plugin = plugin;
    }

    public void start() {
        stopSweep();
        long sweepTicks = Math.max(20L, plugin.getConfig().getLong("safety-sweep-ticks", 100L));
        sweepTask = Bukkit.getScheduler().runTaskTimer(plugin, this::safetySweep, sweepTicks, sweepTicks);
    }

    public void shutdown() {
        stopSweep();
        pendingClickAtMs.clear();
        activeViewers.clear();
        releasePauseIfOwned();
    }

    public int activeViewerCount() {
        return activeViewers.size();
    }

    private void stopSweep() {
        if (sweepTask != null) {
            sweepTask.cancel();
            sweepTask = null;
        }
    }

    private int oracleNpcId() {
        return plugin.getConfig().getInt("oracle-npc-id", 0);
    }

    private long clickWindowMs() {
        return Math.max(200L, plugin.getConfig().getLong("click-window-ms", 1500L));
    }

    private NPC resolveOracleNpc() {
        if (!CitizensAPI.hasImplementation()) {
            return null;
        }
        return CitizensAPI.getNPCRegistry().getById(oracleNpcId());
    }

    private boolean isQuestMenu(Inventory inventory) {
        return inventory != null && inventory.getHolder() instanceof QuestMenu;
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onNpcRightClick(NPCRightClickEvent event) {
        if (event.getNPC().getId() != oracleNpcId()) {
            return;
        }
        pendingClickAtMs.put(event.getClicker().getUniqueId(), System.currentTimeMillis());
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onInventoryOpen(InventoryOpenEvent event) {
        if (!(event.getPlayer() instanceof Player player)) {
            return;
        }
        if (!isQuestMenu(event.getInventory())) {
            return;
        }

        UUID playerId = player.getUniqueId();
        Long clickedAt = pendingClickAtMs.remove(playerId);
        boolean openedViaOracle = clickedAt != null && (System.currentTimeMillis() - clickedAt) <= clickWindowMs();

        // Keep already-tracked viewers across QuestMenu refreshes/page switches,
        // but ignore /misiones opened from elsewhere without clicking Oracle.
        if (!openedViaOracle && !activeViewers.contains(playerId)) {
            return;
        }

        activeViewers.add(playerId);
        syncPauseState();

        if (openedViaOracle && plugin.getConfig().getBoolean("face-viewer-on-open", true)) {
            NPC npc = resolveOracleNpc();
            if (npc != null && npc.isSpawned()) {
                npc.faceLocation(player.getLocation());
            }
        }
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onInventoryClose(InventoryCloseEvent event) {
        if (!(event.getPlayer() instanceof Player player)) {
            return;
        }
        UUID playerId = player.getUniqueId();
        if (!activeViewers.contains(playerId)) {
            return;
        }
        if (!isQuestMenu(event.getInventory())) {
            return;
        }

        // Defer 1 tick so page/menu transitions that reopen QuestMenu stay paused.
        Bukkit.getScheduler().runTask(plugin, () -> {
            if (!player.isOnline() || !isQuestMenu(player.getOpenInventory().getTopInventory())) {
                activeViewers.remove(playerId);
                syncPauseState();
            }
        });
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onPlayerQuit(PlayerQuitEvent event) {
        removePlayer(event.getPlayer().getUniqueId());
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onPlayerKick(PlayerKickEvent event) {
        removePlayer(event.getPlayer().getUniqueId());
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onNpcDespawn(NPCDespawnEvent event) {
        if (event.getNPC().getId() != oracleNpcId()) {
            return;
        }
        pendingClickAtMs.clear();
        activeViewers.clear();
        if (pausedByUs) {
            Navigator navigator = event.getNPC().getNavigator();
            if (navigator != null) {
                navigator.setPaused(false);
            }
            pausedByUs = false;
        }
    }

    private void removePlayer(UUID playerId) {
        pendingClickAtMs.remove(playerId);
        if (activeViewers.remove(playerId)) {
            syncPauseState();
        }
    }

    private void safetySweep() {
        long now = System.currentTimeMillis();
        long expiry = clickWindowMs() * 2L;
        pendingClickAtMs.entrySet().removeIf(entry -> (now - entry.getValue()) > expiry);

        boolean changed = false;
        Iterator<UUID> it = activeViewers.iterator();
        while (it.hasNext()) {
            UUID playerId = it.next();
            Player player = Bukkit.getPlayer(playerId);
            if (player == null || !player.isOnline() || !isQuestMenu(player.getOpenInventory().getTopInventory())) {
                it.remove();
                changed = true;
            }
        }
        if (changed || (pausedByUs && activeViewers.isEmpty())) {
            syncPauseState();
        }
    }

    private void syncPauseState() {
        NPC npc = resolveOracleNpc();
        if (npc == null || !npc.isSpawned()) {
            if (activeViewers.isEmpty()) {
                pausedByUs = false;
            }
            return;
        }

        Navigator navigator = npc.getNavigator();
        if (navigator == null) {
            return;
        }

        if (!activeViewers.isEmpty()) {
            if (!navigator.isPaused()) {
                navigator.setPaused(true);
            }
            pausedByUs = true;
        } else {
            releasePauseIfOwned();
        }
    }

    private void releasePauseIfOwned() {
        if (!pausedByUs) {
            return;
        }
        NPC npc = resolveOracleNpc();
        if (npc != null) {
            Navigator navigator = npc.getNavigator();
            if (navigator != null && navigator.isPaused()) {
                navigator.setPaused(false);
            }
        }
        pausedByUs = false;
    }
}
