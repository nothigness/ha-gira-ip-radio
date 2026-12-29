"""Redacted diagnostics for Gira IP Radio."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_KEEP_CONNECTED,
    CONF_PAIR,
    CONF_READ_DISPLAY,
    CONF_READ_FAVORITE_PROBE,
    CONF_SONOS_FAVORITES,
    CONF_SONOS_PLAYER,
)


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry):
    """Return useful status without addresses, entity IDs or display text."""
    data = entry.runtime_data.data
    options = entry.options
    return {
        "settings": {
            "pair_requested": entry.data.get(CONF_PAIR, False),
            "keep_connected": options.get(CONF_KEEP_CONNECTED, True),
            "read_display": options.get(CONF_READ_DISPLAY, True),
            "read_favorite_probe": options.get(CONF_READ_FAVORITE_PROBE, False),
            "sonos_link_configured": bool(
                options.get(CONF_SONOS_FAVORITES) and options.get(CONF_SONOS_PLAYER)
            ),
        },
        "radio": None if data is None else {
            "power": data.power,
            "volume_step": data.volume,
            "mode": "wlan_radio" if data.mode == 0 else "sonos",
            "display_available": data.display is not None,
            "favorite_probe_available": data.favorite_probe is not None,
            "favorite_raw_7b": data.favorite_probe.raw_7b if data.favorite_probe else None,
        },
    }
