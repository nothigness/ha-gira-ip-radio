"""Offline favorite matching and selection tests (no Home Assistant needed)."""

import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

base = Path(__file__).resolve().parents[1] / "custom_components/gira_ip_radio"
package = types.ModuleType("gira_fav_test")
package.__path__ = [str(base)]

class FakeGiraEntity:
    def __init__(self, coordinator, suffix):
        self.coordinator = coordinator
        self.hass = coordinator.hass
        self.available_base = True
        self.controls_enabled = True

    @property
    def available(self):
        return self.available_base

class FakeSelectEntity:
    pass

ha = types.ModuleType("homeassistant")
components = types.ModuleType("homeassistant.components")
select_module = types.ModuleType("homeassistant.components.select")
select_module.SelectEntity = FakeSelectEntity
const = types.ModuleType("homeassistant.const")
const.STATE_UNKNOWN = "unknown"
const.STATE_UNAVAILABLE = "unavailable"
const.EntityCategory = types.SimpleNamespace(CONFIG="config")
core = types.ModuleType("homeassistant.core")
core.callback = lambda f: f
exceptions = types.ModuleType("homeassistant.exceptions")
exceptions.HomeAssistantError = RuntimeError
helpers = types.ModuleType("homeassistant.helpers")
event = types.ModuleType("homeassistant.helpers.event")
event.async_track_state_change_event = lambda *a: lambda: None
entity = types.ModuleType("gira_fav_test.entity")
entity.GiraEntity = FakeGiraEntity

with patch.dict(sys.modules, {
    "gira_fav_test": package, "gira_fav_test.entity": entity,
    "homeassistant": ha, "homeassistant.components": components,
    "homeassistant.components.select": select_module, "homeassistant.const": const,
    "homeassistant.core": core, "homeassistant.exceptions": exceptions,
    "homeassistant.helpers": helpers, "homeassistant.helpers.event": event,
}):
    f = importlib.import_module("gira_fav_test.favorites")
    p = importlib.import_module("gira_fav_test.protocol")
    s = importlib.import_module("gira_fav_test.select")


class MatchTests(unittest.TestCase):
    def test_exact_name_or_id_only(self):
        favorites = f.favorites_from_items({"FV:2/17": "Playlist C", "FV:2/16": "Playlist A"})
        self.assertEqual(f.match_favorite(favorites, ["playlist a"]).item_id, "FV:2/16")
        self.assertEqual(f.match_favorite(favorites, ["FV:2/17"]).name, "Playlist C")
        self.assertIsNone(f.match_favorite(favorites, ["1", "Playlist", "Unknown"]))

    def test_duplicate_names_do_not_match_ambiguously(self):
        favorites = f.favorites_from_items({"FV:2/17": "Mix", "FV:2/16": "Mix"})
        self.assertIsNone(f.match_favorite(favorites, ["Mix"]))
        self.assertEqual(len({x.option for x in favorites}), 2)
        self.assertEqual(f.match_favorite(favorites, ["FV:2/16"]).item_id, "FV:2/16")

    def test_missing_and_invalid_items(self):
        self.assertEqual(f.favorites_from_items(None), ())
        self.assertEqual(f.favorites_from_items({"bad": "No", "FV:2/4": None}), ())


class FavoriteSelectTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.states = {
            "sensor.sonos_favorites": types.SimpleNamespace(
                state="2", attributes={"items": {"FV:2/17":"Playlist C", "FV:2/16":"Playlist A"}}),
            "media_player.example_sonos": types.SimpleNamespace(
                state="playing", attributes={"media_playlist": "Playlist A", "media_title":"individual song"}),
        }
        self.call = AsyncMock()
        self.coordinator = types.SimpleNamespace(
            data=p.RadioState(True, 7, 1),
            hass=types.SimpleNamespace(states=self.states,
                                        services=types.SimpleNamespace(async_call=self.call)),
        )
        self.select = s.GiraSonosFavorite(self.coordinator, "sensor.sonos_favorites", "media_player.example_sonos")

    async def test_exact_id_play_and_no_optimistic_state(self):
        self.assertEqual(self.select.current_option, "Playlist A")
        self.assertEqual(self.select.extra_state_attributes["position_in_ha_list"], 2)
        await self.select.async_select_option("Playlist C")
        self.call.assert_awaited_once_with(
            "media_player", "play_media",
            {"entity_id": "media_player.example_sonos", "media_content_type": "favorite_item_id",
             "media_content_id": "FV:2/17"}, blocking=True)
        self.assertEqual(self.select.current_option, "Playlist A")
        self.states["media_player.example_sonos"].attributes["media_playlist"] = "Playlist C"
        self.assertEqual(self.select.current_option, "Playlist C")

    async def test_no_guessing_from_track_title_or_position(self):
        self.states["media_player.example_sonos"].attributes = {"media_title": "Playlist C"}
        self.coordinator.data = p.RadioState(True, 7, 1, favorite_probe=p.FavoriteProbe(3, "2", ""))
        self.assertIsNone(self.select.current_option)

    async def test_ble_text_fallback_is_marked_candidate(self):
        self.states["media_player.example_sonos"].attributes = {}
        self.coordinator.data = p.RadioState(True, 7, 1, favorite_probe=p.FavoriteProbe(3, "Playlist C", ""))
        self.assertEqual(self.select.current_option, "Playlist C")
        self.assertEqual(self.select.extra_state_attributes["match_source"], "ble_text_candidate")

    async def test_no_command_when_off_or_unknown(self):
        self.coordinator.data = p.RadioState(False, 7, 1)
        with self.assertRaises(RuntimeError):
            await self.select.async_select_option("Playlist C")
        self.coordinator.data = p.RadioState(True, 7, 1)
        with self.assertRaises(RuntimeError):
            await self.select.async_select_option("Removed favorite")
        self.call.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
