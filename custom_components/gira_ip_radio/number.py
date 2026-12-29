"""Control the physical 0–30 step scale confirmed by the user."""

from homeassistant.components.number import NumberEntity, NumberMode
from .entity import GiraEntity
from .protocol import Action, MAX_VOLUME, MIN_VOLUME


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([GiraRawVolume(entry.runtime_data)])


class GiraRawVolume(GiraEntity, NumberEntity):
    _attr_translation_key = "raw_volume"
    _attr_native_min_value = MIN_VOLUME
    _attr_native_max_value = MAX_VOLUME
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:volume-medium"

    def __init__(self, coordinator):
        super().__init__(coordinator, "raw_volume")

    @property
    def available(self):
        return super().available and self.controls_enabled

    @property
    def native_value(self):
        volume = self.coordinator.data.volume
        return volume if MIN_VOLUME <= volume <= MAX_VOLUME else None

    async def async_set_native_value(self, value: float):
        if not float(value).is_integer():
            raise ValueError("Volume must be a whole step")
        await self.coordinator.async_control(Action.VOLUME, int(value))
