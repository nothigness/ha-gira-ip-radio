"""Offline GATT lifecycle tests with a simulated adapter and radio."""

import asyncio
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch, AsyncMock

# Isolate this package from the actual integration's HA-dependent __init__.
base = Path(__file__).resolve().parents[1] / "custom_components/gira_ip_radio"
package = types.ModuleType("gira_test")
package.__path__ = [str(base)]

class FakeBleakError(Exception):
    pass

bleak = types.ModuleType("bleak")
bleak.BleakError = FakeBleakError
retry = types.ModuleType("bleak_retry_connector")
retry.BleakClientWithServiceCache = object
retry.establish_connection = AsyncMock()
ha = types.ModuleType("homeassistant")
components = types.ModuleType("homeassistant.components")
bluetooth = types.ModuleType("homeassistant.components.bluetooth")
bluetooth.async_ble_device_from_address = lambda *a, **kw: object()
components.bluetooth = bluetooth
core = types.ModuleType("homeassistant.core")
core.HomeAssistant = object

with patch.dict(sys.modules, {
    "gira_test": package, "bleak": bleak, "bleak_retry_connector": retry,
    "homeassistant": ha, "homeassistant.components": components,
    "homeassistant.components.bluetooth": bluetooth, "homeassistant.core": core,
}):
    c = importlib.import_module("gira_test.client")
    p = importlib.import_module("gira_test.protocol")
    const = importlib.import_module("gira_test.const")


