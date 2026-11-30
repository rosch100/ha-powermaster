# PowerMaster+ für Home Assistant

Lesende Sensoren für USV-Geräte von PowerWalker, die über **PowerMaster+ Local** verwaltet werden.
Die Integration meldet sich wie die Weboberfläche am lokalen PowerMaster+-Dienst an und liest den USV-Status alle 60 Sekunden.

> Englische Version: [README.md](README.md)

## Sensoren

Die Namen orientieren sich an der Home-Assistant-Integration NUT, wenn es dort einen entsprechenden Wert gibt.

| Sensor | Einheit |
|---|---|
| Status | Text |
| Eingangsspannung / Eingangsfrequenz / Eingangsstatus | V / Hz / Text |
| Ausgangsspannung / Ausgangsfrequenz / Ausgangsstatus / Last | V / Hz / Text / % |
| Batteriestand / Batteriespannung / Batterielaufzeit / Batteriestatus | % / V / s / Text |
| Nominale Ausgangsspannung, Obere / Untere Spannungsgrenze (Transfer), Frequenzmodus | V / V / Text |
| Schwelle für niedrige Batterie / Batterietestintervall | % / s |
| Batteriedatum / Nächster Batteriewechsel | Text |
| Verbrauchte Energie | kWh |
| CO2-Emission / Letztes Ereignis / Anzahl Warnungen | kg / Text / Anzahl |
| Laufzeit-Schätzung / Datum und Ergebnis der Kalibrierung | s / Text |

Diagnosesensoren (Konfiguration, Batteriedaten, Kalibrierung, CO2, letztes Ereignis und Warnungen) sind standardmäßig deaktiviert. Bei Bedarf in den Entitätseinstellungen aktivieren.

Die Geräteseite zeigt die festen USV-Daten: Modell (`500R`), Nennleistung und Hardwareversion.

Nicht enthalten: Änderung der USV-Einstellungen. Die Integration liest sie nur.

## Einrichtung

1. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **PowerMaster+**.
2. Gib den Host (zum Beispiel `192.168.254.3`), den Port (`3052`) und ein Administratorkonto von PowerMaster+ ein.

Schlägt die Anmeldung später fehl (zum Beispiel nach einer Passwortänderung), fragt Home Assistant nach dem neuen Passwort. Port, Benutzername und Passwort lassen sich später über **Neu konfigurieren** am Eintrag ändern.

Eine bestehende YAML-Konfiguration (`sensor: platform: powermaster`) wird automatisch in die Oberfläche übernommen. Entferne danach den YAML-Block.

## Voraussetzungen

- Home Assistant 2026.1.0 oder neuer
- PowerMaster+ Local ist von Home Assistant aus erreichbar (Standardport `3052`)
- Ein PowerMaster+-Benutzerkonto (das Konto `admin` funktioniert; die Weboberfläche bietet keinen separaten Lesebenutzer)

## Installation

