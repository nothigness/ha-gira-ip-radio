"""Gira IP Radio integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant

from .client import GiraClient
from .const import CONF_KEEP_CONNECTED, CONF_PAIR, CONF_READ_DISPLAY, CONF_READ_FAVORITE_PROBE
from .coordinator import GiraCoordinator

PLATFORMS = [Platform.MEDIA_PLAYER, Platform.SELECT, Platform.NUMBER, Platform.BUTTON, Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = GiraClient(
        hass, entry.data[CONF_ADDRESS], entry.data.get(CONF_PAIR, False),
        keep_connected=entry.options.get(CONF_KEEP_CONNECTED, True),
        allow_sonos=entry.options.get(True),
        read_display=entry.options.get(CONF_READ_DISPLAY, True),
        read_favorite_probe=entry.options.get(CONF_READ_FAVORITE_PROBE, False),
    )
    coordinator = GiraCoordinator(hass, entry, client)
    try:
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await client.async_close()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.async_close()
    return unloaded
