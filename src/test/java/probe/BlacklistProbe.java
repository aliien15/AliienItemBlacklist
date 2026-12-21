package probe;

import com.aliiensmp.aliienItemBlacklist.AliienItemBlacklist;
import com.aliiensmp.aliienItemBlacklist.utils.ItemsCache;

import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.plugin.java.JavaPlugin;

import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.logging.Level;

public final class BlacklistProbe extends JavaPlugin {
    @Override
    public void onEnable() {
        getServer().getGlobalRegionScheduler().run(this, task -> checkPlugin());
    }

    private void checkPlugin() {
        boolean enabled = false, command = false, blocked = false, allowed = false;
        try {
            var plugin =
                    (AliienItemBlacklist)
                            getServer().getPluginManager().getPlugin("AliienItemBlacklist");
            enabled = plugin != null && plugin.isEnabled();
            command = getServer().getCommandMap().getCommand("itemblacklist") != null;
            // Inspect the live cache without adding a test-only API to the release.
            var field = AliienItemBlacklist.class.getDeclaredField("cache");
            field.setAccessible(true);
            var cache = (ItemsCache) field.get(plugin);
            blocked = cache.isBlacklisted(Material.DIAMOND);
            allowed = !cache.isBlacklisted(Material.BEDROCK);
        } catch (Throwable error) {
            getLogger().log(Level.SEVERE, "Compatibility probe failed", error);
        }
        boolean folia;
        try {
            Class.forName("io.papermc.paper.threadedregions.RegionizedServer");
            folia = true;
        } catch (ClassNotFoundException paper) {
            folia = false;
        }
        String result =
                """
{"minecraft":"%s","folia":%b,"success":%b,
"checks":{"enabled":%b,"command":%b,"blocked":%b,"allowed":%b}}
"""
                        .formatted(
                                Bukkit.getMinecraftVersion(),
                                folia,
                                enabled && command && blocked && allowed,
                                enabled,
                                command,
                                blocked,
                                allowed);
        try {
            var dir = Files.createDirectories(getDataFolder().toPath());
            var temp = Files.writeString(dir.resolve("result.tmp"), result);
            Files.move(temp, dir.resolve("result.json"), StandardCopyOption.ATOMIC_MOVE);
        } catch (java.io.IOException error) {
            throw new java.io.UncheckedIOException(error);
        }
    }
}