1. Dieses Repository in HACS als benutzerdefiniertes Repository hinzufügen (Kategorie: Integration).
2. **PowerMaster+** installieren und Home Assistant neu starten.
3. Die Integration unter **Einstellungen → Geräte & Dienste** einrichten, wie unter [Einrichtung](#einrichtung) beschrieben.

## Sicherheitshinweise

- Das Passwort wird im Konfigurationseintrag von Home Assistant gespeichert, wie bei anderen Integrationen. Es wird nie protokolliert.
- PowerMaster+ bietet kein Konto nur zum Lesen. Verwende ein starkes Passwort und nutze es nicht mehrfach.
- Die Verbindung läuft im lokalen Netz über HTTP, so wie PowerMaster+ es bereitstellt.

## Einschränkungen

- Nur Sensoren, keine Steuerbefehle.
- Das Anmeldeverfahren ist aus der Weboberfläche von PowerMaster+ abgeleitet und kann sich mit einem Update von PowerMaster+ ändern.

## Unterstützte Geräte

- **Unterstützt:** USV von PowerWalker, die über PowerMaster+ Local verwaltet wird und über den Webdienst erreichbar ist (Standardport `3052`).
- **Getestet:** PowerWalker 500R (Hardware 1.0.2) mit PowerMaster+ 1.2.3.
- **Nicht getestet:** andere PowerWalker-Modelle und andere PowerMaster+-Versionen.
- **Nicht unterstützt:** USV anderer Hersteller. Dafür die Home-Assistant-Integration [NUT](https://www.home-assistant.io/integrations/nut/) verwenden.

## Anwendungsfälle

- Eingangsnetz und Batteriezustand der USV auf einem Dashboard anzeigen.
- Eine Benachrichtigung erhalten, wenn die USV auf Batteriebetrieb umschaltet oder der Batteriestand niedrig ist.
- Energieverbrauch und CO2-Emission der USV erfassen.
- Batterie-Testintervall und Ergebnis der Kalibrierung im Blick behalten.

## Automationsbeispiele

Benachrichtigung bei einem Netzausfall (der Eingangsstatus ist nicht `Normal`):

```yaml
alias: "PowerMaster: Netzausfall"
triggers:
  - trigger: template
    value_template: >-
      {{ states('sensor.powermaster_500r_input_state')
         not in ['Normal', 'unavailable', 'unknown'] }}
actions:
  - action: notify.send_message
    target:
      entity_id: notify.mein_geraet
    data:
      message: "USV-Eingangsstatus: {{ states('sensor.powermaster_500r_input_state') }}"
```

Benachrichtigung bei niedrigem Batteriestand (ohne Batterie ist der Sensor nicht verfügbar):

```yaml
alias: "PowerMaster: Batterie niedrig"
triggers:
  - trigger: numeric_state
    entity_id: sensor.powermaster_500r_battery_charge
    below: 25
actions:
  - action: notify.send_message
    target:
      entity_id: notify.mein_geraet
    data:
      message: "USV-Batteriestand liegt unter 25 Prozent."
```

Ersetze `notify.mein_geraet` durch dein eigenes Benachrichtigungsziel. Die Entity-IDs verwenden den Gerätenamen `PowerMaster 500R`.

## Fehlersuche

| Symptom | Ursache und Abhilfe |
|---|---|
| Der Eintrag zeigt *Anmeldung fehlgeschlagen* oder fordert eine erneute Anmeldung an | Das Passwort der USV wurde geändert. Gib im Dialog zur erneuten Anmeldung das aktuelle Passwort ein oder nutze **Neu konfigurieren** am Eintrag. |
| *Verbindung nicht möglich* | Prüfe Host und Port (`3052`). Öffne `http://<Host>:3052/local/` im Browser vom Home-Assistant-Rechner aus. |
| Batterie-Entitäten sind *nicht verfügbar* | Die USV meldet *Not Present*: Es ist keine Batterie erkannt. Die Batteriewerte sind erst verfügbar, wenn eine Batterie erkannt wird. |
| Diagnosesensoren fehlen | Diagnosesensoren sind standardmäßig deaktiviert. Aktiviere sie in den Entitätseinstellungen. |
| Ein YAML-Hinweis unter Reparaturen | Entferne den Block `platform: powermaster` aus `configuration.yaml`. |

Für eine Fehlermeldung die Diagnosedaten des Eintrags herunterladen (**Einstellungen → Geräte & Dienste → PowerMaster+ → Diagnosedaten herunterladen**). Zugangsdaten und persönliche Angaben sind geschwärzt.

## Entfernen

1. **Einstellungen → Geräte & Dienste** öffnen und **PowerMaster+** auswählen.
2. Das Drei-Punkte-Menü des Eintrags öffnen und **Löschen** wählen.

Home Assistant entfernt das Gerät und seine Entitäten. Das PowerMaster+-Gerät selbst wird nicht verändert.

## Lizenz

Apache License 2.0, siehe [LICENSE](LICENSE).