class FakeGatt:
    def __init__(self):
        self.is_connected = True
        self.services = self
        self.notify_count = 0
        self.disconnect_count = 0
        self.state = {p.OPERATING_MODE.read()[1:]: 0, p.POWER.read()[1:]: 1,
                      p.VOLUME_LEVEL.read()[1:]: 5, p.FAVORITE_7B.read()[1:]: 3}
        self.writes = []
        self.fail_next_write = False
        self.fail_display = False
        self.display = {prop.header(p.READ)[:5]: text.encode() + b"\x00" for prop, text in (
            (p.DISPLAY_LINE_1, ""), (p.DISPLAY_LINE_2, "Testtitel"), (p.STATION_NAME, "Testsender"),
            (p.FAVORITE_7F, "Favorit B"),
        )}

    def get_service(self, uuid):
        return self if uuid == const.SERVICE_UUID else None

    def get_characteristic(self, uuid):
        return types.SimpleNamespace(properties=["notify" if uuid == const.NOTIFY_UUID else "write"])

    async def start_notify(self, char, callback):
        self.notify_count += 1
        self.notify = callback

    async def write_gatt_char(self, char, payload, response):
        self.writes.append(payload)
        if payload[0] == p.READ:
            if payload[:5] in self.display:
                if self.fail_display:
                    raise TimeoutError("simulated optional text timeout")
                text = self.display[payload[:5]]
                count, offset = payload[5] >> 4, payload[6]
                data = len(text).to_bytes(2, "big") if offset == 0 else text[offset - 1:offset - 1 + count]
                result = bytes([p.READ_REPLY]) + payload[1:] + data
            else:
                result = bytes([p.READ_REPLY]) + payload[1:] + bytes([self.state[payload[1:]]])
        else:
            if self.fail_next_write:
                self.fail_next_write = False
                raise FakeBleakError("connection lost after write attempt")
            if payload[1:7] in self.state:
                self.state[payload[1:7]] = payload[7]
            result = bytes([p.WRITE_REPLY]) + payload[1:7]
        self.notify(None, bytearray(result))

    async def disconnect(self):
        self.disconnect_count += 1
        self.is_connected = False


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connections = []
        self.radio_power = 1
        self.radio_mode = 0
        async def connect(*args, **kwargs):
            gatt = FakeGatt()
            gatt.state[p.POWER.read()[1:]] = self.radio_power
            gatt.state[p.OPERATING_MODE.read()[1:]] = self.radio_mode
            self.connections.append(gatt)
            return gatt
        self.connect = patch.object(c, "establish_connection", side_effect=connect)
        self.establish = self.connect.start()
        self.addCleanup(self.connect.stop)

    def client(self, keep_connected, allow_sonos=False, read_display=False, read_favorite_probe=False):
        return c.GiraClient(object(), "02:00:00:00:00:01", pair=True,
                            keep_connected=keep_connected, allow_sonos=allow_sonos, read_display=read_display, read_favorite_probe=read_favorite_probe)

    async def test_on_demand_releases_between_operations(self):
        client = self.client(False)
        await client.read_state()
        await client.read_state()
        self.assertEqual(len(self.connections), 2)
        self.assertTrue(all(g.disconnect_count == 1 for g in self.connections))

    async def test_persistent_reuses_link_and_notifications_and_closes(self):
        client = self.client(True)
        await client.read_state()
        await client.control(p.Action.STATION, 1)
        await client.read_state()
        self.assertEqual(self.establish.await_count, 1)
        self.assertEqual(self.connections[0].notify_count, 1)
        self.assertEqual(self.connections[0].disconnect_count, 0)
        self.assertEqual(self.connections[0].writes.count(p.STATION_STEP.write(1)), 1)
        await client.async_close()
        self.assertEqual(self.connections[0].disconnect_count, 1)
        with self.assertRaises(c.RadioError):
            await client.read_state()

    async def test_power_on_holds_and_power_off_releases(self):
        self.radio_power = 0
        client = self.client(True)
        self.assertFalse((await client.read_state()).power)
        self.assertEqual(self.connections[0].disconnect_count, 1)
        self.assertTrue((await client.control(p.Action.POWER, 1)).power)
        self.assertEqual(len(self.connections), 2)
        self.assertEqual(self.connections[1].disconnect_count, 0)
        await client.control(p.Action.STATION, 1)
        self.assertEqual(len(self.connections), 2)
        self.assertFalse((await client.control(p.Action.POWER, 0)).power)
        self.assertEqual(self.connections[1].disconnect_count, 1)
        await client.async_close()

    async def test_sonos_power_on_reconnects_from_standby(self):
        self.radio_power = 0
        self.radio_mode = 1
        client = self.client(True, allow_sonos=True)
        self.assertFalse((await client.read_state()).power)
        self.assertEqual(self.connections[0].disconnect_count, 1)
        state = await client.control(p.Action.POWER, 1)
        self.assertTrue(state.power)
        self.assertEqual(state.mode, 1)
        self.assertEqual(len(self.connections), 2)
        self.assertIn(p.POWER.write(1), self.connections[1].writes)
        self.assertEqual(self.connections[1].disconnect_count, 0)
        self.assertFalse((await client.control(p.Action.POWER, 0)).power)
        self.assertEqual(self.connections[1].disconnect_count, 1)
        await client.async_close()

    async def test_physical_power_off_detected_on_poll(self):
        client = self.client(True)
        await client.read_state()
        self.connections[0].state[p.POWER.read()[1:]] = 0
        self.assertFalse((await client.read_state()).power)
        self.assertEqual(self.connections[0].disconnect_count, 1)
        await client.async_close()

    async def test_external_disconnect_reconnects(self):
        client = self.client(True)
        await client.read_state()
        self.connections[0].is_connected = False
        await client.read_state()
        self.assertEqual(len(self.connections), 2)
        await client.async_close()

    async def test_failed_write_not_replayed_session_released(self):
        client = self.client(True)
        await client.read_state()
        self.connections[0].fail_next_write = True
        with self.assertRaises(c.RadioError):
            await client.control(p.Action.STATION, 1)
        self.assertEqual(len(self.connections), 1)
        self.assertEqual(self.connections[0].writes.count(p.STATION_STEP.write(1)), 1)
        self.assertEqual(self.connections[0].disconnect_count, 1)
        await client.read_state()
        self.assertEqual(len(self.connections), 2)
        await client.async_close()

    async def test_rejected_command_leaves_connection_open(self):
        client = self.client(True)
        await client.read_state()
        self.connections[0].state[p.OPERATING_MODE.read()[1:]] = 1
        with self.assertRaises(ValueError):
            await client.control(p.Action.STATION, 1)
        self.assertEqual(len(self.connections), 1)
        self.assertEqual(self.connections[0].disconnect_count, 0)
        self.assertNotIn(p.STATION_STEP.write(1), self.connections[0].writes)
        await client.async_close()

    async def test_sonos_opt_in_sends_known_frames(self):
        client = self.client(True, allow_sonos=True)
        await client.read_state()
        gatt = self.connections[0]
        gatt.state[p.OPERATING_MODE.read()[1:]] = 1
        await client.control(p.Action.VOLUME, 15)
        await client.control(p.Action.STATION, 1)
        self.assertIn(p.VOLUME_LEVEL.write(15), gatt.writes)
        self.assertIn(p.STATION_STEP.write(1), gatt.writes)
        self.assertFalse((await client.control(p.Action.POWER, 0)).power)
        self.assertEqual(gatt.disconnect_count, 1)
        await client.async_close()

    async def test_optional_display_poll_and_not_on_control(self):
        client = self.client(True, read_display=True)
        state = await client.read_state(include_display=True)
        self.assertEqual(state.display, p.DisplayText("", "Testtitel", "Testsender"))
        gatt = self.connections[0]
        gatt.writes.clear()
        await client.control(p.Action.VOLUME, 7)
        self.assertFalse(any(x[:5] in gatt.display for x in gatt.writes))
        await client.async_close()

    async def test_display_timeout_preserves_core_and_connection(self):
        client = self.client(True, read_display=True)
        await client.read_state()
        gatt = self.connections[0]
        gatt.fail_display = True
        state = await client.read_state(include_display=True)
        self.assertTrue(state.power)
        self.assertIsNone(state.display)
        self.assertEqual(gatt.disconnect_count, 0)
        gatt.writes.clear()
        state = await client.read_state(include_display=True)
        self.assertFalse(any(x[:5] in gatt.display for x in gatt.writes))
        await client.async_close()

    async def test_no_display_read_when_off(self):
        self.radio_power = 0
        client = self.client(True, read_display=True)
        state = await client.read_state(include_display=True)
        self.assertIsNone(state.display)
        gatt = self.connections[0]
        self.assertFalse(any(x[:5] in gatt.display for x in gatt.writes))
        self.assertEqual(gatt.disconnect_count, 1)
        await client.async_close()

    async def test_favorite_probe_is_read_only_sonos_poll(self):
        client = self.client(True, allow_sonos=True, read_favorite_probe=True)
        await client.read_state()
        gatt = self.connections[0]
        gatt.state[p.OPERATING_MODE.read()[1:]] = 1
        gatt.writes.clear()
        state = await client.read_state(include_display=True)
        self.assertEqual(state.favorite_probe, p.FavoriteProbe(3, "Favorit B", "Testsender"))
        self.assertTrue(all(x[0] == p.READ for x in gatt.writes))
        self.assertIn(p.FAVORITE_7B.read(), gatt.writes)
        self.assertIn(bytes.fromhex("fc0806017f1000"), gatt.writes)
        gatt.writes.clear()
        await client.control(p.Action.STATION, 1)
        self.assertNotIn(p.FAVORITE_7B.read(), gatt.writes)
        self.assertNotIn(bytes.fromhex("fc0806017f1000"), gatt.writes)
        await client.async_close()

    async def test_probe_not_read_in_wlan(self):
        client = self.client(True, read_favorite_probe=True)
        state = await client.read_state(include_display=True)
        self.assertIsNone(state.favorite_probe)
        self.assertNotIn(p.FAVORITE_7B.read(), self.connections[0].writes)
        await client.async_close()

    async def test_concurrent_operations_share_one_connection(self):
        client = self.client(True)
        await asyncio.gather(client.read_state(), client.read_state())
        self.assertEqual(len(self.connections), 1)
        await client.async_close()


if __name__ == "__main__":
    unittest.main()
