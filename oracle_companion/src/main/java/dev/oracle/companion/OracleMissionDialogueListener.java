package dev.oracle.companion;

import com.misiones.MisionesPlugin;
import com.misiones.PlayerData;
import com.misiones.Quest;
import com.misiones.QuestMenu;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.minimessage.MiniMessage;
import net.kyori.adventure.text.serializer.plain.PlainTextComponentSerializer;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.scheduler.BukkitTask;

/**
 * Watches Misiones PlayerData state transitions for online players and sends
 * private Oracle dialogue lines on confirmed mission acceptance and completion.
 */
public final class OracleMissionDialogueListener implements Listener {

    private static final MiniMessage MM = MiniMessage.miniMessage();
    private static final PlainTextComponentSerializer PLAIN = PlainTextComponentSerializer.plainText();

    private final OracleCompanionPlugin plugin;
    private final MisionesPlugin misiones;
    private final Map<UUID, Set<String>> knownActive = new HashMap<>();
    private final Map<UUID, Set<String>> knownCompleted = new HashMap<>();
    private BukkitTask pollTask;

    public OracleMissionDialogueListener(OracleCompanionPlugin plugin, MisionesPlugin misiones) {
        this.plugin = plugin;
        this.misiones = misiones;
    }

    public void start() {
        stopPoll();
        knownActive.clear();
        knownCompleted.clear();

        for (Player player : Bukkit.getOnlinePlayers()) {
            seedSnapshot(player.getUniqueId());
        }

        long interval = Math.max(2L, plugin.getConfig().getLong("poll-interval-ticks", 5L));
        pollTask = Bukkit.getScheduler().runTaskTimer(plugin, this::pollAllOnlinePlayers, interval, interval);
    }

    public void shutdown() {
        stopPoll();
        knownActive.clear();
        knownCompleted.clear();
    }

    private void stopPoll() {
        if (pollTask != null) {
            pollTask.cancel();
            pollTask = null;
        }
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onPlayerJoin(PlayerJoinEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        // Wait 1 tick so Misiones' QuestListener.onJoin finishes loading PlayerData.
        Bukkit.getScheduler().runTask(plugin, () -> {
            Player player = Bukkit.getPlayer(playerId);
            if (player != null && player.isOnline()) {
                seedSnapshot(playerId);
            }
        });
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onPlayerQuit(PlayerQuitEvent event) {
        UUID playerId = event.getPlayer().getUniqueId();
        knownActive.remove(playerId);
        knownCompleted.remove(playerId);
    }

    /**
     * Trigger an immediate next-tick check after a QuestMenu click so accept
     * lines feel instantaneous rather than waiting for the periodic poll.
     */
    @EventHandler(priority = EventPriority.MONITOR)
    public void onQuestMenuClick(InventoryClickEvent event) {
        if (!(event.getWhoClicked() instanceof Player player)) {
            return;
        }
        if (!(event.getView().getTopInventory().getHolder() instanceof QuestMenu)) {
            return;
        }
        UUID playerId = player.getUniqueId();
        Bukkit.getScheduler().runTask(plugin, () -> {
            Player online = Bukkit.getPlayer(playerId);
            if (online != null && online.isOnline()) {
                checkPlayer(online);
            }
        });
    }

    private void seedSnapshot(UUID playerId) {
        PlayerData pd = misiones.data().get(playerId);
        if (pd == null) {
            return;
        }
        knownActive.put(playerId, new HashSet<>(pd.active.keySet()));
        knownCompleted.put(playerId, new HashSet<>(pd.completed));
    }

    private void pollAllOnlinePlayers() {
        for (Player player : Bukkit.getOnlinePlayers()) {
            checkPlayer(player);
        }
    }

    private void checkPlayer(Player player) {
        UUID playerId = player.getUniqueId();
        if (!knownActive.containsKey(playerId) || !knownCompleted.containsKey(playerId)) {
            seedSnapshot(playerId);
            return;
        }

        PlayerData pd = misiones.data().get(playerId);
        if (pd == null) {
            return;
        }

        Set<String> prevActive = knownActive.get(playerId);
        Set<String> prevCompleted = knownCompleted.get(playerId);

        Set<String> curActive = new HashSet<>(pd.active.keySet());
        Set<String> curCompleted = new HashSet<>(pd.completed);

        for (String questId : curActive) {
            if (!prevActive.contains(questId)) {
                sendOracleLine(player, questId, "accepted");
            }
        }

        for (String questId : curCompleted) {
            if (!prevCompleted.contains(questId)) {
                sendOracleLine(player, questId, "completed");
            }
        }

        knownActive.put(playerId, curActive);
        knownCompleted.put(playerId, curCompleted);
    }

    private void sendOracleLine(Player player, String questId, String phase) {
        String template = plugin.getConfig().getString("quests." + questId + "." + phase);
        if (template == null || template.isBlank()) {
            template = plugin.getConfig().getString("default." + phase);
        }
        if (template == null || template.isBlank()) {
            return;
        }

        String questDisplay = resolveQuestDisplayName(questId);
        String body = template.replace("{quest}", questDisplay);
        String prefixRaw = plugin.getConfig().getString("prefix", "<light_purple>[Oracle]</light_purple> <white>");

        Component message = MM.deserialize(prefixRaw).append(Component.text(body));
        player.sendMessage(message);
    }

    private String resolveQuestDisplayName(String questId) {
        Quest quest = misiones.quests().get(questId);
        if (quest == null || quest.name == null || quest.name.isBlank()) {
            return questId;
        }
        String plain = PLAIN.serialize(MM.deserialize(quest.name)).trim();
        return plain.isEmpty() ? questId : plain;
    }
}
