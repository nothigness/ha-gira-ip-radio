# Changelog

## 1.0.1

- Fix a regression in the entry setup that incorrectly disabled the verified BLE controls in Sonos mode, including power-on from standby.
- Add regression tests for entry setup and reconnecting from standby in Sonos mode.

## 1.0.0

First public HACS-ready release.

- Local Bluetooth LE power control, volume and station/track navigation.
- WLAN radio and Sonos operating modes.
- Fast connection reuse while the radio is on.
- Station and track display text.
- Optional Sonos favorites selector using the native Sonos integration.
- Separate General, Sonos favorites and Advanced diagnostics options.
- Preserve unique IDs and existing configured links from development versions.
- English and German translations, integration icon, MIT license, validation workflows and offline tests.

Direct Gira BLE favorite selection and the internal favorite cursor remain undecoded. The optional selector targets the linked Sonos speaker; its selection may not synchronize the Gira's internal cursor.
