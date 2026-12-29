# PowerMaster+ für Home Assistant

Sensoren, Diagnose-Aktionen und optionale automatische Herunterfahr-Konfiguration für USV-Geräte von PowerWalker, die über **PowerMaster+ Local** verwaltet werden.
Die Integration meldet sich wie die Weboberfläche am lokalen PowerMaster+-Dienst an und liest den USV-Status alle 60 Sekunden.

> Englische Version: [README.md](README.md)

## Sensoren

Die Namen orientieren sich an der Home-Assistant-Integration NUT, wenn es dort einen entsprechenden Wert gibt. Die Entity-IDs setzen sich aus dem Gerätenamen und dem englischen Namen des Sensors zusammen, zum Beispiel `sensor.powermaster_500r_input_status_mains`.

Aktiv sind Live-Status, Energie, Batterie-Reserve sowie das Paar Herunterfahrzeit Soll/USV. Frequenzen und Ausgangsspannung sind deaktiviert. Geräte-Einstellungen und Diagnose stehen in der Kategorie Diagnose (Home Assistant erlaubt keine Sensoren unter Konfiguration).

**Herunterfahrzeiten (nicht dasselbe):**

| Rolle | Entität | Kategorie |
|---|---|---|
| Eingabe (wie lange das OS braucht) | Angenommene Herunterfahrdauer des Betriebssystems + Sicherheitszuschlag | Konfiguration |
| Sollwert für die USV | Erforderliche Herunterfahrzeit (Soll) | Diagnose |
| Wert auf der USV | Erforderliche Herunterfahrzeit (USV) | Diagnose |

| Sensor | Einheit | Kategorie | Standard |
|---|---|---|---|
| USV-Status | Text | – | aktiv |
| Eingangsspannung | V | – | aktiv |
| Eingangsstatus (Netz) | Text | – | aktiv |
| Ausgangslast | % | – | aktiv |
| Ausgangsstatus | Text | – | aktiv |
| Batterie-Ladung | % | – | aktiv |
| Restlaufzeit der Batterie | s (UI oft min) | – | aktiv |
| Batteriezustand | Text | – | aktiv |
| Geschätzte Restlaufzeit bis schwache Batterie | s (UI oft min) | – | aktiv |
| Energieverbrauch gesamt | kWh | – | aktiv |
| Eingangsfrequenz | Hz | – | deaktiviert |
| Ausgangsspannung | V | – | deaktiviert |
| Ausgangsfrequenz | Hz | – | deaktiviert |
| Batteriespannung | V | – | deaktiviert |
| Erforderliche Herunterfahrzeit (Soll) | s (UI oft min) | Diagnose | aktiv |
| Erforderliche Herunterfahrzeit (USV) | s (UI oft min) | Diagnose | aktiv |
| Schwelle schwache Batterie (USV) | % | Diagnose | aktiv |
| Obere / Untere Umschaltschwelle (USV) | V | Diagnose | deaktiviert |
| Nominale Ausgangsspannung (USV) | V | Diagnose | deaktiviert |
| Frequenzmodus (USV) | Text | Diagnose | deaktiviert |
| Intervall des Batterie-Selbsttests (USV) | s (UI oft Tage) | Diagnose | deaktiviert |
| Batterie gewechselt am / Nächster Batteriewechsel | Text | Diagnose | deaktiviert |
| CO2-Emissionen gesamt | kg | Diagnose | deaktiviert |
| Letztes Ereignis / Anzahl Warnungen | Text / Anzahl | Diagnose | deaktiviert |
| Ergebnis / Datum / Restlaufzeit Batterie-Selbsttest | Text / Text / s | Diagnose | aktiv |
| Kalibrierte Laufzeit | s (UI oft min) | Diagnose | aktiv |
| Datum und Ergebnis der Kalibrierung | Text | Diagnose | aktiv |
| Status Laufzeitschätzung | Text (`idle` / `running`) | Diagnose | aktiv |
| Letzter Alarmtest / letzter Befehlsdatei-Test (+ Ergebnis) | Zeitstempel / Text | Diagnose | aktiv |
| Anzahl angeschlossener / herunterfahr-geschützter Geräte | Anzahl (ganz) | Diagnose | aktiv |
| Liste angeschlossener Geräte | Text | Diagnose | deaktiviert |
| Liste herunterfahr-geschützter Geräte | Text | Diagnose | aktiv |
| Anzahl geplanter Herunterfahrvorgänge | Anzahl (ganz) | Diagnose | aktiv |
| Anzahl aktiver geplanter Herunterfahrvorgänge | Anzahl (ganz) | Diagnose | deaktiviert |
| Nächstes geplantes Herunterfahren | Zeitstempel | Diagnose | aktiv |
| Nächste Wiedereinschaltung / Schedule-Liste | Zeitstempel / Text | Diagnose | deaktiviert |

