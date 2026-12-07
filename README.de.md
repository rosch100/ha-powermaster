# PowerMaster+ für Home Assistant

Sensoren für USV-Geräte von PowerWalker, die über **PowerMaster+ Local** verwaltet werden, sowie eine optionale automatische Konfiguration der Herunterfahrzeit.
Die Integration meldet sich wie die Weboberfläche am lokalen PowerMaster+-Dienst an und liest den USV-Status alle 60 Sekunden.

> Englische Version: [README.md](README.md)

## Sensoren

Die Namen orientieren sich an der Home-Assistant-Integration NUT, wenn es dort einen entsprechenden Wert gibt. Die Entity-IDs setzen sich aus dem Gerätenamen und dem englischen Namen des Sensors zusammen, zum Beispiel `sensor.powermaster_500r_input_status_mains`.

Aktiv sind die Zustände von USV, Netz und Batterie, die Restlaufzeit, die Ausgangslast, der Energieverbrauch und die berechneten Herunterfahr-Werte. Frequenzen und die Ausgangsspannung sind deaktiviert. Die Werte mit „(Gerät)“ stehen in der Kategorie Diagnose, weil Home Assistant Sensoren nicht in der Kategorie Konfiguration zulässt.

| Sensor | Einheit | Kategorie | Standard |
|---|---|---|---|
| USV-Status | Text | – | aktiv |
| Eingangsspannung | V | – | aktiv |
| Eingangsstatus (Netz) | Text | – | aktiv |
| Ausgangslast | % | – | aktiv |
| Ausgangsstatus | Text | – | aktiv |
| Batterie-Ladung | % | – | aktiv |
| Restlaufzeit der Batterie | s | – | aktiv |
| Batteriezustand | Text | – | aktiv |
| Energieverbrauch gesamt | kWh | – | aktiv |
| Berechnete Herunterfahrzeit (Soll) | s | – | aktiv |
| Geschätzte Restlaufzeit bis schwache Batterie | s | – | aktiv |
| Eingangsfrequenz | Hz | – | deaktiviert |
| Ausgangsspannung | V | – | deaktiviert |
| Ausgangsfrequenz | Hz | – | deaktiviert |
| Batteriespannung | V | – | deaktiviert |
| Erforderliche Herunterfahrzeit (Gerät) | s | Diagnose | aktiv |
| Schwelle schwache Batterie (Gerät) | % | Diagnose | aktiv |
| Obere / Untere Umschaltschwelle (Gerät) | V | Diagnose | deaktiviert |
| Nominale Ausgangsspannung (Gerät) | V | Diagnose | deaktiviert |
| Frequenzmodus (Gerät) | Text | Diagnose | deaktiviert |
| Intervall des Batterie-Selbsttests (Gerät) | s | Diagnose | deaktiviert |
| Batterie gewechselt am / Nächster Batteriewechsel | Text | Diagnose | deaktiviert |
| CO2-Emissionen gesamt | kg | Diagnose | deaktiviert |
| Letztes Ereignis / Anzahl Warnungen | Text / Anzahl | Diagnose | deaktiviert |
| Kalibrierte Laufzeit | s | Diagnose | deaktiviert |
| Datum und Ergebnis der Kalibrierung | Text | Diagnose | deaktiviert |
| Angeschlossene / herunterfahr-geschützte Geräte | Anzahl | Diagnose | aktiv |
| Liste angeschlossener Geräte | Text | Diagnose | deaktiviert |
| Geplante / aktive geplante Herunterfahrvorgänge | Anzahl | Diagnose | aktiv |
| Nächstes geplantes Herunterfahren | Zeitstempel | Diagnose | aktiv |
| Nächste Wiedereinschaltung / Schedule-Liste | Zeitstempel / Text | Diagnose | deaktiviert |

Begriffe der Statuswerte:

- **USV-Status**: der Gesamtzustand der USV, wie das Gerät ihn meldet.
- **Eingangsstatus (Netz)**: der Zustand der Stromversorgung am Eingang der USV, also des Stromnetzes. Im Normalfall steht dort „Normal“. Jeder andere Wert zeigt eine Abweichung am Netz an.
- **Ausgangsstatus**: der Zustand des Ausgangs, an dem die angeschlossenen Geräte hängen.
- **Batteriezustand**: der Zustand der Batterie, wie das Gerät ihn meldet. Ohne eingebaute Batterie steht dort „Not Present“.
- **Kalibrierte Laufzeit**: die Laufzeit aus der letzten Kalibrierung. Sie ist eine Messung, keine Schätzung für den aktuellen Ladestand.

Die Geräteseite zeigt die festen USV-Daten: Modell (`500R`), Nennleistung und Hardwareversion.

Nicht enthalten: Änderung der USV-Einstellungen außer den zwei Herunterfahr-Einstellungen (siehe unten). Die übrigen Einstellungen liest die Integration nur.

## Einrichtung

1. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **PowerMaster+**.
2. Gib den Host (zum Beispiel `192.168.254.3`), den Port (`3052`), Benutzername und Passwort eines Administratorkontos von PowerMaster+ ein.

Schlägt die Anmeldung später fehl (zum Beispiel nach einer Passwortänderung), fragt Home Assistant nach dem neuen Passwort. Port, Benutzername und Passwort lassen sich später über **Neu konfigurieren** am Eintrag ändern.


## Voraussetzungen

- Home Assistant 2026.11.0 oder neuer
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

## Automatische Herunterfahr-Einstellungen

Die Integration berechnet die Herunterfahrzeit aus der angenommenen Dauer des Herunterfahrens des Betriebssystems und dem Sicherheitszuschlag (Optionen). Die Zeit wird auf die nächste Stufe des PowerMaster+ aufgerundet.

- **Berechnete Herunterfahrzeit (Soll)** (Sensor): Wert, den die Integration für die Einstellung „Erforderliche Herunterfahrzeit“ berechnet. Er ist kein Messwert des Geräts und keine Einstellung, die du hier direkt ändern kannst. Weicht das Gerät davon ab, schreibt die Integration ihn.
- **Geschätzte Restlaufzeit bis schwache Batterie** (Sensor): Laufzeit, die bei kritisch niedrigem Akku voraussichtlich noch übrig ist. Bevorzugt die letzte **Laufzeitschätzung** (Kalibrierung). Fehlt die, wird die Restlaufzeit nach einem erfolgreichen **Batterie-Selbsttest** verwendet. Das Herunterfahren beginnt laut PowerMaster+ spätestens bei dieser Stufe (Ereignis „Battery capacity is critically low“). Die Schätzung nimmt an, dass die Laufzeit linear mit dem Ladestand sinkt. Die tatsächliche Reserve kann kürzer sein.
- **Automatisches Schreiben**: bei jeder Aktualisierung vergleicht die Integration die Herunterfahr-Einstellungen von PowerMaster+ mit der Empfehlung und schreibt die empfohlene Herunterfahrzeit und die Option „USV nach dem Herunterfahren abschalten“, wenn sie abweichen. Das geschieht auch nach einer Änderung der Optionen. Solange die Berechnung ein Problem meldet (zum Beispiel kein Akku oder weder Kalibrierung noch Selftest-Laufzeit), schreibt sie nichts. Lehnt PowerMaster+ das Schreiben ab, protokolliert die Integration das Problem und versucht es nach einer Wartezeit von 30 s erneut. Die Wartezeit verdoppelt sich mit jedem Fehlschlag, höchstens bis 600 s.
- Dienst `apply_recommended_shutdown_settings`: schreibt die berechnete Herunterfahrzeit sofort und die Option „USV nach dem Herunterfahren abschalten“, prüft danach, ob PowerMaster+ die Werte gespeichert hat, und lädt die Werte vorher neu. Er schreibt nichts, wenn die Reserve nicht reicht oder keine Laufzeit-Referenz vorliegt. Zuerst eine Laufzeitschätzung oder einen Batterietest ausführen. Den Dienst können nur Administratoren aufrufen. Wurden die Werte gesendet, lassen sie sich danach aber nicht lesen, meldet der Dienst das Ergebnis als ungeprüft; die Werte prüfst du dann in der Weboberfläche von PowerMaster+.
- Dienst `run_command_test` (nur für Administratoren): führt die in den Optionen eingetragene Befehlsdatei einmal aus. Die Befehlsdatei kann den Server herunterfahren. Der Button **Befehlsdatei-Test starten** tut dasselbe. Jeder Benutzer, der die Entitäten steuern darf, kann diesen Button drücken. Gib die Steuerung der PowerMaster+-Entitäten deshalb nur Benutzern, denen du ein Herunterfahren des Servers zutraust.
- Diagnose (wie die PowerMaster+-Diagnoseseite): Buttons **Batterietest starten**, **Alarmtest starten**, **Laufzeitschätzung starten** und **Laufzeitschätzung stoppen** (Kategorie Diagnose). Dazu die Admin-Dienste `start_battery_test`, `start_alarm_test`, `start_runtime_estimation`, `stop_runtime_estimation`. Die Laufzeitschätzung entlädt den Akku unter Last, bis du stoppst oder der Test endet.
- **Connected Equipment** (USV-Einstellung): Sensoren für die Anzahl registrierter Lasten und herunterfahr-geschützter Geräte (PowerMaster+ Remote). Leere Steckdosenplätze zählen nicht. Geräte legst du in der PowerMaster+-Oberfläche an; die Steckdosen-Zuordnung muss zur physischen Verkabelung passen, damit Remotes an NCL-Ausgängen vor dem Abschalten herunterfahren.
- **Scheduled Shutdown** (USV-Einstellung): Sensoren für die Anzahl der Pläne und den nächsten Abschalt-/Wiedereinschaltzeitpunkt. Pro Plan gibt es einen Konfigurationsschalter **Geplantes Herunterfahren aktiv (…)**. Ein aktiver Plan fährt Local (und Remotes) herunter und schaltet danach den USV-Ausgang oder einen NCL-Bank ab; optional folgt die Wiedereinschaltung.

