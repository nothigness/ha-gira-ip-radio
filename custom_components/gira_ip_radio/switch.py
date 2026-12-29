"""Explicit power control independent of the media-player frontend."""

from homeassistant.components.switch import SwitchEntity

from .entity import GiraEntity
from .protocol import Action


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([GiraPowerSwitch(entry.runtime_data)])


class GiraPowerSwitch(GiraEntity, SwitchEntity):
    _attr_translation_key = "power"
    _attr_icon = "mdi:power"

    def __init__(self, coordinator):
        super().__init__(coordinator, "power")

    @property
    def available(self):
        return super().available and self.controls_enabled

    @property
    def is_on(self):
        return self.coordinator.data.power if self.coordinator.data is not None else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_control(Action.POWER, 1)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.async_control(Action.POWER, 0)
