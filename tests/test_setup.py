"""Regression tests for the actual entry setup and its client options."""

import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

base = Path(__file__).resolve().parents[1] / "custom_components/gira_ip_radio"
package_name = "gira_setup_test"
spec = importlib.util.spec_from_file_location(
    package_name, base / "__init__.py", submodule_search_locations=[str(base)]
)
integration = importlib.util.module_from_spec(spec)

ha = types.ModuleType("homeassistant")
entries = types.ModuleType("homeassistant.config_entries")
entries.ConfigEntry = object
const = types.ModuleType("homeassistant.const")
const.CONF_ADDRESS = "address"
const.Platform = types.SimpleNamespace(MEDIA_PLAYER="media_player", SELECT="select",
                                      NUMBER="number", BUTTON="button", SWITCH="switch")
core = types.ModuleType("homeassistant.core")
core.HomeAssistant = object

client_module = types.ModuleType(f"{package_name}.client")
client_module.GiraClient = Mock()
coordinator_module = types.ModuleType(f"{package_name}.coordinator")
coordinator_module.GiraCoordinator = Mock()

with patch.dict(sys.modules, {
    package_name: integration,
    "homeassistant": ha,
    "homeassistant.config_entries": entries,
    "homeassistant.const": const,
    "homeassistant.core": core,
    f"{package_name}.client": client_module,
    f"{package_name}.coordinator": coordinator_module,
}):
    spec.loader.exec_module(integration)


class SetupTests(unittest.IsolatedAsyncioTestCase):
    async def test_sonos_enabled_for_new_and_existing_entries(self):
        for options in ({}, {"experimental_sonos": False}, {"experimental_sonos": True}):
            with self.subTest(options=options):
                entry = types.SimpleNamespace(data={"address": "02:00:00:00:00:01"}, options=options)
                hass = types.SimpleNamespace(config_entries=types.SimpleNamespace(
                    async_forward_entry_setups=AsyncMock()
                ))
                client = Mock()
                coordinator = Mock(async_config_entry_first_refresh=AsyncMock())
                with patch.object(integration, "GiraClient", return_value=client) as factory, \
                     patch.object(integration, "GiraCoordinator", return_value=coordinator):
                    self.assertTrue(await integration.async_setup_entry(hass, entry))
                    self.assertIs(factory.call_args.kwargs["allow_sonos"], True)
                    self.assertIs(factory.call_args.kwargs["keep_connected"], True)
                    self.assertIs(entry.runtime_data, coordinator)
                    coordinator.async_config_entry_first_refresh.assert_awaited_once()
                    hass.config_entries.async_forward_entry_setups.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
