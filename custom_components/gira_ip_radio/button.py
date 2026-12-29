"""Explicit station-step buttons, independent of the media-player UI."""

from homeassistant.components.button import ButtonEntity

from .entity import GiraEntity
from .protocol import Action


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        GiraStationButton(entry.runtime_data, previous=True),
        GiraStationButton(entry.runtime_data, previous=False),
    ])


class GiraStationButton(GiraEntity, ButtonEntity):
    def __init__(self, coordinator, previous: bool):
        key = "previous_station" if previous else "next_station"
        super().__init__(coordinator, key)
        self._attr_translation_key = key
        self._attr_icon = "mdi:skip-previous" if previous else "mdi:skip-next"
        self._direction = 0 if previous else 1

    @property
    def available(self):
        return (
            super().available
            and self.controls_enabled
            and self.coordinator.data.power
        )

    async def async_press(self):
        await self.coordinator.async_control(Action.STATION, self._direction)
