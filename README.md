# Gira IP Radio for Home Assistant

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=nothigness&repository=ha-gira-ip-radio&category=integration)
[![Validation](https://github.com/nothigness/ha-gira-ip-radio/actions/workflows/validate.yml/badge.svg)](https://github.com/nothigness/ha-gira-ip-radio/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Local control of the **Gira flush-mounted IP radio (Unterputz-Radio IP, 2320 series)** via Bluetooth Low Energy, using Home Assistant's Bluetooth integration and optionally an ESPHome Bluetooth proxy.

[Deutsche Anleitung](README.de.md) · [Changelog](CHANGELOG.md) · [Issues](https://github.com/nothigness/ha-gira-ip-radio/issues)

## Features

| Feature | WLAN radio | Sonos control |
|---|---|---|
| Power on/off | Yes | Yes |
| Volume (31 steps, 0–30) | Yes | Yes |
| Previous/next | Station | Track in the current selection |
| Station/track display | Yes | Yes |
| Operating mode | Yes | Yes |
| Sonos favorites | — | Optional native Sonos link |

The radio is controlled **locally over BLE**, without a Gira cloud account. The integration keeps a BLE connection while the radio is on by default and releases it after power-off. A new connection can take several seconds; subsequent controls are faster.

This is an independently developed integration based on observed device behavior, not an official Gira or Sonos product.

## Requirements

- Home Assistant **2026.12.0 or newer** (tested with 2026.12.x).
- A Gira IP radio, 2320 series, initially tested on firmware 1.1.902.
- HA Bluetooth with a connectable Bluetooth adapter or an ESPHome Bluetooth proxy with active connections enabled.
- For optional Sonos favorites only: the native Sonos integration, its enabled favorites sensor, and the Sonos speaker controlled by Gira.

No YAML changes are needed for an existing active Bluetooth proxy. The radio must already be configured for its normal operation in the Gira app.

## Installation with HACS

1. Open HACS and add this repository as a **custom repository** with the category **Integration**: `https://github.com/nothigness/ha-gira-ip-radio`. The button above can open this repository in HACS.
2. Download **Gira IP Radio** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Gira IP Radio**.
4. Enter the Bluetooth MAC address of the radio. This is not its Wi-Fi MAC or IP address.
5. Close the Gira app during setup. If authentication is required, put the radio in pairing mode and enable **Request BLE pairing**.

Setup validates the connection, GATT service and device state without sending control commands.

### Manual installation

Copy `custom_components/gira_ip_radio` to `/config/custom_components/gira_ip_radio`, restart Home Assistant, then add the integration as above.

### Upgrade from development versions

Replace the existing files or install the repository through HACS, then restart Home Assistant. Do not remove the existing config entry or re-pair unnecessarily. The integration domain and entity unique IDs remain unchanged. Existing general settings and Sonos entity links are preserved; the former experimental Sonos toggle is retired.

## Controls

One device groups the following entities:

- **Media player:** transport and normalized volume (0–100%), station or track display.
- **Power:** explicit on/off switch.
- **Volume (0–30):** discrete physical volume level.
- **Previous / Next:** stations in WLAN mode, tracks in Sonos mode.
- **Operating mode:** WLAN radio or Sonos control, under the device's configuration.
- **Sonos favorite:** optional selector for the linked Sonos integration.

Previous/next is available while the radio is on. The media player reports whether the Gira controller is on; it does not claim that streaming audio is playing solely from its power state.

## Settings

Open **Settings → Devices & services → Gira IP Radio → Configure**.

| Section | Option | Default |
|---|---|---|
| General | Fast controls — keep the BLE connection while on | On |
| General | Show station and track information | On |
| Sonos favorites | Favorites sensor and Sonos speaker | Not linked |
| Advanced diagnostics | Read BLE favorite properties | Off |

A continuous active BLE connection consumes a connection slot and may prevent the Gira app from connecting. Turn off fast controls, turn off the radio, or disable the integration temporarily if you need the Gira app.

The integration polls at 10-second intervals while the powered-on session is kept open, otherwise at 60-second intervals. Optional text/diagnostic reads are bounded and are not added to the control command path.

### Sonos favorites

Enable the native Sonos favorites sensor if needed. Choose the correct sensor (often `sensor.sonos_favorites`) and speaker (a Sonos `media_player` entity) in the options. The new selector reads favorites from the sensor and plays the selected favorite through the native Sonos integration using its stable favorite ID.

The current option is matched from actual Sonos ID, playlist or source. Unknown or ambiguous matches remain unknown. The reported position in the HA list is **not** a confirmed Gira favorite index.

The physical Gira keys 1 and 2 navigate through Sonos favorites, whereas the next-track key moves through the current selection. The matching proprietary BLE favorite write and internal position have not been decoded. The optional selector directly controls the Sonos speaker and may not synchronize the Gira's internal favorite cursor.

## Connection troubleshooting

- Verify the radio is seen as connectable in **Settings → Devices & services → Bluetooth**.
- Move the active proxy closer and ensure a connection slot is free.
- Close other apps connected to the radio; request pairing if required.
- If the Gira app cannot connect, release the connection as described above.
- Enable debug logging from the integration menu and share only relevant, redacted logs when reporting issues. Remove real MAC addresses, device names, favorite names and unrelated information.

To remove the integration, delete its entry in Home Assistant and uninstall it through HACS (or remove only its custom component folder), then restart.

## Status and limitations

The core controls, both operating modes, display text and the Sonos favorites link were successfully tested with one 2320 radio through an ESPHome Bluetooth proxy. Other firmware versions and adapters may behave differently. The public release reorganizes configuration and preserves existing entity identities; it is validated by offline tests and repository checks rather than a full hardware test matrix.

Development: run `python -m unittest discover -s tests -v`. The tests use synthetic BLE responses and mock services, and require no live radio. For wire-level details, see [PROTOCOL.md](PROTOCOL.md).

Licensed under [MIT](LICENSE). Gira and Sonos are trademarks of their respective owners; this project is not affiliated with either company.
