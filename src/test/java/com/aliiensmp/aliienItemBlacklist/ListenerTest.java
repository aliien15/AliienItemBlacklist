package com.aliiensmp.aliienItemBlacklist;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import be.seeseemelk.mockbukkit.MockBukkit;

import com.aliiensmp.aliienItemBlacklist.config.Settings;
import com.aliiensmp.core.config.ConfigManager;

import net.kyori.adventure.text.Component;

import org.bukkit.Material;
import org.bukkit.entity.Item;
import org.bukkit.event.entity.EntityPickupItemEvent;
import org.bukkit.event.inventory.PrepareItemCraftEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerSwapHandItemsEvent;
import org.bukkit.inventory.CraftingInventory;
import org.bukkit.inventory.ItemStack;
import org.junit.jupiter.api.Test;

import java.util.List;

class ListenerTest extends PluginFixture {
    private boolean swap(Material material) {
        var item = new ItemStack(material);
        player.getInventory().setItemInMainHand(item);
        var event = new PlayerSwapHandItemsEvent(player, null, item);
        MockBukkit.getMock().getPluginManager().callEvent(event);
        return event.isCancelled();
    }

    @Test
    void confiscatesAndLogsOnlyBlockedItems() {
        assertFalse(swap(Material.STONE));
        assertEquals(Material.STONE, player.getInventory().getItemInMainHand().getType());
        assertTrue(swap(Material.DIAMOND));
        assertTrue(player.getInventory().getItemInMainHand().getType().isAir());
        verify(alerts).logBlacklistedItem(player, Material.DIAMOND);
        verifyNoMoreInteractions(alerts);
    }

    @Test
    void permissionIsMaterialSpecific() {
        player.addAttachment(
                MockBukkit.createMockPlugin(), "aliien.itemblacklist.bypass.diamond", true);
        assertFalse(swap(Material.DIAMOND));
        assertTrue(swap(Material.EMERALD));
    }

    @Test
    void strictModeOverridesGlobalBypass() {
        player.addAttachment(MockBukkit.createMockPlugin(), "aliien.itemblacklist.bypass", true);
        assertFalse(swap(Material.DIAMOND));
        Settings.STRICT_MODE = true;
        assertTrue(swap(Material.DIAMOND));
    }

    @Test
    void disabledWorldSkipsEnforcement() {
        settings.set("disabled-worlds", List.of(player.getWorld().getName()));
        ConfigManager.bindConfig(settings, Settings.class);
        cache.loadCache();
        assertFalse(swap(Material.DIAMOND));
        verifyNoInteractions(alerts);
    }

    @Test
    void joinRemovesAllBlockedStacksAndAlertsOnce() {
        var inventory = player.getInventory();
        inventory.setItem(2, new ItemStack(Material.DIAMOND, 4));
        inventory.setItem(3, new ItemStack(Material.EMERALD));
        inventory.setItem(4, new ItemStack(Material.STONE, 3));
        MockBukkit.getMock()
                .getPluginManager()
                .callEvent(new PlayerJoinEvent(player, Component.empty()));
        assertFalse(inventory.contains(Material.DIAMOND));
        assertFalse(inventory.contains(Material.EMERALD));
        assertEquals(3, inventory.getItem(4).getAmount());
        verify(alerts).logBlacklistedItem(player, Material.EMERALD);
        verifyNoMoreInteractions(alerts);
    }

    @Test
    void pickupDeletesItemUnlessAlreadyCancelled() {
        var item = mock(Item.class);
        when(item.getItemStack()).thenReturn(new ItemStack(Material.DIAMOND));
        var event = new EntityPickupItemEvent(player, item, 0);
        event.setCancelled(true);
        var manager = MockBukkit.getMock().getPluginManager();
        manager.callEvent(event);
        verify(item, never()).remove();
        verifyNoInteractions(alerts);
        event.setCancelled(false);
        manager.callEvent(event);
        assertTrue(event.isCancelled());
        verify(item).remove();
        verify(alerts).logBlacklistedItem(player, Material.DIAMOND);
    }

    @Test
    void craftingSuppressesOnlyProhibitedResults() {
        var inventory = mock(CraftingInventory.class);
        var event = new PrepareItemCraftEvent(inventory, player.getOpenInventory(), false);
        var manager = MockBukkit.getMock().getPluginManager();
        when(inventory.getResult()).thenReturn(new ItemStack(Material.STONE));
        manager.callEvent(event);
        verify(inventory, never()).setResult(null);
        when(inventory.getResult()).thenReturn(new ItemStack(Material.DIAMOND));
        manager.callEvent(event);
        verify(inventory).setResult(null);
        verifyNoInteractions(alerts);
    }
}
