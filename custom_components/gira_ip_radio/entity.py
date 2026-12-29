"""Common device identity for all radio entities."""

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GiraCoordinator


class GiraEntity(CoordinatorEntity[GiraCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: GiraCoordinator, suffix: str):
        super().__init__(coordinator)
        address = coordinator.client.address
        self._attr_unique_id = f"{address}_{suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            manufacturer="Gira",
            model="Unterputz-Radio IP (2320)",
            name="Gira IP Radio",
        )


    @property
    def controls_enabled(self) -> bool:
        """Controls are verified in WLAN and Sonos; Sonos can be disabled."""
        data = self.coordinator.data
        return data is not None and (data.mode == 0 or self.coordinator.client.allow_sonos)
