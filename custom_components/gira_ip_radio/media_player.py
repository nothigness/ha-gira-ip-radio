"""Known radio transport controls in WLAN and Sonos modes."""

from homeassistant.components.media_player import MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState
from .entity import GiraEntity
from .protocol import Action, MAX_VOLUME, MIN_VOLUME


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([GiraMediaPlayer(entry.runtime_data)])


class GiraMediaPlayer(GiraEntity, MediaPlayerEntity):
    _attr_name = None
    _attr_icon = "mdi:radio"

    def __init__(self, coordinator):
        super().__init__(coordinator, "media_player")

    @property
    def state(self):
        return MediaPlayerState.ON if self.coordinator.data.power else MediaPlayerState.OFF

    @property
    def supported_features(self):
        if not self.controls_enabled:
            return MediaPlayerEntityFeature(0)
        return (MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
                | MediaPlayerEntityFeature.NEXT_TRACK | MediaPlayerEntityFeature.PREVIOUS_TRACK
                | MediaPlayerEntityFeature.VOLUME_STEP | MediaPlayerEntityFeature.VOLUME_SET)

    @property
    def volume_level(self):
        if not self.controls_enabled:
            return None
        volume = self.coordinator.data.volume
        return volume / MAX_VOLUME if MIN_VOLUME <= volume <= MAX_VOLUME else None

    async def async_set_volume_level(self, volume: float):
        if not 0 <= volume <= 1:
            raise ValueError("Volume must be between 0 and 1")
        await self.coordinator.async_control(Action.VOLUME, round(volume * MAX_VOLUME))

    @property
    def media_title(self):
        display = self.coordinator.data.display
        if display is None:
            return None
        return display.line_2 or display.line_1 or display.station or None

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        attrs = {"raw_volume_step": data.volume,
                 "operating_mode": "wlan_radio" if data.mode == 0 else "sonos"}
        if data.display is not None:
            attrs.update(display_line_1=data.display.line_1,
                         display_line_2=data.display.line_2,
                         station_name=data.display.station or None)
        if data.favorite_probe is not None:
            attrs.update(sonos_ble_7b=data.favorite_probe.raw_7b,
                         sonos_ble_7f=data.favorite_probe.text_7f,
                         sonos_ble_7e=data.favorite_probe.text_7e)
        return attrs

    async def async_turn_on(self):
        await self.coordinator.async_control(Action.POWER, 1)

    async def async_turn_off(self):
        await self.coordinator.async_control(Action.POWER, 0)

    async def async_media_next_track(self):
        await self.coordinator.async_control(Action.STATION, 1)

    async def async_media_previous_track(self):
        await self.coordinator.async_control(Action.STATION, 0)

    async def async_volume_up(self):
        await self.coordinator.async_control(Action.VOLUME_STEP, 1)

    async def async_volume_down(self):
        await self.coordinator.async_control(Action.VOLUME_STEP, -1)
