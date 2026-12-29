# Gira IP Radio für Home Assistant

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=nothigness&repository=ha-gira-ip-radio&category=integration)

Lokale Steuerung des **Gira Unterputz-Radio IP (Serie 2320)** über Bluetooth LE. Unterstützt sowohl WLAN-Radio als auch Sonos-Steuerung. Die Verbindung erfolgt über den Bluetooth-Adapter von Home Assistant oder einen aktiven ESPHome-Bluetooth-Proxy.

[English](README.md) · [Änderungen](CHANGELOG.md) · [Fehler melden](https://github.com/nothigness/ha-gira-ip-radio/issues)

## Installation

1. In HACS das Repository `https://github.com/nothigness/ha-gira-ip-radio` als benutzerdefiniertes Repository der Kategorie **Integration** hinzufügen.
2. **Gira IP Radio** herunterladen und Home Assistant neu starten.
3. Unter Einstellungen → Geräte & Dienste → Integration hinzufügen nach **Gira IP Radio** suchen.
4. Die Bluetooth-MAC-Adresse eingeben und die Gira-App schließen. Bei Bedarf Kopplungsmodus am Gerät aktivieren und BLE-Kopplung anfordern.

Voraussetzung ist Home Assistant 2026.12.0 oder neuer. Getestet wurde ein Unterputzradio der Serie 2320 mit Firmware 1.1.902 über einen ESPHome-Proxy.

## Bedienung

Ein/Aus, Lautstärke 0–30, Senderwechsel im WLAN-Modus, Titelwechsel im Sonos-Modus und Anzeigetexte werden in einem Gerät zusammengefasst. Der Betriebsmodus befindet sich unter **Konfiguration**. Der zusätzliche Power-Schalter und Vor-/Zurück-Tasten sind bewusst unabhängig von der Media-Player-Oberfläche vorhanden.

Unter **Konfigurieren** sind die Optionen in drei Bereiche aufgeteilt:

- **Allgemein:** schnelle Bedienung durch BLE-Verbindungswiederverwendung und Sender-/Titelinformationen.
- **Sonos-Favoriten:** optional den Favoriten-Sensor und den passenden Sonos-Lautsprecher auswählen. Dann erscheint eine Auswahlentität für die Favoriten.
- **Erweiterte Diagnose:** optionale, ausschließlich lesende Analyse der noch nicht entschlüsselten BLE-Favoriten-Eigenschaften.

Die BLE-Verbindung bleibt bei eingeschaltetem Radio standardmäßig bestehen und wird beim Ausschalten freigegeben. Zum Zugriff durch die Gira-App kann diese Funktion vorübergehend deaktiviert werden.

Die Sonos-Favoritenauswahl nutzt den nativen Sonos-Player. Die interne Favoritenposition des Gira ist nicht entschlüsselt; direktes Setzen über Sonos synchronisiert sie möglicherweise nicht. Die physische Taste 1/2 navigiert durch die Favoriten, die Titel-Taste durch die Wiedergabeliste.

## Upgrade bestehender Testversionen

Die bestehende Integration nicht löschen. Dateien mit HACS oder manuell aktualisieren und Home Assistant neu starten. Die Entitäts-IDs und gespeicherten Sonos-Verknüpfungen bleiben erhalten.

Dies ist eine unabhängige Integration. Keine Verbindung zu Gira oder Sonos. [MIT-Lizenz](LICENSE).
