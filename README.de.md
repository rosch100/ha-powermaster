# PowerMaster+ für Home Assistant

Lesende Sensoren für USV-Geräte von PowerWalker, die über **PowerMaster+ Local** verwaltet werden.
Die Integration meldet sich wie die Weboberfläche am lokalen PowerMaster+-Dienst an und liest den USV-Status alle 60 Sekunden.

> Englische Version: [README.md](README.md)

## Sensoren

| Sensor | Einheit |
|---|---|
| Eingangsspannung / -frequenz / -status | V / Hz / Text |
| Ausgangsspannung / -frequenz / -last / -status | V / Hz / % / Text |
| Batteriekapazität / -spannung / -laufzeit / -status | % / V / s / Text |
| USV-Status (Text) | |
| Datum des letzten Batteriewechsels, nächster Batteriewechsel (Text) | |
| Ausgangsspannung (Sollwert), Grenzen der Netzspannung, Frequenzmodus | V / Text |
| Schwelle für niedrige Batterie / Batterietestintervall | % / s |
| Verbrauchte Energie / CO2-Emission | kWh / kg |
| Letztes Ereignis, Anzahl Warnungen | Text / Anzahl |
| Laufzeit-Schätzung, Datum und Ergebnis der Kalibrierung | s / Text |

Konfigurations-, Wartungs-, Energie- und Warnsensoren sind Diagnose-Entitäten.

Die Geräteseite zeigt die festen USV-Daten: Modell (`500R`), Nennleistung und Hardwareversion.

Nicht enthalten: Änderung der USV-Einstellungen. Die Integration liest sie nur.

## Einrichtung

1. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **PowerMaster+**.
2. Gib den Host (zum Beispiel `192.168.254.3`), den Port (`3052`) und ein Administratorkonto von PowerMaster+ ein.

Schlägt die Anmeldung später fehl (zum Beispiel nach einer Passwortänderung), fragt Home Assistant nach dem neuen Passwort.

Eine bestehende YAML-Konfiguration (`sensor: platform: powermaster`) wird automatisch in die Oberfläche übernommen. Entferne danach den YAML-Block.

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
