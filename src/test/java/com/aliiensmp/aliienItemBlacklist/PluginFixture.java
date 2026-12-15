package com.aliiensmp.aliienItemBlacklist;

import static org.mockito.Mockito.*;

import be.seeseemelk.mockbukkit.MockBukkit;
import be.seeseemelk.mockbukkit.entity.PlayerMock;

import com.aliiensmp.aliienItemBlacklist.config.Settings;
import com.aliiensmp.aliienItemBlacklist.listeners.ItemBlacklistListener;
import com.aliiensmp.aliienItemBlacklist.services.AlertLogger;
import com.aliiensmp.aliienItemBlacklist.utils.ItemsCache;
import com.aliiensmp.core.config.ConfigManager;
import com.aliiensmp.core.lib.boostedyaml.YamlDocument;

import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.*;
import java.util.List;

abstract class PluginFixture {
    @TempDir Path directory;
    PlayerMock player;
    AlertLogger alerts;
    ItemsCache cache;
    YamlDocument config, settings;

    @BeforeEach
    void start() throws Exception {
        var server = MockBukkit.mock();
        player = server.addPlayer();
        var plugin = mock(AliienItemBlacklist.class);
        alerts = mock(AlertLogger.class);
        when(plugin.getAlertLogger()).thenReturn(alerts);
        settings = load("settings.yml");
        settings.set("show-alerts", false);
        settings.set("disabled-worlds", List.of("creative"));
        ConfigManager.bindConfig(settings, Settings.class);
        config = load("config.yml");
        config.set("blacklisted-items", List.of("diamond", "DIAMOND", "INVALID_ITEM", "EMERALD"));
        cache = new ItemsCache(plugin, config, settings);
        cache.loadCache();
        server.getPluginManager()
                .registerEvents(
                        new ItemBlacklistListener(plugin, cache), MockBukkit.createMockPlugin());
    }

    private YamlDocument load(String name) throws Exception {
        var path = directory.resolve(name);
        try (var stream = getClass().getResourceAsStream("/" + name)) {
            Files.copy(stream, path);
        }
        return YamlDocument.create(path.toFile());
    }

    @AfterEach
    void stop() throws Exception {
        try {
            if (settings != null) {
                settings.reload();
                ConfigManager.bindConfig(settings, Settings.class);
            }
        } finally {
            MockBukkit.unmock();
        }
    }
}
