"""Small, capture-derived subset of the Gira BLE protocol.

This module implements capture-derived properties. The user verified the
radio has volume steps 0–30; the BLE encoding is inferred from steps 5–9.
Sonos transport commands were also confirmed on the user's actual radio.
"""

from dataclasses import dataclass
from enum import Enum
import asyncio
import logging
from collections.abc import Awaitable, Callable

READ = 0xFC
READ_REPLY = 0xFB
WRITE = 0xF6
WRITE_REPLY = 0xF5
CHANGE = 0xF7
RADIO = 0x0804
VOLUME = 0x0805
MEDIA = 0x0806
PID_CONTROL = 0xFF
PID_MODE = 0x79
MIN_VOLUME = 0
MAX_VOLUME = 30

_LOGGER = logging.getLogger(__name__)


class ProtocolError(Exception):
    """The device returned an invalid or unexpected response."""


class Action(Enum):
    POWER = "power"
    VOLUME = "volume"
    VOLUME_STEP = "volume_step"
    STATION = "station"
    MODE = "mode"


@dataclass(frozen=True)
class Property:
    object_id: int
    property_id: int

    def header(self, message_type: int) -> bytes:
        return bytes([message_type]) + self.object_id.to_bytes(2, "big") + bytes(
            [1, self.property_id, 0x10, 1]
        )

    def read(self) -> bytes:
        return self.header(READ)

    def write(self, value: int) -> bytes:
        if type(value) is not int or not 0 <= value <= 255:
            raise ValueError("Invalid one-byte value")
        return self.header(WRITE) + bytes([value])

    def parse_read(self, response: bytes) -> int:
        if len(response) != 8 or response[:7] != self.header(READ_REPLY):
            raise ProtocolError("Invalid or truncated read response")
        return response[7]


POWER = Property(RADIO, PID_CONTROL)
OPERATING_MODE = Property(RADIO, PID_MODE)
VOLUME_LEVEL = Property(VOLUME, PID_CONTROL)
STATION_STEP = Property(MEDIA, PID_CONTROL)
DISPLAY_LINE_1 = Property(MEDIA, 0x7C)
DISPLAY_LINE_2 = Property(MEDIA, 0x7D)
STATION_NAME = Property(MEDIA, 0x7E)
FAVORITE_7B = Property(MEDIA, 0x7B)
FAVORITE_7F = Property(MEDIA, 0x7F)


@dataclass(frozen=True)
class DisplayText:
    line_1: str = ""
    line_2: str = ""
    station: str = ""


@dataclass(frozen=True)
class FavoriteProbe:
    """Capture-confirmed readable properties; their semantics are unknown."""

    raw_7b: int
    text_7f: str
    text_7e: str


@dataclass(frozen=True)
class RadioState:
    power: bool
    volume: int
    mode: int
    display: DisplayText | None = None
    favorite_probe: FavoriteProbe | None = None

    @classmethod
    def from_values(cls, power: int, volume: int, mode: int):
        if power not in (0, 1) or mode not in (0, 1):
            raise ProtocolError("Unexpected power or mode value")
        if not 0 <= volume <= 255:
            raise ProtocolError("Invalid volume value")
        return cls(bool(power), volume, mode)


def command_for(
    action: Action, value: int, state: RadioState, *, allow_sonos: bool = True,
) -> tuple[Property, int] | None:
    """Plan an explicit write from the freshly read state.

    Sonos transport is supported but can be disabled in integration options.
    Returning None is an idempotent no-op, not an optimistic state change.
    """
    if type(value) is not int:
        raise ValueError("Expected an integer")
    if action is Action.MODE:
        if value not in (0, 1):
            raise ValueError("Unsupported operating mode")
        return None if value == state.mode else (OPERATING_MODE, value)
    if state.mode != 0 and not allow_sonos:
        raise ValueError("Sonos BLE controls are disabled in integration options.")
    if action is Action.POWER:
        if value not in (0, 1):
            raise ValueError("Invalid power value")
        return None if bool(value) == state.power else (POWER, value)
    if action is Action.STATION:
        if value not in (0, 1):
            raise ValueError("Invalid station direction")
        if not state.power:
            raise ValueError("Switch on the radio before changing stations")
        return STATION_STEP, value
    if action is Action.VOLUME_STEP:
        if value not in (-1, 1):
            raise ValueError("Invalid volume step")
        if not MIN_VOLUME <= state.volume <= MAX_VOLUME:
            raise ValueError("Unexpected raw volume outside 0–30")
        value = min(MAX_VOLUME, max(MIN_VOLUME, state.volume + value))
    elif action is not Action.VOLUME:
        raise ValueError("Unknown control action")
    if not MIN_VOLUME <= value <= MAX_VOLUME:
        raise ValueError(f"Volume must be within {MIN_VOLUME}–{MAX_VOLUME}")
    return None if state.volume == value else (VOLUME_LEVEL, value)


