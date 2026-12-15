package com.aliiensmp.aliienItemBlacklist;

import static org.junit.jupiter.api.Assertions.*;

import org.bukkit.Material;
import org.junit.jupiter.api.Test;

import java.util.*;

class ConfigurationTest extends PluginFixture {
    @Test
    void reloadReplacesItemsAndIgnoresInvalidEntries() {
        assertEquals(Set.of(Material.DIAMOND, Material.EMERALD), cache.getBlacklistedItems());
        assertTrue(cache.isWorldDisabled("CREATIVE"));
        assertFalse(cache.isWorldDisabled("survival"));
        config.set("blacklisted-items", List.of("STONE"));
        cache.loadCache();
        assertEquals(Set.of(Material.STONE), cache.getBlacklistedItems());
    }
}
