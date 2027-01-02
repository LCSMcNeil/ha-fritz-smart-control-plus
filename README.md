# <img src="custom_components/fritz_smart_control_plus/brand/icon.png" width="42" alt=""> FRITZ!Smart Control Plus

**0.9.12 · Testversion für Home Assistant ab 2025.10**

Wochenplan-Editor für FRITZ!-Heizkörperregler und Verwaltung einzelner FRITZ!-Steckdosen. Der Plan bleibt in der FRITZ!Box und läuft auch bei ausgeschaltetem Home Assistant weiter. Grundlage ist die [Smart Home REST API für FRITZ!OS 8.5](https://fritz.support/resources/SmarthomeRestApiFRITZOS85.yaml). Seit 0.2.0 kommen automatisch erkannte Diagnosesensoren hinzu.

## Smart Control+ in der Seitenleiste

Die Ansicht **Smart Control+** unter `/fritz-heizplan` ist für Administratoren sichtbar. **Einstellungen → Geräte & Dienste → FRITZ!Smart Control Plus → Konfigurieren** bleibt als bisheriger Dialog erhalten. Es sind keine Dashboard-Ressourcen einzutragen.

Beim Start und beim Neuladen erhält das Panel die Liste der FRITZ!Boxen und die erste Ansicht mit einer einzigen Anfrage an Home Assistant. Du kannst während des Ladens zu einem anderen Bereich wechseln. Wenn du einen Raum ausgewählt hast und noch auf seine Daten wartest, kannst du direkt einen anderen wählen. Eine verspätete Antwort ändert die neue Ansicht nicht. Während das Panel eine Änderung prüft, speichert oder nach dem Speichern kontrolliert, bleibt die Navigation gesperrt.

Beim Lesen nutzt das Panel pro FRITZ!Box und Benutzer eine Anmeldung für mehrere Abrufe. Nach 30 Sekunden ohne Abruf meldet es sich ab. Nach spätestens zwei Minuten erfordert der nächste Abruf eine neue Anmeldung. Wenn die Box es unterstützt, bleibt auch die HTTPS-Verbindung für weitere Abrufe offen.

Aus der Geräteübersicht und den Details eines Reglers berechnet das Panel gleichzeitig den Wochenplan und die Fensterzuordnung. Beim Wechsel zu Wochenplan, Fenstern oder Vorlagen verwendet es bis zu 15 Sekunden lang den bereits geladenen Stand. Ältere Ansichten bis zwei Minuten erscheinen während der Aktualisierung schreibgeschützt. Regler & Boost zeigt nach Möglichkeit schon beim ersten Wechsel eine schreibgeschützte Vorschau aus den vorhandenen Gerätedaten. Das Panel aktualisiert Regler & Boost, Steckdosen und Firmware beim Öffnen. Bei einem schnellen Wechsel zurück kann es eine noch laufende Anfrage derselben Ansicht weiterverwenden. **↻** erzwingt einen neuen Abruf. Vor dem Speichern oder Aktivieren prüft die Integration den Stand direkt in der Box.

### Wochenplan auf dem Handy und am Rechner

Auf dem Handy steht die Tagesauswahl über dem Editor. Am Rechner kannst du die Woche und die Zeiten des ausgewählten Tages nebeneinander sehen. **Als Vorlage speichern** findest du unter dem Editor. Alle abgebildeten Werte sind Beispieldaten.

[<img src="docs/wochenplan-mobil.png" width="195" alt="Mobile Ansicht mit Temperaturwahl und Komfortzeiten">](docs/wochenplan-mobil.png)
[<img src="docs/wochenplan-desktop.png" width="630" alt="Wochenplan und Tageseditor auf dem Desktop">](docs/wochenplan-desktop.png)

1. Unter **Thermostate** einen Regler wählen. Orange Balken zeigen Komfortzeiten in der Ortszeit der Box. Alle Lücken sind Eco. Wähle einen Tag, um Zeiten in Viertelstunden einzustellen. Mit **24:00** endet ein Zeitfenster um Mitternacht.
2. **Tag kopieren** ersetzt im Entwurf die Zeiten aller ausgewählten Tage. Eco, Komfort und der optionale adaptive Heizbeginn gelten für den ganzen Wochenplan.
3. **Änderungen prüfen** liest den Ausgangsstand nochmals ein. Erst **Jetzt speichern** schreibt den geprüften Entwurf. Nach fünf Minuten verfällt die Bestätigung. Neue Prüfungen desselben Benutzers für dieselbe Box ersetzen die vorherige Vorschau. Bei Konflikten neu laden und vergleichen.
4. **Vorlagen** zeigt gespeicherte Zeitfenster und die Komfortdauer pro Woche. Die Temperaturen an den Reglern sind separat gekennzeichnet.
5. **Zeiten bearbeiten** öffnet die Wochenansicht mit Mehrfachauswahl beim Kopieren. Bei einer reinen Festtemperaturvorlage gibt es stattdessen **Temperatur bearbeiten**. Vor dem Speichern zeigt die Integration die betroffenen Regler und alle Unterschiede. **Vorlage speichern** aktualisiert nur die Vorlage. Bereits bestehende Verknüpfungen können sie später auslösen.
6. In Wochenvorlagen lässt sich der jährliche Sommerbetrieb durch Auswahl beider Daten hinzufügen oder anpassen. Während dieses Zeitraums gilt Frostschutz. Bei einer kombinierten Vorlage werden Zeitplan und Sommerbetrieb immer zusammen gesendet. Ohne Sommeraktion behält jeder Regler seine eigene Einstellung. Die Integration liest die Vorlage erneut, prüft die Revision einschließlich der Nebenfunktionen und vergleicht nach dem Speichern die komplette Antwort. Wenn die Prüfung fehlschlägt, den Stand in der FRITZ!Box kontrollieren. Es gibt keinen automatischen zweiten Schreibversuch.
7. **Mit Reglern vergleichen** zeigt für jeden Regler die abweichenden Wochentage mit den aktuellen und den gespeicherten Zeiten. Du siehst auch den adaptiven Heizbeginn des Reglers und bei kombinierten Vorlagen den Sommerbetrieb. Bei Festtemperaturen steht der gemeldete Sollwert neben dem Vorlagenwert. Der Vergleich liest nur und erteilt keine Freigabe.
8. **Vorlage aktivieren** lädt eine neue Vorschau. Erst **Jetzt aktivieren** ruft die Vorlage in der Box auf, wenn die geprüfte Fassung und die Einstellungen der Regler noch übereinstimmen. Bei verzögerter Rückmeldung liest die Integration bis zu zweimal nach. Der Aktivierungsbefehl wird nur einmal gesendet. Bei fehlender Bestätigung zuerst den Stand in der FRITZ!Box prüfen. Die Rückmeldung der Box gibt keine Auskunft über die physische Ventilstellung.

Entwürfe sind flüchtig. Schließen oder Neuladen der App verwirft sie. Bei einer unterbrochenen Übertragung vor erneutem Speichern den Stand in der FRITZ!Box prüfen.

## Neue Vorlagen und Sonderwochen ab 0.9.3

- **Thermostate → Wochenplan → Als Vorlage speichern** lädt die gespeicherte Woche und den Sommerbetrieb eines Einzelreglers neu. Vorher offene Änderungen am Heizplan abschließen oder verwerfen. Alternativ unter **Vorlagen → ＋ Wochenvorlage** einen Regler auswählen. Der Name und die Tage lassen sich vor dem ersten Speichern ändern. Komfort- und Eco-Temperatur sowie adaptiver Heizbeginn bleiben Eigenschaften des Reglers.
- **Feiertage und Urlaub** lassen sich als Sonderwoche vorbereiten. Beispielsweise den Samstag auf einen Feiertag kopieren, die Zeiten prüfen und die Woche unter einem eigenen Namen speichern. Die Aktivierung ist ein eigener Schritt. Die Woche wiederholt sich nach einer Aktivierung bis zur nächsten Änderung. Zum Zurückstellen die passende Standardvorlage aktivieren. Wenn ein automatisches Ende erforderlich ist, den Urlaubszeitraum am Regler prüfen.
- **Vorlagen → ＋ Festtemperatur** speichert eine gemeinsame Solltemperatur für einen oder mehrere verbundene Einzelregler. Die Vorschau zeigt alle Ziele.
- **Kopieren** erstellt eine eigenständige Vorlage mit denselben Reglern und Aktionen. **Umbenennen** ändert ausschließlich den Namen der vorhandenen Vorlage. Diese Funktionen stehen für bearbeitbare Wochen- und Festtemperaturvorlagen zur Verfügung. Szenarien, automatisch angelegte Vorlagen, verzögerte Aktionen und unbekannte Kombinationen sind ausgeschlossen.
- Wähle einen eindeutigen Namen mit maximal 39 Zeichen und 79 UTF-8-Bytes. Vor der Bestätigung prüft das Panel die Quelle und die Zielregler. Beim Speichern vergleicht es zusätzlich die Vorlagenliste mit dem Stand der Vorschau. Die Integration aktiviert dabei keine Vorlage. Bei unklarer Rückmeldung die Liste direkt in der Box kontrollieren, bevor du erneut speicherst.

Eine Wochenvorlage mit Sommerbetrieb wurde an einem FRITZ!Smart Thermo 302 erstellt, bearbeitet, aktiviert und umbenannt. Bei einem Test mit einem zweiten Komfortfenster an zwei Tagen erkannte der Vorlagenvergleich genau diese beiden Abweichungen. Die Vorlage stellte den ursprünglichen Plan wieder her. Das Kopieren von Vorlagen wurde mit simulierten Antworten geprüft.

## Gerätefirmware ab 0.8.0

Öffne **Smart Control+ → Firmware**. Die Ansicht zeigt die Geräte der ausgewählten Box mit Modell, installierter Version, Erreichbarkeit und Update-Hinweis. Geräte mit gemeldetem Update stehen oben. **Neu laden** fragt die Liste erneut bei der Box ab. Bei getrennten Geräten können die Angaben veraltet sein.

**Kein Update gemeldet** bedeutet, dass die Box beim Abruf kein Update meldet. Bei **Update-Info fehlt** lässt sich der Status nicht bestimmen. Die [REST-Schnittstelle](https://fritz.support/resources/SmarthomeRestApiFRITZOS85.html) liefert hier keine Zielversion. Die FRITZ!Box übernimmt [Updates für unterstützte DECT-Geräte](https://fritz.com/de-at/apps/knowledge-base/FRITZ-DECT-301/1237_firmware-update-durchfuhren) automatisch. Das Panel liest nur die Übersicht und löst keine Installation aus.

## Bediensperren ab 0.7.1

Unter **Smart Control+ → Steckdosen → Bedienung sperren** stehen zwei unabhängige Einstellungen zur Verfügung.

- **Taste am Gerät** sperrt das lokale Schalten.
- **Benutzeroberfläche und API** sperrt das manuelle Schalten über die Box und angebundene Anwendungen. Die Verwaltung der Sperren bleibt für Administratoren verfügbar, sofern die Box die Änderung zulässt.

Haken setzen oder entfernen, **Sperren prüfen** wählen, Gerätenamen und beide Werte vergleichen und **Sperren speichern** bestätigen. **Verwerfen** setzt den Entwurf zurück. Zum Rückgängigmachen die vorherige Auswahl wiederherstellen und erneut bestätigen. Bei widersprüchlichen oder fehlenden Sperrdaten bleibt die Bearbeitung gesperrt.

Der separate Admin-Befehl `fritz_smart_control_plus/plug_locks` prüft die Geräteidentität und den aktuellen Stand. Die Bestätigung gilt nur für das geprüfte Gerät und verfällt nach fünf Minuten. Der Schreibzugriff umfasst nur geänderte Felder `lockedDeviceLocalEnabled` und `lockedDeviceApiEnabled`. Das Panel prüft danach beide Sperren, den Schaltzustand und die Zeitschaltung. Bei unklarer Rückmeldung den Stand an der Box kontrollieren. Es wird kein zweiter Schreibversuch ausgelöst.

## Steckdosen

Öffne **Smart Control+ → Steckdosen**. Die Auswahl zeigt einzeln verwaltete FRITZ!-Steckdosen der Box. Das Panel legt keine zusätzlichen Schalter oder Automationen an. Es lädt Details für die ausgewählte Steckdose beim Öffnen, Aktualisieren und Prüfen. Der Abruf kann DECT-Funkverkehr auslösen. Es gibt keine laufende Hintergrundabfrage für Steckdosen.

- **Messwerte und Verlauf** zeigen die Angaben der Box. Die Uhrzeit bezeichnet den Abruf. Die Balken laufen von älteren zu neueren Werten. Die Stundenansicht zeigt Leistung in W, längere Zeiträume zeigen Energie je Intervall in kWh. Lücken stehen für fehlende Werte. Abhängig vom Gerät sind weniger Zeiträume verfügbar. Für vorhandene Messpunkte zeigt das Panel den Mittelwert der Leistung oder die Summe der Energiewerte.
- **Ein- oder Ausschalten** öffnet eine Vorschau. Erst die Bestätigung sendet einen einzelnen Schaltbefehl. Wenn die Anzeige verzögert reagiert, fragt die Integration den Zustand bis zu vier weitere Male ab. Der Schaltbefehl wird dabei nur einmal gesendet. Beim Ausschalten verlieren angeschlossene Geräte sofort den Strom.
- **Wochenplan** enthält Schaltpunkte in Ortszeit der Box. Füge pro Zeitraum einen Ein- und einen Ausschaltpunkt hinzu. Bei Zeiten über Mitternacht den Folgetag wählen. Bei **Zeitplan prüfen** meldet der Editor doppelte Zeiten und nennt die Schaltpunkte, die sich auch über die Wochengrenze hinweg nicht abwechseln. Die Vorschau sortiert alle Punkte.
- **Täglich** schaltet einmal pro Tag ein und aus. Liegt die Ausschaltzeit vor der Einschaltzeit, endet der Zeitraum am Folgetag. **Intervall** wiederholt abwechselnd eine Ein- und eine Aus-Phase von jeweils 1 bis 720 Minuten.
- **Abschaltautomatik** trennt angeschlossene Geräte vom Strom, wenn die Leistung für die angegebene Dauer unter dem Standby-Grenzwert liegt oder den Überlast-Grenzwert überschreitet. Überlast steht nur bei ausdrücklicher Unterstützung zur Auswahl. Wähle die Regel, gib Watt und Sekunden an (mindestens 20 Sekunden, danach in Zehnerschritten) und wähle **Regel prüfen**. Vergleiche Gerät und Werte vor **Regel speichern**. Bei ausgeschalteter Automatik können beide Eingabefelder leer sein. Trage in diesem Fall beide Werte selbst ein. Unklare Regeln bleiben schreibgeschützt. Beachte die zulässige Last der Steckdose. Die Automatik ersetzt keine elektrische Schutzeinrichtung.
- Die Box kann Tages-, Wochen- und Intervallzeiten behalten, auch wenn eine andere Regel gewählt oder die Zeitschaltung deaktiviert ist. Der Editor zeigt die von der Box gewählte Zeitschaltung. Gespeicherte Zeiten werden beim Lesen geprüft. Beim Deaktivieren sendet die Integration nur den Modus „Keine Zeitschaltung“. Unvollständige Pläne, unbekannte Felder und zusätzliche Countdown-Regeln sperren die Timerbearbeitung. Falls die Box trotz gesperrter Bearbeitung den Modus „Aus“ meldet, zeigt das Panel diesen Zustand an.
- **Countdown** ist eine wiederkehrende Regel. Beispielsweise schaltet die Box nach jedem Einschalten nach 30 Minuten wieder aus. **Keine Zeitschaltung** deaktiviert den Timer. Speichern ersetzt die bisherige Zeitschaltung und kann den Schaltzustand sofort ändern. Die Box kann bei abgeschalteten Sonnenzeiten noch einen Ort gespeichert haben. Das Panel gibt keine Koordinaten aus und prüft nach dem Speichern, ob der Ort erhalten blieb. Aktive Sonnenzeiten und unvollständig erkannte Zeitpläne lassen sich im Panel nicht ersetzen.

Vor dem Speichern prüft das Panel Identität, Erreichbarkeit, Sperren, Relaiszustand und den aktuellen Stand. Bei einer Abweichung die Daten neu laden. Nach dem Schreiben wird der Stand in der Box erneut gelesen. Bei unklarer Rückmeldung zuerst am Gerät und in der FRITZ!Box prüfen. Es gibt keinen automatischen zweiten Schreibversuch. Die Tests für die [REST-Schnittstelle](https://fritz.support/resources/SmarthomeRestApiFRITZOS85.html) nutzen simulierte Steckdosen. An einer FRITZ!Smart Energy 200 wurden manuelles Schalten, lokale Bediensperre, Standby-Abschaltung, Countdown, Intervall und das Deaktivieren von Tages- und Wochenplänen geprüft. Beim direkten Wechsel von Countdown auf Intervall mit einer Minute je Phase dauerte es im Test rund zwei Minuten bis zum ersten Einschalten. Die folgenden Wechsel lagen jeweils rund eine Minute auseinander. Die ursprünglichen Einstellungen wurden wiederhergestellt.

## Fensterzuordnung ab 0.6.0

Öffne **Smart Control+ → Fenster** und wähle einen Einzelregler. Links bzw. oben steht die aktuell gemeldete Zuordnung. **Intern** verwendet die Erkennung eines Temperaturabfalls. **Externe Kontakte** ersetzt diese Erkennung durch die gewählten Fenster- oder Türkontakte. Für weitere Regler den Vorgang einzeln wiederholen.

1. Wähle einen oder mehrere Kontakte aus der Liste des Reglers. **Zuordnung prüfen** vergleicht den Entwurf mit dem Stand in der Box.
2. Vergleiche Regler und alle Namen. **Zuordnung speichern** ersetzt die Auswahl nach einer erneuten Prüfung. Bereits geöffnete Fenster können sofort Einfluss auf die Heizung haben.
3. Die Integration liest das Ergebnis zurück. Bei unklarer Rückmeldung direkt in der Box prüfen. Es gibt keinen erneuten Schreibversuch.

Im [Praxistest](docs/freigabe-1.0.md) blieb der Fenster-offen-Modus aktiv, bis der letzte offene Kontakt in der Auswahl des Reglers geschlossen war. Ein geöffnetes Fenster außerhalb dieser Auswahl löste den Modus an diesem Regler nicht aus.

Die FRITZ!Box kann dieselben Kontakte in unterschiedlicher Reihenfolge melden. Seit 0.9.12 behandelt auch **Regler & Boost** solche Listen beim Prüfen und Rücklesen als gleich. Eine tatsächlich geänderte Auswahl macht eine offene Regler-Vorschau weiterhin ungültig.

Die Auswahl stammt ausschließlich aus `windowOpenMode.externalAvailableSensors` der [FRITZ!OS-REST-Schnittstelle](https://fritz.support/resources/SmarthomeRestApiFRITZOS85.html). Bei unbekannten Feldern der Fenstererkennung, fehlenden oder mehrdeutigen Namen, nicht erreichbaren Kontakten oder einem Sonderbetrieb bleibt die Ansicht schreibgeschützt. Die Integration sendet nur `sensorMode` und bei externer Erkennung die vollständige Auswahl `externalSensorUids`. Der temporäre Fenster-offen-Modus, interne Empfindlichkeit, Heizzeiten, Vorlagen und Temperatursensoren werden nicht geschrieben.

<!-- ha-marketplace:exclude-start -->
## Installation

[![Smart Control Plus in Home Assistant öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=LCSMcNeil&repository=ha-fritz-smart-control-plus&category=integration)

### Marketplace (Home Assistant ab 2026.11)

1. Als Administrator **Einstellungen → Marketplace** öffnen und das Hinzufügen eines Repositories per Link wählen.
2. Falls erforderlich, die GitHub-Verbindung im Marketplace einrichten.
3. `https://github.com/LCSMcNeil/ha-fritz-smart-control-plus` hinzufügen. Falls nach dem Typ gefragt wird, **Integration** auswählen.
4. **FRITZ!Smart Control Plus** öffnen und installieren.

### HACS (Home Assistant 2025.10 bis 2026.10)

1. In HACS im Menü oben rechts **Benutzerdefinierte Repositories** öffnen.
2. Dieselbe Repository-Adresse als **Integration** hinzufügen.
3. **FRITZ!Smart Control Plus** herunterladen.

Nach der Installation Home Assistant normal neu starten. Wer die Integration bereits über HACS installiert hatte, muss sie beim Wechsel zum Marketplace nicht erneut hinzufügen. Die bisherige Konfiguration bleibt erhalten. Der Repository-Link ermöglicht die Installation bereits vor einer öffentlichen Katalogaufnahme.

- [Marketplace-Anleitung von Home Assistant](https://www.home-assistant.io/integrations/marketplace/#custom-repositories)
- [HACS-Anleitung](https://www.hacs.xyz/docs/use/repositories/)

<!-- ha-marketplace:exclude-end -->

## Einrichtung

1. Über **Einstellungen → Geräte & Dienste → Integration hinzufügen** einrichten. Adresse und HTTPS-Port bestätigen. Den automatisch angezeigten SHA-256-Fingerabdruck mit dem Zertifikat der Box über eine bereits vertrauenswürdige Verbindung vergleichen. Nur bei Übereinstimmung bestätigen und anschließend die Zugangsdaten in Home Assistant eingeben. Bei einem Zertifikatswechsel unter **Konfigurieren** beide Fingerabdrücke prüfen. Erst nach Bestätigung und erfolgreichem Abruf der Geräte wird der neue Wert gespeichert. Danach **Konfigurieren** erneut öffnen.
2. Die Geräteübersicht benötigt Smart-Home-Zugriff. Zum Öffnen und Ändern der Pläne verlangt die API die Berechtigung `apps` oder `boxadmin`. Zugangsdaten und HA-Backups vertraulich behandeln. Keine Supportdaten oder Zugangsdaten in Issues veröffentlichen.

**Hinweis zur Prüfversion:** Der aktuelle Entwicklungsstand ist auf dem Hauptbranch verfügbar. Vor einer produktiven Nutzung empfiehlt sich ein Vergleich der angezeigten Einstellungen mit der FRITZ!Box. Für ein späteres Update ist ein Neustart erforderlich.


## Thermostate → Regler & Boost ab 0.9.2

Wähle unter **Thermostate** einen Einzelregler. **Wochenplan** öffnet die gewohnte Ansicht. **Regler & Boost** lädt die Einstellungen frisch von der Box. Wähle eine Karte, ändere die Werte und öffne **Prüfen**. Erst **Speichern** oder **Boost starten** sendet die angezeigte Änderung. Ein Wechsel zu einem anderen Regler verwirft den Entwurf nach Rückfrage.

- **Temperatursensor** zeigt die aktive Quelle. Beim internen Sensor lässt sich der Offset von −5 bis +5 °C in 0,5-Grad-Schritten einstellen. Beim Wechsel zurück auf intern den vorgeschlagenen Wert 0 prüfen. Bei externer Regelung übernimmt der gewählte Sensor die Korrektur. Die Box nennt die zulässigen Kandidaten. Fehlt eine eindeutige Zuordnung oder ist ein Kandidat offline, bleibt die Sensorwahl gesperrt. Fehlt der eingestellte externe Sensor in der Auswahlliste, zeigt das Panel seinen Namen nur bei eindeutiger Zuordnung in der Geräteübersicht. Prüfe die Zuordnung in der FRITZ!Box und lade die Ansicht neu.
- **Boost** läuft ab Bestätigung für die gewählte Dauer. Die Integration übergibt die Endzeit an die Box und kontrolliert sie. Die angezeigte Endzeit folgt der Ortszeit des Browsers. Aktualisiere die Ansicht nach Ablauf mit **↻**. Solange die Box einen aktiven Boost meldet, bleibt die Bearbeitung gesperrt. Prüfe bei fehlender Bestätigung den Zustand direkt in der Box.
- **Sommerbetrieb** setzt einen jährlich wiederkehrenden Zeitraum für Frostschutz. Beim Ausschalten entfernt die Box das Start- und Enddatum.
- **Urlaub** verwaltet bis zu vier jährlich wiederkehrende Zeiträume mit einer gemeinsamen Temperatur von 8 bis 28 °C. Bei leerer Liste und inaktivem Urlaub erkennt der Editor den Temperaturmodus `unknown` als Platzhalter. Beim ersten Hinzufügen schlägt er 16 °C vor. Die Box benötigt die vollständige Liste. Zum Löschen des letzten Zeitraums die leere Liste bestätigen. Bei der Auswahl sind volle Stunden möglich. Die [FRITZ!OS-8.5-Spezifikation](https://fritz.support/resources/SmarthomeRestApiFRITZOS85.yaml) beschreibt den Endtag als eingeschlossen. Plane ihn vollständig ein und prüfe das Ende in der Box. Automatisches Löschen nach einmaligem Urlaub ist laut Spezifikation ohne Funktion.

Zeiträume über den Jahreswechsel sind möglich. Der Editor blockiert Überschneidungen einschließlich des Endtags. Bei unbekannten Zeitformaten bleiben beide Zeitraumkarten schreibgeschützt. Bei Sonderbetrieb, API-Sperre oder unklarem Betriebszustand ist die Ansicht schreibgeschützt. **↻** aktualisiert die Anzeige.

Jede Vorschau ist fünf Minuten gültig und an Benutzer, Box, Gerät und den geprüften Zustand gebunden. Vor der Bestätigung liest die Integration die Konfiguration erneut. Sie sendet höchstens eine Änderung und liest danach bei verzögerter Rückmeldung bis zu dreimal nach. Für diese Funktionen entstehen keine HA-Automationen.

In den [Praxistests](docs/freigabe-1.0.md) mit einem FRITZ!Smart Thermo 302 bestätigte die Box den manuellen Offset, den Wechsel zu einer FRITZ!Smart Energy 200 als Temperaturquelle und die Rückkehr zum internen Sensor. Auch zwei künftige Urlaubszeiträume ließen sich gemeinsam speichern und wieder entfernen. Der Regler kehrte nach fünf Minuten Boost selbstständig zu Eco zurück. Die Integration sendete keinen zweiten Schaltbefehl. Die Rückmeldung der Box bestätigt den Betriebsmodus. Der tatsächliche Heizwasserdurchfluss lässt sich daraus nicht ablesen.

## Bisheriger Dialog für Temperatursensor und Boost ab 0.3.1

Unter **Konfigurieren → Temperatursensor und Boost** einen Regler wählen. Im internen Betrieb erscheint der manuelle Offset, im externen Betrieb der zugeordnete Sensor. Ein Strich steht für fehlende Informationen. Die Zuordnung wird nur gelesen. Der Offset im Supportexport allein zeigt nicht, welcher Sensor die Regelung bestimmt.

**Boost** fordert maximale Heizleistung für 5, 10, 15, 20, 30, 45 oder 60 Minuten an. Erst die bestätigte Vorschau löst einen Schreibversuch aus. Bei gemeldetem Fenster-offen-Modus, aktivem Boost, Urlaub, Sommerbetrieb, API-Sperre oder fehlender Zustandsbestätigung bleibt die Aktion gesperrt. Externe Fensterkontakte außerhalb der Box werden nicht geprüft.

Die Integration übermittelt die absolute Endzeit zusammen mit dem Boost an die FRITZ!Box und liest sie anschließend zurück. Home Assistant muss zum Abschalten keinen zweiten Befehl senden. Die Systemuhren müssen stimmen. Bei einem unklaren Ergebnis den Zustand und das Ende sofort in der FRITZ!Box kontrollieren. Die Rückmeldung bestätigt weder den Durchfluss noch die tatsächliche Abschaltung am Gerät. Vor einem unbeaufsichtigten Einsatz eine kurze Laufzeit vor Ort prüfen.

Die REST-Schnittstelle dokumentiert eine Endzeit für den Sondermodus. Für einen beliebigen Sollwert fehlt diese Zusicherung. Es wird keine Rückstellautomation angelegt.

## Ventildiagnose ab 0.2.0

Unter **Einstellungen → Geräte & Dienste → FRITZ!Smart Control Plus → Konfigurieren → Ventildiagnose · Abrufintervall** stehen 5, 10, 15, 30 oder 60 Minuten und **Nur manuell** zur Auswahl. Die Einstellung gilt pro Box und wirkt ohne Neustart. Ohne Auswahl bleiben 15 Minuten voreingestellt. Die allgemeine Abfrageoption von Home Assistant für die Integration eingeschaltet lassen, damit Sensoren und Knopf geladen werden.

- Der Knopf **Ventildiagnose aktualisieren** unter den Entitäten der Integration startet einen gemeinsamen lokalen Supportexport für alle Regler der Box. Bei laufendem Export wird kein zweiter gestartet. Die Verarbeitung kann mehrere Minuten dauern. Ein manueller Start setzt den Abstand zum nächsten automatischen Abruf neu.
- **Nur manuell** verhindert auch den automatischen Abruf beim Start von Home Assistant. Ein laufender Export schließt noch ab. Bestehende Werte können veralten. Nach einem Neustart stehen die Messwerte erst nach einem erfolgreichen Abruf zur Verfügung.
- Ein separater Container ist entbehrlich. Ein vorhandener Dienst kann zusätzliche Exporte verursachen. Die Bedienung der Heizpläne ist unabhängig vom Abrufintervall.
- Die Box muss dem eingerichteten Benutzer Zugriff auf die Supportdaten erlauben. Die Datei enthält vertrauliche Informationen. Sie wird zeilenweise im Arbeitsspeicher verarbeitet, weder gespeichert noch an externe Dienste übertragen. Nur die ausgewählten Messwerte gelangen als Sensoren in die HA-Historie. Keine Supportdatei in GitHub hochladen.
- Unter **Geräte & Dienste** das jeweilige Thermostat öffnen. Die neuen Entitäten stehen in der Kategorie **Diagnose**. Die Erkennung gleicht die Geräteübersicht mit der AIN im Supportexport ab, auch wenn Namen doppelt vorkommen. Eine bestehende Gerätezuordnung der Integration `fritzbox` hat Vorrang. Ohne Treffer legt die Integration ein eigenes Gerät an.
- Weitere Thermostate mit unterstütztem Datenformat kommen beim nächsten erfolgreichen Durchlauf hinzu. Nicht erreichbare Regler, fehlende Werte und fehlgeschlagene Abrufe erscheinen als nicht verfügbar. Bei einem eindeutigen Treffer zieht 0.2.1 die eigenen Sensoren zum vorhandenen Gerät um. Ihre bisherigen Entitäts-IDs bleiben erhalten. Leere, unbenutzte Platzhalter der Integration werden dabei abgekoppelt.
- Die Diagnose nutzt ein undokumentiertes Exportformat. Geprüft mit einem Export der FRITZ!Box 6660 Cable unter FRITZ!OS 8.51 mit FRITZ!Smart Thermo 302. Andere Firmwarestände und Modelle können abweichen.

| Sensor | Bedeutung |
| --- | --- |
| Ventilwert (Rohwert) | 0 bis 254, keine Umrechnung in Prozent oder Durchfluss |
| Ventilbewegungen, Motorschritte | Zwei Zähler der Box, Rücksetzungen möglich |
| Letzte Gerätenachricht | Letzte gültige Nachricht, kann andere Daten als die Ventilstellung betreffen |
| TIST | Vom Heizungsregler gemeldetes Feld `tist` |
| Temperaturmeldung | Separater Wert der Temperaturfunktion |
| Temperatur-Offset | Übermittelter Korrekturwert, keine Aussage zum aktiven Regelsensor |
| Solltemperatur (Diagnose) | Wert im Export. Sonderzustände wie Boost bleiben ohne Gradangabe |

Alle Werte sind Momentaufnahmen. Kurze Ventilbewegungen zwischen zwei Abrufen können fehlen. Der Editor lädt die Zeitpläne separat auf Anfrage.

## Erster Test ohne Schreiben

Unter **Geräte & Dienste → FRITZ!Smart Control Plus → Konfigurieren** ein Thermostat auswählen. Alle sieben Tage und beide Temperaturen mit der Box vergleichen. Den Dialog schließen. Das Einrichten und Öffnen sendet keine Heizbefehle. Es entstehen keine Heizungsautomationen.

## Wochenplan ändern

- Den alten Plan vorher sichern, etwa per Screenshot. Die Zeitfenster wiederholen sich jede Woche. Änderungen können sofort wirken.
- In der Wochenübersicht einen Tag wählen. Eine vorhandene Komfortzeit antippen oder **Komfortzeit hinzufügen** wählen. Anfang und Ende in Viertelstunden auswählen. Zeiträume über Mitternacht aufteilen. Direkt anschließende Zeitfenster werden zu einer Phase zusammengefasst.
- **Tag kopieren** übernimmt alle Komfortzeiten des aktuellen Entwurfs für beliebig viele andere Tage. Vorhandene Zeiten dieser Tage werden im Entwurf ersetzt. Ein ganzer Eco-Tag lässt sich ebenfalls kopieren.
- Mit **Zur Wochenübersicht** weitere Tage bearbeiten oder **Änderungen prüfen** wählen. In der Vorschau ohne Haken weitergehen, um zum Entwurf zurückzukehren. Schließen verwirft den Entwurf.
- **Temperaturen & Heizbeginn** zeigt den Haken für adaptiven Heizbeginn, sofern die Box die Einstellung meldet. Der Wert gilt für den gesamten Regler. Beim Kopieren werden nur Zeitfenster übernommen.
- Viertelstunden, maximal vier Wechsel je Richtung und Tag. Die ganze Woche ausschließlich Eco ist im wöchentlichen Timer nicht zulässig. Temperaturen von 8 bis 28 °C in 0,5-Grad-Schritten gelten für alle entsprechenden Phasen des Reglers.
- Vorschau prüfen. Erst ein gesetzter Haken und das Absenden der Bestätigung erlauben einen einzelnen Schreibversuch. Für Zeitänderungen wird die gesamte Wochenliste gesendet. Geänderte Temperaturen werden separat als Felder desselben Aufrufs übermittelt.
- Direkt vorher wird der Plan erneut gelesen, danach mit dem gewünschten Ergebnis verglichen. Keine parallelen Änderungen vornehmen. Zwischen Lesen und Schreiben bleibt ein kurzes Zeitfenster. Bei unklarem Ausgang direkt in der Box prüfen. Kein automatischer Wiederholungsversuch oder Rollback. Die Prüfung bestätigt die gespeicherte Konfiguration, keine Ventilbewegung.

Nur verbundene Einzelregler mit bereits aktivem Wochenplan und regulären Temperaturwerten werden unterstützt. Gruppenpläne sind ausgeschlossen.

## Heizvorlagen ab 0.3.0

Unter **Konfigurieren → Heizvorlagen** eine Vorlage der FRITZ!Box auswählen oder eine Temperaturvorlage erstellen. Für Einzelregler sind feste Sollwerte von 8 bis 28 °C in halben Schritten möglich.

- **Nur speichern** erstellt oder ersetzt eine Festtemperaturvorlage. Die Integration liest das Ergebnis zurück. Bereits vorhandene Verknüpfungen in der Box können die geänderte Vorlage künftig auslösen.
- **Jetzt anwenden** löst die ausgewählte Vorlage nach Bestätigung einmalig aus. Wochenvorlagen ersetzen die Wochenpläne der angezeigten Regler. Die Antwort der Box bestätigt die Annahme des Befehls. Die tatsächliche Umsetzung am Heizkörper separat prüfen.
- Bestehende reine Wochen-, Komfort- und Eco-Vorlagen lassen sich ansehen und anwenden. Im bisherigen Dialog ist die Bearbeitung auf Festtemperaturen beschränkt. Szenarien, gemischte Aktionen, verzögerte Vorlagen und Gruppen sind ausgeschlossen.
- Ohne Haken kehrt die Bestätigung zur Vorschau oder zum Entwurf zurück. Schließen verwirft den Entwurf. Keine automatischen Auslösungen durch diese Integration.

Die Tests des bisherigen Konfigurationsdialogs verwenden simulierte Antworten. Vor dem ersten Anwenden Geräte und Zeiten mit der Box abgleichen. Die [Freigabeliste](docs/freigabe-1.0.md) beschreibt die Praxistests im Panel.

## Kompatibilität

| Funktion | Schnittstelle | Zugriff |
|---|---|---|
| Wochenplan, Komfort, Eco, adaptiver Heizbeginn | configuration/units | Lesen und bestätigt schreiben |
| Sensorquelle und manueller Offset | temperatureOffset | Quelle oder internen Offset nach Bestätigung ändern |
| Boost | boost.enabled und boost.endTime | Bestätigter Start mit Endzeit |
| Heizvorlagen | configuration/templates und overview/templates | Anzeigen, Zeiten oder feste Temperatur speichern, separat anwenden |
| Ventilwerte | Lokaler Supportexport | Lesen |
| Urlaub und Sommerbetrieb am Einzelregler | holidayPeriods und summerPeriod | Zeiträume separat prüfen und bestätigt ersetzen |
| Fenstererkennung | windowOpenMode | Zuordnung lesen und bestätigt ersetzen |
| Bediensperren | onOffInterface | Lokal und über die Oberfläche getrennt wählbar |
| Steckdosen | onOffInterface und timer | Schalten und Zeitschaltung getrennt bestätigen |
| Verbrauch | multimeterInterface, statistics | Lesen |
| Abschaltautomatik | onOffInterface | Regel separat prüfen und bestätigen |
| Gerätefirmware | overview/devices | Lesen |

Ab Home Assistant 2026.3 liegt das lokale Integrationssymbol im Ordner `brand`. Ältere Versionen zeigen eventuell ein Standardsymbol.

## Entwicklung

Mit installiertem Home Assistant im Projektverzeichnis `python -m unittest discover -s tests` ausführen. Die Tests verwenden simulierte Geräte. Keine Netzwerkverbindung zur Box erforderlich.


### Browserprüfung

Der GitHub-Workflow **Panel** testet Chromium und WebKit bei Pushes und Pull Requests. Er simuliert die Antworten von Home Assistant, einschließlich langsamer Abrufe, Verbindungsfehler und eines Benutzerwechsels während einer Vorschau. Die fünf Fenstergrößen reichen von 320 × 640 bis 1440 × 960 Pixel. Diese Prüfung ersetzt keinen Test in der iOS-App mit echter Hardware.

Zum lokalen Nachstellen in einer eigenen Python-Umgebung unter Linux im Projektverzeichnis ausführen.

```bash
python -m pip install playwright==1.62.0
python -m playwright install --with-deps chromium webkit
python -u tests/panel_browser.py
WEBKIT=1 python -u tests/panel_browser.py
```

Mit `PANEL_SHOTS=1` vor dem Chromium-Aufruf entstehen zusätzlich Bildschirmfotos unter `/tmp`. Die Beispiele oben stammen aus `week-390.png` und `week-1440.png`.

Die [Freigabeliste für Version 1.0](docs/freigabe-1.0.md) enthält den Stand der Veröffentlichungsvorbereitung und die offenen Praxistests.
