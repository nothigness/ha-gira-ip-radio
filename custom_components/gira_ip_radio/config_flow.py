"""Manual MAC address setup with read-only protocol validation."""

import logging
import re
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers import selector

from .client import GiraClient, RadioError, WrongDeviceError
from .const import CONF_EXPERIMENTAL_SONOS, CONF_KEEP_CONNECTED, CONF_PAIR, CONF_READ_DISPLAY, CONF_READ_FAVORITE_PROBE, CONF_SONOS_FAVORITES, CONF_SONOS_PLAYER, DOMAIN

_LOGGER = logging.getLogger(__name__)


def normalize_address(address: str) -> str:
    clean = re.sub(r"[:-]", "", address.strip()).upper()
    if not re.fullmatch(r"[0-9A-F]{12}", clean):
        raise ValueError("Invalid Bluetooth MAC address")
    return ":".join(clean[i:i+2] for i in range(0, 12, 2))


class GiraConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return GiraOptionsFlow()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                address = normalize_address(user_input[CONF_ADDRESS])
            except ValueError:
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                try:
                    client = GiraClient(self.hass, address, user_input.get(CONF_PAIR, False))
                    await client.read_state()
                except WrongDeviceError:
                    errors["base"] = "wrong_device"
                except RadioError as exc:
                    _LOGGER.warning("Read-only setup probe failed: %s", exc)
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(
                        title="Gira IP Radio",
                        data={CONF_ADDRESS: address, CONF_PAIR: user_input.get(CONF_PAIR, False)},
                    )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_ADDRESS, default=(user_input or {}).get(CONF_ADDRESS, "")): str,
                vol.Optional(CONF_PAIR, default=(user_input or {}).get(CONF_PAIR, False)): bool,
            }),
            errors=errors,
        )


class GiraOptionsFlow(config_entries.OptionsFlowWithReload):
    """Separate everyday settings from optional Sonos and diagnostics."""

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(
            step_id="init", menu_options=["general", "sonos", "advanced"]
        )

    def _save(self, values, *, remove=()):
        options = dict(self.config_entry.options)
        for key in (*remove, CONF_EXPERIMENTAL_SONOS):
            options.pop(key, None)
        options.update(values)
        return self.async_create_entry(title="", data=options)

    async def async_step_general(self, user_input=None):
        if user_input is not None:
            return self._save(user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="general",
            data_schema=vol.Schema({
                vol.Optional(
                    CONF_KEEP_CONNECTED, default=options.get(CONF_KEEP_CONNECTED, True)
                ): bool,
                vol.Optional(
                    CONF_READ_DISPLAY, default=options.get(CONF_READ_DISPLAY, True)
                ): bool,
            }),
        )

    async def async_step_sonos(self, user_input=None):
        errors = {}
        if user_input is not None:
            sensor = user_input.get(CONF_SONOS_FAVORITES)
            player = user_input.get(CONF_SONOS_PLAYER)
            if bool(sensor) != bool(player):
                errors["base"] = "link_both"
            else:
                values = {
                    key: value for key, value in (
                        (CONF_SONOS_FAVORITES, sensor), (CONF_SONOS_PLAYER, player)
                    ) if value
                }
                return self._save(values, remove=(CONF_SONOS_FAVORITES, CONF_SONOS_PLAYER))
        options = user_input if user_input is not None else self.config_entry.options
        favorite_sensor = vol.Optional(
            CONF_SONOS_FAVORITES,
            description={"suggested_value": options[CONF_SONOS_FAVORITES]}
            if options.get(CONF_SONOS_FAVORITES) else {},
        )
        sonos_player = vol.Optional(
            CONF_SONOS_PLAYER,
            description={"suggested_value": options[CONF_SONOS_PLAYER]}
            if options.get(CONF_SONOS_PLAYER) else {},
        )
        return self.async_show_form(
            step_id="sonos",
            data_schema=vol.Schema({
                favorite_sensor: selector.EntitySelector(
                    {"filter": [{"domain": "sensor", "integration": "sonos"}]}
                ),
                sonos_player: selector.EntitySelector(
                    {"filter": [{"domain": "media_player", "integration": "sonos"}]}
                ),
            }),
            errors=errors,
        )

    async def async_step_advanced(self, user_input=None):
        if user_input is not None:
            return self._save(user_input)
        return self.async_show_form(
            step_id="advanced",
            data_schema=vol.Schema({
                vol.Optional(
                    CONF_READ_FAVORITE_PROBE,
                    default=self.config_entry.options.get(CONF_READ_FAVORITE_PROBE, False),
                ): bool,
            }),
        )