class CommandSession:
    """Serialize write-to-characteristic / notify-response exchanges."""

    def __init__(self, write: Callable[[bytes], Awaitable[None]], timeout: float = 6.0):
        self._write = write
        self._timeout = timeout
        self._loop = asyncio.get_running_loop()
        self._pending: asyncio.Future[bytes] | None = None
        self._expected: bytes | None = None
        self._expected_size = 0
        self._lock = asyncio.Lock()

    def on_notification(self, _sender, data: bytearray) -> None:
        self._loop.call_soon_threadsafe(self._feed, bytes(data))

    def _feed(self, packet: bytes) -> None:
        _LOGGER.debug("Gira notification: %s", packet.hex(" "))
        future = self._pending
        expected = self._expected
        if not future or future.done() or expected is None:
            return
        # F7 change notifications are not read responses. Never interpret
        # their final byte as a value. Match both type and property header.
        if len(packet) == self._expected_size and packet[:7] == expected:
            future.set_result(packet)

    async def _exchange(self, request: bytes, expected: bytes, payload_size: int = 0) -> bytes:
        async with self._lock:
            future = self._loop.create_future()
            self._pending = future
            self._expected = expected
            self._expected_size = len(expected) + payload_size
            try:
                async with asyncio.timeout(self._timeout):
                    await self._write(request)
                    return await future
            finally:
                self._pending = None
                self._expected = None
                self._expected_size = 0
                if not future.done():
                    future.cancel()

    async def read(self, prop: Property) -> int:
        reply = await self._exchange(prop.read(), prop.header(READ_REPLY), payload_size=1)
        return prop.parse_read(reply)

    async def read_text(self, prop: Property) -> str:
        # Capture: 10 00 reads a two-byte length (including NUL).
        # The high nibble of byte 5 is the byte count; byte 6 is the
        # one-based offset. Keep each chunk <=13 bytes as in the app.
        prefix = prop.header(READ)[:5]
        reply_prefix = prop.header(READ_REPLY)[:5]
        size = await self._exchange(prefix + b"\x10\x00", reply_prefix + b"\x10\x00", 2)
        length = int.from_bytes(size[7:], "big")
        if length == 0:
            return ""
        if length > 255:
            raise ProtocolError("Display string exceeds supported offset")
        data = bytearray()
        for start in range(0, length, 13):
            count = min(13, length - start)
            selector = bytes([count << 4, start + 1])
            chunk = await self._exchange(prefix + selector, reply_prefix + selector, count)
            data.extend(chunk[7:])
        if not data.endswith(b"\x00") or 0 in data[:-1]:
            raise ProtocolError("Display text changed or was not NUL terminated")
        return data[:-1].decode("utf-8", errors="replace")

    async def read_display(self, mode: int) -> DisplayText:
        return DisplayText(
            line_1=await self.read_text(DISPLAY_LINE_1),
            line_2=await self.read_text(DISPLAY_LINE_2),
            station=await self.read_text(STATION_NAME) if mode == 0 else "",
        )

    async def read_favorite_probe(self) -> FavoriteProbe:
        return FavoriteProbe(
            raw_7b=await self.read(FAVORITE_7B),
            text_7f=await self.read_text(FAVORITE_7F),
            text_7e=await self.read_text(STATION_NAME),
        )

    async def write(self, prop: Property, value: int) -> None:
        await self._exchange(prop.write(value), prop.header(WRITE_REPLY))

    async def read_state(self) -> RadioState:
        mode = await self.read(OPERATING_MODE)
        power = await self.read(POWER)
        volume = await self.read(VOLUME_LEVEL)
        return RadioState.from_values(power, volume, mode)
