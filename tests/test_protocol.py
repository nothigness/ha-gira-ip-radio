"""Capture-derived offline tests; no BLE hardware or Home Assistant needed."""

import importlib.util
from pathlib import Path
import sys
import unittest
import asyncio

path = Path(__file__).resolve().parents[1] / "custom_components/gira_ip_radio/protocol.py"
spec = importlib.util.spec_from_file_location("gira_protocol", path)
p = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = p
spec.loader.exec_module(p)


class ProtocolTests(unittest.TestCase):
    def test_exact_captured_write_packets(self):
        captures = [
            (p.POWER, 0, "f6080401ff100100"),
            (p.POWER, 1, "f6080401ff100101"),
            (p.VOLUME_LEVEL, 5, "f6080501ff100105"),
            (p.VOLUME_LEVEL, 6, "f6080501ff100106"),
            (p.VOLUME_LEVEL, 7, "f6080501ff100107"),
            (p.VOLUME_LEVEL, 8, "f6080501ff100108"),
            (p.VOLUME_LEVEL, 9, "f6080501ff100109"),
            (p.STATION_STEP, 1, "f6080601ff100101"),
            (p.STATION_STEP, 0, "f6080601ff100100"),
            (p.OPERATING_MODE, 0, "f608040179100100"),
            (p.OPERATING_MODE, 1, "f608040179100101"),
        ]
        for prop, value, expected in captures:
            with self.subTest(expected=expected):
                self.assertEqual(prop.write(value).hex(), expected)

    def test_exact_read_and_value(self):
        self.assertEqual(p.POWER.read().hex(), "fc080401ff1001")
        self.assertEqual(p.POWER.parse_read(bytes.fromhex("fb080401ff100101")), 1)
        self.assertEqual(p.POWER.parse_read(bytes.fromhex("fb080401ff100100")), 0)
        self.assertEqual(p.OPERATING_MODE.parse_read(bytes.fromhex("fb08040179100101")), 1)
        self.assertEqual(p.VOLUME_LEVEL.parse_read(bytes.fromhex("fb080501ff100105")), 5)

    def test_wrong_property_and_change_not_value(self):
        for data in ("fb080501ff100105", "f7080401fc4001080401ff", "fb080401ff1001", "fb080401ff10010100"):
            with self.subTest(data=data), self.assertRaises(p.ProtocolError):
                p.POWER.parse_read(bytes.fromhex(data))

    def test_mode_guard(self):
        sonos = p.RadioState(True, 5, 1)
        for action, value in ((p.Action.POWER, 0), (p.Action.STATION, 1), (p.Action.VOLUME, 7), (p.Action.VOLUME_STEP, 1)):
            with self.subTest(action=action), self.assertRaises(ValueError):
                p.command_for(action, value, sonos, allow_sonos=False)
        self.assertEqual(p.command_for(p.Action.MODE, 0, sonos), (p.OPERATING_MODE, 0))

    def test_volume_range_and_boundary_steps(self):
        state = p.RadioState(True, 5, 0)
        for value in (0, 4, 10, 30):
            with self.subTest(value=value):
                self.assertEqual(p.command_for(p.Action.VOLUME, value, state), (p.VOLUME_LEVEL, value))
        for value in (-1, 31, 255):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.command_for(p.Action.VOLUME, value, state)
        self.assertEqual(p.command_for(p.Action.VOLUME_STEP, 1, state), (p.VOLUME_LEVEL, 6))
        self.assertEqual(p.command_for(p.Action.VOLUME_STEP, -1, state), (p.VOLUME_LEVEL, 4))
        self.assertIsNone(p.command_for(p.Action.VOLUME, 5, state))
        self.assertIsNone(p.command_for(p.Action.VOLUME_STEP, -1, p.RadioState(True, 0, 0)))
        self.assertIsNone(p.command_for(p.Action.VOLUME_STEP, 1, p.RadioState(True, 30, 0)))
        with self.assertRaises(ValueError):
            p.command_for(p.Action.VOLUME_STEP, 1, p.RadioState(True, 255, 0))

    def test_sonos_opt_in_reuses_known_commands(self):
        sonos = p.RadioState(True, 5, 1)
        for action, value, prop, data in (
            (p.Action.POWER, 0, p.POWER, 0),
            (p.Action.STATION, 1, p.STATION_STEP, 1),
            (p.Action.STATION, 0, p.STATION_STEP, 0),
            (p.Action.VOLUME, 15, p.VOLUME_LEVEL, 15),
            (p.Action.VOLUME_STEP, 1, p.VOLUME_LEVEL, 6),
        ):
            with self.subTest(action=action, value=value):
                self.assertEqual(p.command_for(action, value, sonos, allow_sonos=True), (prop, data))
        self.assertEqual(p.command_for(p.Action.POWER, 1, p.RadioState(False, 5, 1),
                                       allow_sonos=True), (p.POWER, 1))
        with self.assertRaises(ValueError):
            p.command_for(p.Action.VOLUME, 31, sonos, allow_sonos=True)

    def test_power_noop_and_station_guard(self):
        state = p.RadioState(False, 5, 0)
        self.assertIsNone(p.command_for(p.Action.POWER, 0, state))
        self.assertEqual(p.command_for(p.Action.POWER, 1, state), (p.POWER, 1))
        with self.assertRaises(ValueError):
            p.command_for(p.Action.STATION, 1, state)

    def test_invalid_state(self):
        with self.assertRaises(p.ProtocolError):
            p.RadioState.from_values(2, 5, 0)
        with self.assertRaises(p.ProtocolError):
            p.RadioState.from_values(1, 5, 2)


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_only_probe_and_unrelated_packets(self):
        seen = []
        values = {p.OPERATING_MODE.read(): 1, p.POWER.read(): 0, p.VOLUME_LEVEL.read(): 5}
        async def send(payload):
            seen.append(payload)
            # Exact F7 notification from the HCI capture, then wrong property,
            # then a matching reply. The earlier messages must be ignored.
            session.on_notification(None, bytearray.fromhex("f7080401fc4001080401ff"))
            session.on_notification(None, bytearray.fromhex("fb000001ff100199"))
            session.on_notification(None, bytearray([p.READ_REPLY]) + payload[1:] + bytes([values[payload]]))
        session = p.CommandSession(send)
        self.assertEqual(await session.read_state(), p.RadioState(False, 5, 1))
        self.assertEqual(seen, [p.OPERATING_MODE.read(), p.POWER.read(), p.VOLUME_LEVEL.read()])
        self.assertTrue(all(x[0] == p.READ for x in seen))

    async def test_text_read_length_and_chunking(self):
        requests = []
        # Synthetic text crossing two 13-byte boundaries; multibyte
        # characters are decoded only after concatenating the chunks.
        value = "Beispielradio – Testtitel".encode() + b"\x00"
        async def send(payload):
            requests.append(payload)
            count, offset = payload[5] >> 4, payload[6]
            content = len(value).to_bytes(2, "big") if offset == 0 else value[offset - 1:offset - 1 + count]
            # Change indications must not satisfy the read.
            session.on_notification(None, bytearray.fromhex("f7080401fc40010806017d"))
            session.on_notification(None, bytearray([p.READ_REPLY]) + payload[1:] + content)
        session = p.CommandSession(send)
        self.assertEqual(await session.read_text(p.DISPLAY_LINE_2), "Beispielradio – Testtitel")
        self.assertEqual(requests[0].hex(), "fc0806017d1000")
        self.assertEqual(requests[1].hex(), "fc0806017dd001")
        self.assertEqual(requests[2][6], 14)
        self.assertTrue(all(x[0] == p.READ for x in requests))

    async def test_empty_display_string(self):
        async def send(payload):
            data = b"\x00\x01" if payload[6] == 0 else b"\x00"
            session.on_notification(None, bytearray([p.READ_REPLY]) + payload[1:] + data)
        session = p.CommandSession(send)
        self.assertEqual(await session.read_text(p.DISPLAY_LINE_1), "")

    async def test_excessive_text_length_rejected(self):
        async def send(payload):
            session.on_notification(None, bytearray([p.READ_REPLY]) + payload[1:] + b"\x01\x00")
        session = p.CommandSession(send)
        with self.assertRaises(p.ProtocolError):
            await session.read_text(p.STATION_NAME)

    async def test_missing_terminator_rejected(self):
        async def send(payload):
            data = b"\x00\x01" if payload[6] == 0 else b"A"
            session.on_notification(None, bytearray([p.READ_REPLY]) + payload[1:] + data)
        session = p.CommandSession(send)
        with self.assertRaises(p.ProtocolError):
            await session.read_text(p.DISPLAY_LINE_1)

    async def test_ack_is_required(self):
        writes = []
        async def send(payload):
            writes.append(payload)
            session.on_notification(None, bytearray.fromhex("f7080401fc4001080401fb"))
            session.on_notification(None, bytearray.fromhex("f5080401ff1001"))
        session = p.CommandSession(send)
        await session.write(p.POWER, 1)
        self.assertEqual(writes, [bytes.fromhex("f6080401ff100101")])

    async def test_lost_ack_times_out_without_replaying(self):
        writes = []
        async def send(payload):
            writes.append(payload)
            session.on_notification(None, bytearray.fromhex("f5080401791001"))
        session = p.CommandSession(send, timeout=0.02)
        with self.assertRaises(TimeoutError):
            await session.write(p.STATION_STEP, 1)
        self.assertEqual(len(writes), 1)

    async def test_single_session_serializes(self):
        seen = []
        async def send(payload):
            seen.append(payload)
            await asyncio.sleep(.005)
            session.on_notification(None, bytearray([p.READ_REPLY]) + payload[1:] + bytes([1]))
        session = p.CommandSession(send)
        self.assertEqual(await asyncio.gather(session.read(p.POWER), session.read(p.OPERATING_MODE)), [1,1])
        self.assertEqual(seen, [p.POWER.read(), p.OPERATING_MODE.read()])


if __name__ == "__main__":
    unittest.main()
