# PowerMaster+ für Home Assistant

Lesende Sensoren für USV-Geräte von PowerWalker, die über **PowerMaster+ Local** verwaltet werden.
Die Integration meldet sich wie die Weboberfläche am lokalen PowerMaster+-Dienst an und liest den USV-Status alle 60 Sekunden.

> Englische Version: [README.md](README.md)

## Sensoren

| Sensor | Einheit |
|---|---|
| Eingangsspannung / -frequenz | V / Hz |
| Ausgangsspannung / -frequenz | V / Hz |
| Ausgangslast | % |
| Batteriekapazität / -spannung | % / V |
| Batterielaufzeit | s |
| Batteriestatus (Text) | |
| USV-Status (Text) | |

## Voraussetzungen

- Home Assistant 2026.1.0 oder neuer
- PowerMaster+ Local ist von Home Assistant aus erreichbar (Standardport `3052`)
- Ein PowerMaster+-Benutzerkonto (das Konto `admin` funktioniert; die Weboberfläche bietet keinen separaten Lesebenutzer)

## Installation

1. Dieses Repository in HACS als benutzerdefiniertes Repository hinzufügen (Kategorie: Integration).
2. **PowerMaster+** installieren und Home Assistant neu starten.
3. Die Plattform in `configuration.yaml` eintragen. Die Zugangsdaten stehen in `secrets.yaml`:

```yaml
sensor:
  - platform: powermaster
    host: !secret powermaster_host
    port: !secret powermaster_port
    username: !secret powermaster_username
    password: !secret powermaster_password
```

```yaml
# secrets.yaml
powermaster_host: 192.168.1.10
powermaster_port: 3052
powermaster_username: admin
powermaster_password: "bitte-aendern"
```

## Sicherheitshinweise

- Die Integration speichert nichts außerhalb von `secrets.yaml`. Passwörter werden nicht protokolliert.
- PowerMaster+ bietet kein Konto nur zum Lesen. Verwende ein starkes Passwort und nutze es nicht mehrfach.
- Die Verbindung läuft im lokalen Netz über HTTP, so wie PowerMaster+ es bereitstellt.

## Einschränkungen

- Nur Sensoren, keine Steuerbefehle.
- Das Anmeldeverfahren ist aus der Weboberfläche von PowerMaster+ abgeleitet und kann sich mit einem Update von PowerMaster+ ändern.

## Lizenz

Apache License 2.0, siehe [LICENSE](LICENSE).
