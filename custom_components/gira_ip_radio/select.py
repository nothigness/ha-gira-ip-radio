"""Explicit mode switch, never used automatically by another control."""

from homeassistant.components.select import SelectEntity
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, EntityCategory
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event
from .const import CONF_SONOS_FAVORITES, CONF_SONOS_PLAYER, MODE_RADIO, MODE_SONOS
from .favorites import favorites_from_items, match_favorite
from .entity import GiraEntity
from .protocol import Action


async def async_setup_entry(hass, entry, async_add_entities):
    entities = [GiraMode(entry.runtime_data)]
    sensor_id = entry.options.get(CONF_SONOS_FAVORITES)
    player_id = entry.options.get(CONF_SONOS_PLAYER)
    if sensor_id and player_id:
        entities.append(GiraSonosFavorite(entry.runtime_data, sensor_id, player_id))
    async_add_entities(entities)


class GiraMode(GiraEntity, SelectEntity):
    _attr_translation_key = "operating_mode"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = [MODE_RADIO, MODE_SONOS]
    _attr_icon = "mdi:radio-tower"

    def __init__(self, coordinator):
        super().__init__(coordinator, "operating_mode")

    @property
    def current_option(self):
        return MODE_RADIO if self.coordinator.data.mode == 0 else MODE_SONOS

    async def async_select_option(self, option: str):
        if option not in self._attr_options:
            raise ValueError("Unknown operating mode")
        await self.coordinator.async_control(Action.MODE, 0 if option == MODE_RADIO else 1)


class GiraSonosFavorite(GiraEntity, SelectEntity):
    """Select a Sonos favorite by stable HA ID; no guessed BLE writes."""

    _attr_translation_key = "sonos_favorite"
    _attr_icon = "mdi:playlist-music"

    def __init__(self, coordinator, sensor_id: str, player_id: str):
        super().__init__(coordinator, "sonos_favorite")
        self._sensor_id = sensor_id
        self._player_id = player_id

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_track_state_change_event(
            self.hass, [self._sensor_id, self._player_id], self._external_changed
        ))

    @callback
    def _external_changed(self, event):
        self.async_write_ha_state()

    def _favorites(self):
        sensor = self.hass.states.get(self._sensor_id)
        if sensor is None or sensor.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return ()
        return favorites_from_items(sensor.attributes.get("items"))

    def _match(self, favorites):
        player = self.hass.states.get(self._player_id)
        if player is None or player.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None, None
        attrs = player.attributes
        match = match_favorite(favorites, [
            attrs.get("media_content_id"),
            attrs.get("media_playlist"),
            attrs.get("source"),
        ])
        if match is not None:
            return match, "sonos_player"
        # A text match from the BLE probe is only a candidate, not an
        # established numerical Gira slot or proof of its internal order.
        probe = self.coordinator.data.favorite_probe
        if probe is not None and (match := match_favorite(favorites, [probe.text_7f])):
            return match, "ble_text_candidate"
        return None, None

    @property
    def options(self):
        return [f.option for f in self._favorites()]

    @property
    def current_option(self):
        if not self.available:
            return None
        match, _ = self._match(self._favorites())
        return match.option if match else None

    @property
    def available(self):
        if not super().available or not self.coordinator.data:
            return False
        state = self.coordinator.data
        player = self.hass.states.get(self._player_id)
        return bool(
            state.mode == 1 and state.power and self.controls_enabled
            and self._favorites() and player is not None
            and player.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE)
        )

    @property
    def extra_state_attributes(self):
        if not self.available:
            return {}
        favorites = self._favorites()
        match, source = self._match(favorites)
        return {
            "favorite_item_id": match.item_id if match else None,
            "match_source": source,
            "position_in_ha_list": favorites.index(match) + 1 if match else None,
            "favorite_count": len(favorites),
        }

    async def async_select_option(self, option: str):
        if not self.available:
            raise HomeAssistantError("Switch the Gira radio on in Sonos mode first")
        selected = next((f for f in self._favorites() if f.option == option), None)
        if selected is None:
            raise HomeAssistantError("Sonos favorite is no longer available")
        await self.hass.services.async_call(
            "media_player", "play_media",
            {
                "entity_id": self._player_id,
                "media_content_type": "favorite_item_id",
                "media_content_id": selected.item_id,
            },
            blocking=True,
        )
        # No optimistic option: Sonos entity state changes drive readback.
