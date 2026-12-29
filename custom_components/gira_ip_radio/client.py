"""Connect through HA's selected BLE adapter; keep GATT open while powered on."""

import asyncio
from dataclasses import replace
from contextlib import asynccontextmanager, suppress
import logging
from time import monotonic

from bleak import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from .const import NOTIFY_UUID, SERVICE_UUID, WRITE_UUID
from .protocol import Action, CommandSession, ProtocolError, RadioState, command_for

_LOGGER = logging.getLogger(__name__)


class RadioError(Exception):
    """Radio connection or protocol operation failed."""


class WrongDeviceError(RadioError):
    """Connected device does not expose the expected Gira interface."""


class GiraClient:
    def __init__(
        self, hass: HomeAssistant, address: str, pair: bool = False,
        keep_connected: bool = False,
        allow_sonos: bool = True,
        read_display: bool = False,
        read_favorite_probe: bool = False,
    ):
        self.hass = hass
        self.address = address
        self.pair = pair
        self.keep_connected = keep_connected
        self.allow_sonos = allow_sonos
        self.read_display = read_display
        self.read_favorite_probe = read_favorite_probe
        self._favorite_retry_at = 0.0
        self._display_retry_at = 0.0
        self._lock = asyncio.Lock()
        self._client = None
        self._command_session = None
        self._closed = False
        self._radio_power = False

    async def _disconnect(self) -> None:
        # Forget the session before disconnecting; late notifications cannot
        # accidentally satisfy a request made on the next connection.
        client, self._client = self._client, None
        self._command_session = None
        self._radio_power = False
        if client is not None and client.is_connected:
            with suppress(BleakError, OSError, TimeoutError):
                async with asyncio.timeout(8):
                    await client.disconnect()

    async def async_close(self) -> None:
        """Release the active proxy slot when the config entry is unloaded."""
        async with self._lock:
            self._closed = True
            await self._disconnect()

    async def _connect(self) -> CommandSession:
        if (self._client is not None and self._client.is_connected
                and self._command_session is not None):
            _LOGGER.debug("Reusing active Gira BLE connection")
            return self._command_session
        await self._disconnect()
        start = monotonic()
        device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if device is None:
            raise RadioError(f"No connectable adapter currently sees {self.address}")
        client = self._client = await establish_connection(
            BleakClientWithServiceCache, device, "Gira IP Radio",
            pair=self.pair, max_attempts=2, timeout=15,
        )
        _LOGGER.debug("Gira BLE connected after %.2f s", monotonic() - start)
        service = client.services.get_service(SERVICE_UUID)
        write_char = service.get_characteristic(WRITE_UUID) if service else None
        notify_char = service.get_characteristic(NOTIFY_UUID) if service else None
        if (write_char is None or notify_char is None
                or "write" not in write_char.properties
                or "notify" not in notify_char.properties):
            raise WrongDeviceError("Expected Gira service and write/notify characteristics not found")

        async def write(payload: bytes) -> None:
            _LOGGER.debug("Gira request: %s", payload.hex(" "))
            await client.write_gatt_char(write_char, payload, response=True)

        session = CommandSession(write)
        await client.start_notify(notify_char, session.on_notification)
        self._command_session = session
        _LOGGER.debug("Gira BLE session ready after %.2f s", monotonic() - start)
        return session

    @asynccontextmanager
    async def _session(self):
        async with self._lock:
            if self._closed:
                raise RadioError("Gira BLE client is closed")
            try:
                yield await self._connect()
            except (BleakError, OSError, TimeoutError, NotImplementedError, ProtocolError) as exc:
                await self._disconnect()
                raise RadioError(f"BLE operation failed for {self.address}: {exc}") from exc
            except ValueError:
                # A rejected control (e.g. Sonos mode) is not a BLE fault.
                raise
            except BaseException:
                await self._disconnect()
                raise
            finally:
                # In on-demand mode the Gira app and other proxy clients can
                # use the slot when the confirmed power state is off. Errors
                # still force a fresh session on the next operation.
                if not self.keep_connected or not self._radio_power:
                    await self._disconnect()

    async def read_state(self, *, include_display: bool = False) -> RadioState:
        async with self._session() as session:
            state = await session.read_state()
            self._radio_power = state.power
            if (include_display and self.read_display and state.power
                    and monotonic() >= self._display_retry_at):
                try:
                    async with asyncio.timeout(2.0):
                        display = await session.read_display(state.mode)
                    state = replace(state, display=display)
                    _LOGGER.debug("Gira display: %r", display)
                except (TimeoutError, ProtocolError) as exc:
                    # Optional text reads have distinct response headers.
                    # Preserve the working control link and back off so
                    # unsupported metadata cannot continually slow controls.
                    self._display_retry_at = monotonic() + 60
                    _LOGGER.debug("Gira display unavailable; retry in 60 s: %s", exc)
                except (BleakError, OSError, NotImplementedError):
                    # An actual link failure invalidates the session, not
                    # the core values successfully read immediately before.
                    self._display_retry_at = monotonic() + 60
                    await self._disconnect()
            if (include_display and self.read_favorite_probe and state.power
                    and state.mode == 1 and self._client is not None
                    and monotonic() >= self._favorite_retry_at):
                try:
                    async with asyncio.timeout(1.5):
                        probe = await session.read_favorite_probe()
                    state = replace(state, favorite_probe=probe)
                    _LOGGER.debug("Gira Sonos favorite probe: %r", probe)
                except (TimeoutError, ProtocolError) as exc:
                    self._favorite_retry_at = monotonic() + 60
                    _LOGGER.debug("Gira favorite probe unavailable; retry in 60 s: %s", exc)
                except (BleakError, OSError, NotImplementedError):
                    self._favorite_retry_at = monotonic() + 60
                    await self._disconnect()
            return state

    async def control(self, action: Action, value: int) -> RadioState:
        start = monotonic()
        async with self._session() as session:
            ready = monotonic()
            current = await session.read_state()
            self._radio_power = current.power
            checked = monotonic()
            command = command_for(action, value, current, allow_sonos=self.allow_sonos)
            if command is None:
                return current
            prop, payload = command
            # Never replay a write automatically after an uncertain ACK.
            await session.write(prop, payload)
            ack = monotonic()
            # Allow the transition to settle, then obtain actual state.
            await asyncio.sleep(0.7)
            state = await session.read_state()
            self._radio_power = state.power
            _LOGGER.debug(
                "Gira %s timings: lock/connect %.2f s, pre-read %.2f s, "
                "write/ACK %.2f s, post-read %.2f s (total %.2f s)",
                action.value, ready - start, checked - ready, ack - checked,
                monotonic() - ack, monotonic() - start,
            )
            return state