Weitere Entitäten (nicht in der Sensortabelle):

| Entität | Kategorie | Standard |
|---|---|---|
| Buttons: Batterietest starten, Alarmtest starten, Laufzeitschätzung starten / stoppen | Diagnose | aktiv |
| Button: Befehlsdatei-Test starten | Konfiguration | aktiv |
| Button: Betriebssystem-Abschaltzeit messen | Konfiguration | aktiv |
| Schalter: USV nach dem Herunterfahren des Betriebssystems abschalten | Konfiguration | aktiv |
| Schalter: Geplante Batterie-Selbsttests ausführen | Konfiguration | aktiv |
| Schalter: Geplantes Herunterfahren aktiv (…) (einer pro Plan) | Konfiguration | aktiv |
| Zahl: Sicherheitszuschlag | Konfiguration | aktiv |
| Zahl: Intervall des Batterie-Selbsttests | Konfiguration | aktiv |
| Auswahl: Angenommene Herunterfahrdauer des Betriebssystems | Konfiguration | aktiv |

Dauer-Sensoren speichern die native Einheit in Sekunden (bzw. Tagen beim Selbsttest-Intervall). Home Assistant kann sie über `suggested_unit_of_measurement` in Minuten oder Tagen anzeigen.

Begriffe der Statuswerte:

- **USV-Status**: der Gesamtzustand der USV, wie das Gerät ihn meldet.
- **Eingangsstatus (Netz)**: der Zustand der Stromversorgung am Eingang der USV, also des Stromnetzes. Im Normalfall steht dort „Normal“. Jeder andere Wert zeigt eine Abweichung am Netz an.
- **Ausgangsstatus**: der Zustand des Ausgangs, an dem die angeschlossenen Geräte hängen.
- **Batteriezustand**: der Zustand der Batterie, wie das Gerät ihn meldet. Ohne eingebaute Batterie steht dort „Not Present“.
- **Kalibrierte Laufzeit**: die Laufzeit aus der letzten Kalibrierung. Sie ist eine Messung, keine Schätzung für den aktuellen Ladestand.
- **Diagnose-Ergebnisse**: Nach **Batterietest**, **Alarmtest**, **Laufzeitschätzung** oder **Befehlsdatei-Test** zeigen die zugehörigen Diagnose-Sensoren das Ergebnis (ein fehlgeschlagener Batterietest erscheint als Fehler in der UI). Bereits deaktivierte Kalibrierungs-Sensoren bleiben in bestehenden Installationen deaktiviert, bis du sie in den Entitätseinstellungen aktivierst.

Die Geräteseite zeigt die festen USV-Daten: Modell (`500R`), Nennleistung und Hardwareversion.

Von Home Assistant aus schreibbar an der USV: die zwei automatischen Herunterfahr-Einstellungen, das `active`-Flag jedes Plans sowie die Diagnose-/Befehlsdatei-Aktionen unten. Geräte anlegen/ändern und andere USV-Einstellungen bleiben in der PowerMaster+-Oberfläche; die Integration liest sie nur.

## Einrichtung

1. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **PowerMaster+**.
2. Gib den Host (Hostname, IP oder PowerMaster+-URL — Schema/Pfad werden entfernt), den Port (`3052`), Benutzername und Passwort eines Administratorkontos von PowerMaster+ ein.

Schlägt die Anmeldung später fehl (zum Beispiel nach einer Passwortänderung), fragt Home Assistant nach dem neuen Passwort. Port, Benutzername und Passwort lassen sich später über **Neu konfigurieren** am Eintrag ändern.


## Voraussetzungen

- Home Assistant 2026.12.0 oder neuer
- PowerMaster+ Local ist von Home Assistant aus erreichbar (Standardport `3052`)
- Ein PowerMaster+-Benutzerkonto (das Konto `admin` funktioniert; die Weboberfläche bietet keinen separaten Lesebenutzer)

## Installation

1. In HACS nach **PowerMaster+** suchen und aus dem Standardkatalog installieren.
2. Home Assistant neu starten.
3. Die Integration unter **Einstellungen → Geräte & Dienste** einrichten, wie unter [Einrichtung](#einrichtung) beschrieben.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=powermaster)

Falls die Integration noch nicht gelistet ist (oder du dieses Repo bevorzugst), füge dieses Repository in HACS als benutzerdefiniertes Repository hinzu (Kategorie: Integration), installiere dann **PowerMaster+** und starte neu.

## Sicherheitshinweise

- Das Passwort wird im Konfigurationseintrag von Home Assistant gespeichert, wie bei anderen Integrationen. Es wird nie protokolliert.
- PowerMaster+ bietet kein Konto nur zum Lesen. Verwende ein starkes Passwort und nutze es nicht mehrfach.
- Die Verbindung läuft im lokalen Netz über HTTP, so wie PowerMaster+ es bereitstellt.

## Automatische Herunterfahr-Einstellungen

Die Integration berechnet die Herunterfahrzeit aus der angenommenen Dauer des Herunterfahrens des Betriebssystems und dem Sicherheitszuschlag (Optionen). Die Zeit wird auf die nächste Stufe des PowerMaster+ aufgerundet.

- **Erforderliche Herunterfahrzeit (Soll)** (Sensor): `angenommene OS-Dauer + Sicherheitszuschlag`, aufgerundet auf eine PowerMaster+-Stufe. Derselbe Einstellungsname wie auf der USV; mit aktivem automatischem Schreiben werden abweichende USV-Werte geschrieben.
- **Geschätzte Restlaufzeit bis schwache Batterie** (Sensor): Laufzeit, die bei kritisch niedrigem Akku voraussichtlich noch übrig ist. Bevorzugt die letzte **Laufzeitschätzung** (Kalibrierung). Fehlt die, wird die Restlaufzeit nach einem erfolgreichen **Batterie-Selbsttest** verwendet. Das Herunterfahren beginnt laut PowerMaster+ spätestens bei dieser Stufe (Ereignis „Battery capacity is critically low“). Die Schätzung nimmt an, dass die Laufzeit linear mit dem Ladestand sinkt. Die tatsächliche Reserve kann kürzer sein.
- **Automatisches Schreiben**: standardmäßig aus. Aktiviere **Berechnete Herunterfahr-Einstellungen automatisch schreiben** in den Optionen, wenn die Integration bei Abweichungen schreiben soll. Dann kann jede Aktualisierung (und Optionsänderungen) die berechnete Herunterfahrzeit und „USV nach dem Herunterfahren abschalten“ übernehmen. Solange die Berechnung ein Problem meldet (zum Beispiel kein Akku oder weder Kalibrierung noch Selftest-Laufzeit), schreibt sie nichts. Lehnt PowerMaster+ das Schreiben ab, protokolliert die Integration das Problem und versucht es nach einer Wartezeit von 30 s erneut. Die Wartezeit verdoppelt sich mit jedem Fehlschlag, höchstens bis 600 s.
- **Connected Equipment** (USV-Einstellung): Sensoren für die Anzahl registrierter Lasten und herunterfahr-geschützter Geräte (PowerMaster+ Local-Host und/oder Remote). Leere Steckdosenplätze zählen nicht. Die Liste der geschützten Geräte und die Anzahlsensoren liefern Name, Adresse, Steckdose und Bank als Attribute. Geräte legst du in der PowerMaster+-Oberfläche an; die Steckdosen-Zuordnung muss zur physischen Verkabelung passen, damit Remotes an NCL-Ausgängen vor dem Abschalten herunterfahren. Das geordnete Herunterfahren des Betriebssystems erledigt PowerMaster+ Local/Remote selbst — dafür sind weder Home-Assistant-Skripte noch zusätzliche Befehlsdateien nötig (Befehlsdateien bleiben optional nur für eigene Anwendungen). Zur Zuordnung zu einer anderen HA-Integration (z. B. Glances auf demselben Host) genügen Geräte-Name und/oder die Local-Host-IP aus der Integrationskonfiguration: Remotes zeigen in `address` oft die LAN-IP, der Local-Agent selbst kann eine Link-Local-Adresse melden, während Monitoring (Glances usw.) die LAN-IP desselben Hosts nutzt.
- **Scheduled Shutdown** (USV-Einstellung): Sensoren für die Anzahl der Pläne und den nächsten Abschalt-/Wiedereinschaltzeitpunkt. Pro Plan gibt es einen Konfigurationsschalter **Geplantes Herunterfahren aktiv (…)**. Ein aktiver Plan fährt Local (und Remotes) herunter und schaltet danach den USV-Ausgang oder einen NCL-Bank ab; optional folgt die Wiedereinschaltung.

## Dienste

Alle Dienste erwarten den Konfigurationseintrag (`entry_id`). Aufruf unter **Entwicklerwerkzeuge → Aktionen** oder aus Automationen. Sofern nicht anders vermerkt, dürfen nur Administratoren diese Dienste aufrufen. Die zugehörigen Buttons am Gerät stehen jedem zur Verfügung, der die PowerMaster+-Entitäten steuern darf.

| Dienst | Wirkung |
|---|---|
| `powermaster.apply_recommended_shutdown_settings` | Schreibt die berechnete Herunterfahrzeit und „USV nach dem Herunterfahren abschalten“, liest sie zurück, aktualisiert vorher. Schreibt nichts, wenn die Reserve nicht reicht oder keine Laufzeit-Referenz vorliegt (zuerst Laufzeitschätzung oder Batterietest). Ist der Schreibvorgang nicht prüfbar, meldet der Dienst das; dann in der PowerMaster+-Oberfläche nachsehen. |
| `powermaster.start_os_shutdown_measurement` | Unter Home Assistant OS startet eine geführte Messung aus zeitgestempelten Host-Logs des vorherigen Boots. Ohne Supervisor ein Ping-Ziel setzen; der Ping läuft, bis das Ziel unerreichbar ist. Button: **Betriebssystem-Abschaltzeit messen**. |
| `powermaster.run_command_test` | Führt die Befehlsdatei aus den Optionen einmal aus. Die Datei kann den Host herunterfahren. Der Button **Befehlsdatei-Test starten** tut dasselbe für Nutzer mit Entitätssteuerung. |
| `powermaster.start_battery_test` | Startet den Batterie-Selbsttest; nach Erfolg wird die Restlaufzeit für die Herunterfahr-Reserve gespeichert, wenn noch keine Kalibrierung vorliegt. Button: **Batterietest starten**. Geplante Läufe sind opt-in (siehe Optionen). |
| `powermaster.start_alarm_test` | Startet den Alarm-/Summer-Test. Button: **Alarmtest starten**. |
| `powermaster.start_runtime_estimation` | Startet die Laufzeitschätzung (Entladung unter Last bis Stopp oder Ende). Button: **Laufzeitschätzung starten**. |
| `powermaster.stop_runtime_estimation` | Stoppt eine laufende Laufzeitschätzung. Button: **Laufzeitschätzung stoppen**. |
| `powermaster.report_tested_device` | Erzeugt eine Benachrichtigung mit vorausgefülltem GitHub-Issue-Formular für die Geräteliste. Es wird nichts automatisch hochgeladen. Button: **Getestetes Gerät melden**. |

## Optionen

Öffne den Eintrag und wähle **Konfigurieren**, um die Standardwerte der automatischen Herunterfahr-Einstellungen zu ändern:

- **Berechnete Herunterfahr-Einstellungen automatisch schreiben**: standardmäßig aus. Wenn aktiv, werden abweichende berechnete Einstellungen bei jeder Abfrage geschrieben.
- **Sicherheitszuschlag (Minuten)**: wird zur angenommenen OS-Herunterfahrdauer addiert. Standard: 3 min. Maximal: 30 min.
- **Angenommene Herunterfahrdauer des Betriebssystems**: wie lange das Betriebssystem zum Herunterfahren braucht (Eingabe für den Sollwert). Standard: 3 min. Auswahl: **Aus Messung** oder 1–30 min (gleiche Stufen wie auf der PowerMaster+-Seite). Unter Home Assistant OS werden die zeitgestempelten Host-Logs des vorherigen Boots über den Supervisor ausgewertet; sonst ein Ping-Ziel setzen und **Betriebssystem-Abschaltzeit messen** nutzen (Ping bis unerreichbar — nur Untergrenze). Eine geführte Messung kann ohne Supervisor nicht abgeschlossen werden. Der Diagnose-Sensor **Gemessene Betriebssystem-Abschaltzeit** zeigt den gespeicherten Wert.
- **USV nach dem Herunterfahren abschalten**: dieselbe Einstellung wie auf der Seite von PowerMaster+. Standard: an.
- **Befehlsdatei**: die Befehlsdatei, die der Dienst für den Befehlsdatei-Test ausführt. Standard: `default`.
- **Geplante Batterie-Selbsttests ausführen**: standardmäßig aus. Wenn aktiv, läuft der Batterie-Selbsttest automatisch im Intervall unten (nur bei Netzspannung).
- **Intervall des Batterie-Selbsttests (Tage)**: nur wirksam, wenn geplante Selbsttests aktiviert sind. Standard: 30 Tage (1–365).
- **Ping-Ziel für Betriebssystem-Abschaltzeit-Messung**: optionaler Host für den Ping-Beobachter. Auf Home Assistant OS leer lassen für die geführte Messung aus Supervisor-Host-Logs. Ohne Supervisor erforderlich.

Die Schalter **Berechnete Herunterfahr-Einstellungen automatisch schreiben**, **USV nach dem Herunterfahren des Betriebssystems abschalten** und **Geplante Batterie-Selbsttests ausführen**, die Zahl-Entitäten **Sicherheitszuschlag** und **Intervall des Batterie-Selbsttests** und die Auswahl **Angenommene Herunterfahrdauer des Betriebssystems** gibt es auch als Entitäten in der Kategorie Konfiguration. **Befehlsdatei** und **Ping-Ziel für Betriebssystem-Abschaltzeit-Messung** nur im Options-Flow (Admin). Eine Änderung lädt die Integration neu und berechnet die erforderliche Herunterfahrzeit (Soll) neu.

## Einschränkungen

- Schreibt die zwei Herunterfahr-Einstellungen an der USV: wenn automatisches Schreiben aktiv ist und das Gerät abweicht, oder wenn du den Dienst `apply_recommended_shutdown_settings` aufrufst. Die Optionen schreibt sie in ihre eigene Konfiguration, wenn du die Entitäten oder die Optionen änderst. Der Befehlsdatei-Test führt die konfigurierte Befehlsdatei aus. Die Diagnose-Buttons/Dienste starten bzw. stoppen Batterietest, Alarmtest und Laufzeitschätzung. **Betriebssystem-Abschaltzeit messen** startet eine geführte oder Ping-Messung. Jeder Schalter **Geplantes Herunterfahren aktiv** schreibt das `active`-Flag dieses Plans in PowerMaster+. Keine anderen Steuerbefehle (Geräte anlegen/ändern bleibt in der PowerMaster+-Oberfläche).
- Das Anmeldeverfahren ist aus der Weboberfläche von PowerMaster+ abgeleitet und kann sich mit einem Update von PowerMaster+ ändern.

## Unterstützte Geräte

<!-- supported-devices:start -->
USV-Geräte, die über **PowerMaster+ Local** verwaltet werden (bekannte Agent-Versionen: 1.2.3).

| Hersteller | Modell | Agent-Version | USV-Firmware | Hardware | Ergebnis | Hinweise |
|---|---|---|---|---|---|---|
| PowerWalker | 500R | 1.2.3 | — | 1.0.2 | funktioniert | — |

Weitere funktionierende Modelle bitte über das Issue-Formular **Tested device** melden. Neue Meldungen werden automatisch in diese Liste übernommen.
<!-- supported-devices:end -->

**Nicht unterstützt:** USV anderer Hersteller. Dafür die Home-Assistant-Integration [NUT](https://www.home-assistant.io/integrations/nut/) verwenden.

## Anwendungsfälle

- Eingangsnetz und Batteriezustand der USV auf einem Dashboard anzeigen.
- Eine Benachrichtigung erhalten, wenn die USV auf Batteriebetrieb umschaltet oder der Batteriestand niedrig ist.
- Energieverbrauch und CO2-Emission der USV erfassen.
- Batterie-Testintervall und Ergebnis der Kalibrierung im Blick behalten.
- Batterietest oder Laufzeitschätzung aus Home Assistant starten und ein Scheduled Shutdown ohne PowerMaster+-UI aktivieren oder deaktivieren.
- Vor dem Abschalten eines NCL-Banks oder USV-Ausgangs sehen, welche Lasten herunterfahr-geschützt sind (Liste + Attribute), und diese Namen/Adressen mit anderen Host-Sensoren (z. B. Glances) abgleichen.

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
| Berechnete Herunterfahrzeit / Reserve bleibt unbekannt | Weder Kalibrierung noch erfolgreiche Selftest-Laufzeit vorhanden. **Laufzeitschätzung starten** oder **Batterietest starten**, auf erfolgreiches Ende warten. |
| Integration lädt nach manuellem Dateikopieren nicht | Keine Backup-Ordner namens `powermaster.bak-*` unter `custom_components/` belassen. Home Assistant wertet den Punkt im Namen als verschachteltes Modul. Backups außerhalb dieses Verzeichnisses ablegen. |

Für eine Fehlermeldung die Diagnosedaten des Eintrags herunterladen (**Einstellungen → Geräte & Dienste → PowerMaster+ → Diagnosedaten herunterladen**). Zugangsdaten und persönliche Angaben sind geschwärzt.

## Entfernen

1. **Einstellungen → Geräte & Dienste** öffnen und **PowerMaster+** auswählen.
2. Das Drei-Punkte-Menü des Eintrags öffnen und **Löschen** wählen.

Home Assistant entfernt das Gerät und seine Entitäten. Das PowerMaster+-Gerät selbst wird nicht verändert.

## Buy me a coffee

Gefällt dir diese Integration? Dann lade mich gerne auf einen Kaffee ein! ☕ Deine Unterstützung hilft mir dabei, weiter an coolen Features zu arbeiten.

[![Buy Me A Coffee](https://img.buymeacoffee.com/button-api/?text=Buy%20me%20a%20coffee&emoji=&slug=rosch100&button_colour=FFDD00&font_colour=000000&font_family=Cookie&outline_colour=000000&coffee_colour=ffffff)](https://buymeacoffee.com/rosch100)

## Lizenz

Apache License 2.0, siehe [LICENSE](LICENSE).
