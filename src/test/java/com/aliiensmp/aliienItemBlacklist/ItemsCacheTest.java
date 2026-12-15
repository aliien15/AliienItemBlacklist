package com.aliiensmp.aliienItemBlacklist;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import com.aliiensmp.aliienItemBlacklist.utils.ItemsCache;
import com.aliiensmp.core.lib.boostedyaml.YamlDocument;

import org.bukkit.Material;
import org.junit.jupiter.api.Test;

import java.util.List;

class ItemsCacheTest {
    @Test
    void onlyChangesPersist() throws Exception {
        var config = mock(YamlDocument.class);
        var cache = new ItemsCache(null, config, null);
        assertFalse(cache.removeBlacklistedItem(Material.DIAMOND));
        assertTrue(cache.addBlacklistedItem(Material.DIAMOND));
        assertFalse(cache.addBlacklistedItem(Material.DIAMOND));
        assertTrue(cache.isBlacklisted(Material.DIAMOND));
        verify(config).set("blacklisted-items", List.of("DIAMOND"));
        verify(config, timeout(2000)).save();
        assertTrue(cache.removeBlacklistedItem(Material.DIAMOND));
        assertFalse(cache.isBlacklisted(Material.DIAMOND));
        verify(config).set("blacklisted-items", List.of());
        verify(config, timeout(2000).times(2)).save();
        verifyNoMoreInteractions(config);
    }
}
