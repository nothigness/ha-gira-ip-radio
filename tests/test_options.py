"""Offline regression tests for options navigation and preserved links."""

import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

base = Path(__file__).resolve().parents[1] / "custom_components/gira_ip_radio"
package = types.ModuleType("gira_options_test")
package.__path__ = [str(base)]

class ConfigFlow:
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

class OptionsFlow:
    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_show_menu(self, **kwargs):
        return {"type": "menu", **kwargs}

ha = types.ModuleType("homeassistant")
entries = types.ModuleType("homeassistant.config_entries")
entries.ConfigFlow = ConfigFlow
entries.OptionsFlowWithReload = OptionsFlow
ha.config_entries = entries
const = types.ModuleType("homeassistant.const")
const.CONF_ADDRESS = "address"
core = types.ModuleType("homeassistant.core")
core.callback = lambda f: f
helpers = types.ModuleType("homeassistant.helpers")
selector = types.ModuleType("homeassistant.helpers.selector")
selector.EntitySelector = lambda config: config
helpers.selector = selector
client = types.ModuleType("gira_options_test.client")
client.GiraClient = object
client.RadioError = RuntimeError
client.WrongDeviceError = RuntimeError
vol = types.ModuleType("voluptuous")
vol.Optional = lambda key, **kwargs: key
vol.Required = vol.Optional
vol.Schema = lambda schema: schema

with patch.dict(sys.modules, {
    "gira_options_test": package, "gira_options_test.client": client,
    "homeassistant": ha, "homeassistant.config_entries": entries,
    "homeassistant.const": const, "homeassistant.core": core,
    "homeassistant.helpers": helpers, "homeassistant.helpers.selector": selector,
    "voluptuous": vol,
}):
    c = importlib.import_module("gira_options_test.config_flow")


class OptionsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.flow = c.GiraOptionsFlow()
        self.flow.config_entry = types.SimpleNamespace(options={
            "keep_connected": True, "read_display": True,
            "read_favorite_probe": True, "experimental_sonos": True,
            "sonos_favorites_entity": "sensor.example_favorites",
            "sonos_player_entity": "media_player.example_sonos",
        })

    async def test_grouped_options(self):
        result = await self.flow.async_step_init()
        self.assertEqual(result["menu_options"], ["general", "sonos", "advanced"])

    async def test_general_preserves_sonos_and_diagnostics(self):
        result = await self.flow.async_step_general({"keep_connected": False, "read_display": True})
        self.assertEqual(result["data"]["sonos_player_entity"], "media_player.example_sonos")
        self.assertTrue(result["data"]["read_favorite_probe"])
        self.assertFalse(result["data"]["keep_connected"])
        self.assertNotIn("experimental_sonos", result["data"])

    async def test_unlink_sonos_preserves_general_options(self):
        result = await self.flow.async_step_sonos({})
        self.assertNotIn("sonos_player_entity", result["data"])
        self.assertNotIn("sonos_favorites_entity", result["data"])
        self.assertTrue(result["data"]["keep_connected"])

    async def test_reject_incomplete_sonos_link(self):
        result = await self.flow.async_step_sonos({"sonos_favorites_entity": "sensor.example_favorites"})
        self.assertEqual(result["errors"]["base"], "link_both")

    async def test_diagnostics_preserves_sonos_link(self):
        result = await self.flow.async_step_advanced({"read_favorite_probe": False})
        self.assertFalse(result["data"]["read_favorite_probe"])
        self.assertEqual(result["data"]["sonos_favorites_entity"], "sensor.example_favorites")
