package dev.oracle.companion;

import com.misiones.MisionesPlugin;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Bukkit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.command.PluginCommand;
import org.bukkit.plugin.Plugin;
import org.bukkit.plugin.java.JavaPlugin;

/**
 * Stage 2 companion plugin tying Oracle's Citizens NPC navigator pause to
 * Misiones QuestMenu viewers and delivering private Oracle lines on mission
 * accept and completion.
 */
public final class OracleCompanionPlugin extends JavaPlugin implements CommandExecutor {

    private OraclePauseController pauseController;
    private OracleMissionDialogueListener dialogueListener;

    @Override
    public void onEnable() {
        saveDefaultConfig();

        Plugin misionesRaw = Bukkit.getPluginManager().getPlugin("Misiones");
        if (!(misionesRaw instanceof MisionesPlugin misiones)) {
            getLogger().severe("Misiones plugin not found or incompatible; disabling OracleCompanion.");
            Bukkit.getPluginManager().disablePlugin(this);
            return;
        }

        pauseController = new OraclePauseController(this);
        dialogueListener = new OracleMissionDialogueListener(this, misiones);

        Bukkit.getPluginManager().registerEvents(pauseController, this);
        Bukkit.getPluginManager().registerEvents(dialogueListener, this);

        pauseController.start();
        dialogueListener.start();

        PluginCommand cmd = getCommand("oraclecompanion");
        if (cmd != null) {
            cmd.setExecutor(this);
        }

        getLogger().info("OracleCompanion enabled for Citizens NPC ID "
                + getConfig().getInt("oracle-npc-id", 0) + ".");
    }

    @Override
    public void onDisable() {
        if (dialogueListener != null) {
            dialogueListener.shutdown();
            dialogueListener = null;
        }
        if (pauseController != null) {
            pauseController.shutdown();
            pauseController = null;
        }
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (args.length == 1 && args[0].equalsIgnoreCase("reload")) {
            reloadConfig();
            if (pauseController != null) {
                pauseController.start();
            }
            if (dialogueListener != null) {
                dialogueListener.start();
            }
            sender.sendMessage(Component.text("OracleCompanion config reloaded.", NamedTextColor.GREEN));
            return true;
        }
        sender.sendMessage(Component.text("Usage: /oraclecompanion reload", NamedTextColor.YELLOW));
        return true;
    }
}