## Optionen

Öffne den Eintrag und wähle **Konfigurieren**, um die Standardwerte der automatischen Herunterfahr-Einstellungen zu ändern:

- **Sicherheitszuschlag (Minuten)**: wird zur angenommenen Herunterfahrzeit des Betriebssystems addiert. Standard: 3 min. Maximal: 30 min.
- **Angenommene Herunterfahrzeit des Betriebssystems**: Herunterfahrzeit, bis ein gemessener Wert vorliegt. Standard: 3 min. Auswahl: 1–30 min (gleiche Stufen wie auf der PowerMaster+-Seite).
- **USV nach dem Herunterfahren abschalten**: dieselbe Einstellung wie auf der Seite von PowerMaster+. Standard: an.
- **Befehlsdatei**: die Befehlsdatei, die der Dienst für den Befehlsdatei-Test ausführt. Standard: `default`.

Dieselben Optionen gibt es als Entitäten in der Kategorie Konfiguration: die Zahl-Entität **Sicherheitszuschlag**, die Auswahl **Angenommene Herunterfahrzeit des Betriebssystems (Einstellung)**, den Schalter **USV nach dem Herunterfahren des Betriebssystems abschalten** und das Textfeld **Befehlsdatei**. Eine Änderung lädt die Integration neu und berechnet die Herunterfahrzeit neu.

## Einschränkungen

- Schreibt die zwei Herunterfahr-Einstellungen an der USV: automatisch, wie oben beschrieben, oder wenn du den Dienst `apply_recommended_shutdown_settings` aufrufst. Die Optionen schreibt sie in ihre eigene Konfiguration, wenn du die Entitäten oder die Optionen änderst. Der Befehlsdatei-Test führt die konfigurierte Befehlsdatei aus. Die Diagnose-Buttons/Dienste starten bzw. stoppen Batterietest, Alarmtest und Laufzeitschätzung. Jeder Schalter **Geplantes Herunterfahren aktiv** schreibt das `active`-Flag dieses Plans in PowerMaster+. Keine anderen Steuerbefehle (Geräte anlegen/ändern bleibt in der PowerMaster+-Oberfläche).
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

Benachrichtigung bei einem Netzausfall (der Eingangsstatus (Netz) ist nicht `Normal`):

```yaml
alias: "PowerMaster: Netzausfall"
triggers:
  - trigger: template
    value_template: >-
      {{ states('sensor.powermaster_500r_input_status_mains')
         not in ['Normal', 'unavailable', 'unknown'] }}
actions:
  - action: notify.send_message
    target:
      entity_id: notify.mein_geraet
    data:
      message: "Eingangsstatus (Netz): {{ states('sensor.powermaster_500r_input_status_mains') }}"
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

Ersetze `notify.mein_geraet` durch dein eigenes Benachrichtigungsziel. Die Entity-IDs oben gelten für das Gerät `PowerMaster 500R`. Die IDs deines Geräts findest du unter **Einstellungen → Geräte & Dienste → PowerMaster+ → Entitäten**.

## Fehlersuche

| Symptom | Ursache und Abhilfe |
|---|---|
| Der Eintrag zeigt *Anmeldung fehlgeschlagen* oder fordert eine erneute Anmeldung an | Das Passwort der USV wurde geändert. Gib im Dialog zur erneuten Anmeldung das aktuelle Passwort ein oder nutze **Neu konfigurieren** am Eintrag. |
| *Verbindung nicht möglich* | Prüfe Host und Port (`3052`). Öffne `http://<Host>:3052/local/` im Browser vom Home-Assistant-Rechner aus. |
| Batterie-Entitäten sind *nicht verfügbar* | Die USV meldet *Not Present*: Es ist keine Batterie erkannt. Die Batteriewerte sind erst verfügbar, wenn eine Batterie erkannt wird. |
| Diagnosesensoren fehlen | Die meisten Diagnosesensoren sind standardmäßig deaktiviert. Aktiviere sie in den Entitätseinstellungen. |

Für eine Fehlermeldung die Diagnosedaten des Eintrags herunterladen (**Einstellungen → Geräte & Dienste → PowerMaster+ → Diagnosedaten herunterladen**). Zugangsdaten und persönliche Angaben sind geschwärzt.

## Entfernen

1. **Einstellungen → Geräte & Dienste** öffnen und **PowerMaster+** auswählen.
2. Das Drei-Punkte-Menü des Eintrags öffnen und **Löschen** wählen.

Home Assistant entfernt das Gerät und seine Entitäten. Das PowerMaster+-Gerät selbst wird nicht verändert.

## Lizenz

Apache License 2.0, siehe [LICENSE](LICENSE).
