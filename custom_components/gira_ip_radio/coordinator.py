"""Poll actual radio state and refresh after acknowledged controls."""

from datetime import timedelta
from dataclasses import replace
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import GiraClient, RadioError
from .const import DOMAIN
from .protocol import Action, RadioState

_LOGGER = logging.getLogger(__name__)


class GiraCoordinator(DataUpdateCoordinator[RadioState]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: GiraClient):
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(seconds=60), always_update=False)
        self.client = client

    def _set_poll_interval(self, state: RadioState) -> None:
        # Check physical power-off promptly while GATT is held open.
        # When off, poll less frequently and disconnect after each poll.
        self.update_interval = timedelta(
            seconds=10 if self.client.keep_connected and state.power else 60
        )

    async def _async_update_data(self) -> RadioState:
        try:
            state = await self.client.read_state(include_display=True)
            self._set_poll_interval(state)
            return state
        except RadioError as exc:
            raise UpdateFailed(str(exc)) from exc

    async def async_control(self, action: Action, value: int) -> None:
        try:
            state = await self.client.control(action, value)
        except (RadioError, ValueError) as exc:
            raise HomeAssistantError(str(exc)) from exc
        previous = self.data
        # A volume change cannot change the selected station. Preserve
        # the last text across volume controls; don't show stale track text
        # after a transport or mode change, or after power-off.
        if (previous is not None and state.power and previous.power
                and state.mode == previous.mode
                and action in (Action.VOLUME, Action.VOLUME_STEP)):
            state = replace(state, display=previous.display, favorite_probe=previous.favorite_probe)
        self._set_poll_interval(state)
        self.async_set_updated_data(state)
