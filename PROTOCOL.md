# Observed BLE protocol

This document describes only capture-derived, locally observed behavior. It is not a manufacturer specification.

- Service UUID: `9769f147-f77a-43ae-8c35-09f0c5245308`
- Write characteristic (with response): `97696341-f77a-43ae-8c35-09f0c5245308`
- Read/notify characteristic: `9769c769-f77a-43ae-8c35-09f0c5245308`
- Manufacturer ID: 1412 / 0x0584 (not sufficient for unambiguous discovery)

| Object | Property | Meaning |
|---|---|---|
| 0804 | FF | Power (0/1) |
| 0804 | 79 | Operating mode (WLAN=0, Sonos=1) |
| 0805 | FF | Raw volume (0–30) |
| 0806 | FF | Previous=0, next=1 |
| 0806 | 7C / 7D / 7E | Display strings, read-only |
| 0806 | 7B / 7F | Diagnostic properties, meaning unconfirmed |

One-byte reads: `FC OO OO 01 PP 10 01`; response: `FB OO OO 01 PP 10 01 VV`.
Writes: `F6 OO OO 01 PP 10 01 VV`; acknowledgment: `F5 OO OO 01 PP 10 01`.

Text properties: `FC OO OO 01 PP 10 00` requests a two-byte length, including the terminal NUL. For subsequent chunks, the high nibble is a byte count (at most 13, as observed) and the last byte is a one-based offset. Responses with malformed lengths, headers or terminators are rejected.

F7 notifications indicate property changes, not necessarily their new values. The client always reads actual state, serializes requests, and does not retry uncertain writes. The BLE favorites properties are read-only probes; no unverified writes are implemented.

No device-specific captures, addresses, user data or credentials are included in this repository.
