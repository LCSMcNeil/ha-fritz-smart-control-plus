# Vorbereitung der Version 1.0

Stand: 0.9.12 (Prüfversion). Diese Liste dokumentiert den Weg zur ersten regulären Veröffentlichung. Die Integration kann bereits über ihren GitHub-Link installiert werden.

## Projekt und Validierung

- [x] Öffentliches, aktives Repository mit MIT-Lizenz
- [x] Eigene Integrations-Domain, Manifest, `hacs.json`, Einrichtung über Home Assistant, lokales Symbol
- [x] Deutsche Anleitung für HACS und Marketplace sowie Bildschirmfotos mit Beispieldaten
- [x] Automatisierte Python-, Chromium- und WebKit-Prüfungen
- [x] HACS- und Hassfest-Prüfungen ohne ausgeschlossene Tests für [0.9.5](https://github.com/LCSMcNeil/ha-fritz-smart-control-plus/actions/runs/53209899186)
- [x] Repository-Beschreibung, Themen und aktivierte Issues auf GitHub geprüft
- [ ] Optional passende Marketplace-Kategorien und Verbindungsart im Manifest prüfen, unter Beachtung der Mindestversion von Home Assistant

## Praxistests

Die automatisierten Tests arbeiten mit simulierten Antworten. Die bestätigten Schreibtests mit echten Geräten sind unten aufgeführt. Schreibfunktionen, die nur mit simulierten Antworten geprüft wurden, brauchen noch eine Freigabe und einen kontrollierten Praxistest. Dabei müssen Soll und Ist getrennt beurteilt werden.

| Bereich | Prüfpunkte |
| --- | --- |
| Wochenplan | Komfortzeiten mehrerer Tage, Kopieren, adaptive Einstellung, Rücklesen und Wiederherstellung |
| Vorlagen | Anlegen, Kopieren, Umbenennen, Bearbeiten, separate Aktivierung und Rücklesen; vorhandene Verknüpfungen beachten |
| Regler | Sensorquelle, Offset, Sommer- und Urlaubszeiträume; begrenzter Boost und tatsächliches Ende ohne Rückstellautomation |
| Fenster | Eindeutige Kontaktzuordnung, Verhalten bei offenem Fenster, Rückkehr zur vorherigen Konfiguration |
| Steckdosen | Schalten, Sperren, Timer und Abschaltautomatik nur an einer geeigneten Testlast |
| Ventildiagnose | Unterstützte Geräte und FRITZ!OS-Versionen, fehlende Exportdaten, Intervall und Aktualisierung nach Neustart |
| Oberfläche | iPhone-App, Desktop, Ladefehler, Zurückwechseln und Verwerfen eines Entwurfs |

Vor schreibenden Tests Ausgangswerte lokal erfassen und den Rückweg klären. Keine privaten Supportdaten im Repository. Eine technisch bestätigte Einstellung ist kein Nachweis der physischen Ventilbewegung oder des Schaltvorgangs.

## Bisher bestätigte Praxistests mit 0.9.4

Die folgenden Prüfungen fanden mit echten Geräten an einer FRITZ!Box 6660 Cable statt. Die ursprüngliche Konfiguration wurde danach zurückgelesen. Die Beispiele enthalten keine personenbezogenen Daten.

| Modell | Firmware | Ergebnis |
| --- | --- | --- |
| FRITZ!Smart Energy 200 | 04.32 | Lokale Bediensperre setzen und zurücknehmen; Relais blieb unverändert. |
| FRITZ!Smart Energy 200 | 04.32 | Aus- und Einschalten getrennt bestätigt; beide Zustände zurückgelesen. |
| FRITZ!Smart Energy 200 | 04.32 | Countdown auf eine Minute gesetzt, abgeschalteten Zustand festgestellt; Timer anschließend deaktiviert und ursprünglichen Schaltzustand wiederhergestellt. |
| FRITZ!Smart Energy 200 | 04.32 | Standby-Abschaltung mit 2 W und 20 Sekunden eingestellt; abgeschalteten Zustand festgestellt; anschließend Regel deaktiviert und ursprünglichen Schaltzustand wiederhergestellt. |
| FRITZ!Smart Thermo 302 | 05.37 | Neue Wochenvorlage für einen Einzelregler einschließlich Sommerbetrieb erstellt, bearbeitet, aktiviert und zurückgelesen. Ausgangsplan über die Vorlage wiederhergestellt. Testvorlage erfolgreich umbenannt und zurückbenannt. |

Für die weiteren Funktionen liegen weiterhin überwiegend synthetische Schreibtests und reale Vorschauen vor. Eine erfolgreich erzeugte Vorschau ersetzt keine bestätigte Änderung. Beim Heizplan wurde die gespeicherte Konfiguration geprüft; eine physische Ventilbewegung war nicht Gegenstand dieses Tests.

### Gespeicherte Tages-, Wochen- und Intervallzeiten

- Bei der FRITZ!Smart Energy 200 mit Firmware 04.32 blieb nach dem Abschalten ein Feld `daily` im Modus `disabled` erhalten. Version 0.9.4 sperrte daraufhin die Timerbearbeitung.
- [x] 0.9.5 prüft gespeicherte Tageszeiten im deaktivierten Modus mit denselben Regeln wie aktive Tageszeiten. Tests decken das Abschalten, erneute Bearbeiten, zwischenzeitliche Änderungen und ungültige Kombinationen ab.
- [x] Mit 0.9.5 an der FRITZ!Smart Energy 200 (04.32) die Tageszeiten gespeichert, den Timer deaktiviert und die erneute Bearbeitbarkeit geprüft. Der Ausgangszustand einschließlich Revision wurde wiederhergestellt.
- [x] Nachkontrolle mit 0.9.5 über das Panel-Protokoll. Die deaktivierte Zeitschaltung ist lesbar und bearbeitbar. Der Vergleich der Testvorlage mit dem FRITZ!Smart Thermo 302 zeigt keine Abweichung bei den sieben Wochentagen und beim Sommerbetrieb.
- [x] 0.9.6 auf einer FRITZ!Smart Energy 200 (04.32) nachgestellt. Beim Wechsel zum Wochenplan meldete die Box zusätzlich Tageszeiten. Nach dem manuellen Abschalten meldete sie weiterhin Wochenzeiten. Die vorherige Version konnte beide Antworten nicht bestätigen. Das Relais blieb eingeschaltet.
- [x] 0.9.7 auf der FRITZ!Smart Energy 200 geprüft. Bei ausgeschalteter Zeitschaltung die gespeicherten Zeiten eingelesen, den Wochenplan geprüft, gespeichert und wieder deaktiviert. Die abschließende Revision entsprach dem Ausgangsstand. Das Relais blieb eingeschaltet.
- [x] 0.9.8 auf der FRITZ!Smart Energy 200 geprüft. Countdown bei gespeicherten Tages- und Wochenzeiten aktiviert, zurückgelesen und wieder deaktiviert. Die Revision entsprach anschließend dem Ausgangsstand.
- [x] 0.9.8 hat auch das Intervall mit beiden gespeicherten Plänen korrekt zurückgelesen. Nach dem Abschalten meldete die Box den Modus `disabled` und zusätzlich `rhythmic`. Die Revision änderte sich und die Timerbearbeitung war gesperrt. Bei beiden Tests war das Relais bei allen Abfragen eingeschaltet. Ein vollständiger zeitlicher Ablauf wurde nicht geprüft.
- [x] 0.9.9 hat die deaktivierte Zeitschaltung mit gespeicherten Tages-, Wochen- und Intervallzeiten erkannt. Countdown und Intervall einzeln geprüft, gespeichert und deaktiviert. Nach jedem Durchlauf entsprach die Revision dem Ausgangsstand. Beide Vorschauen ließen sich anschließend wieder öffnen.
- [x] 0.9.9 mit einer FRITZ!Smart Energy 200 im zeitlichen Ablauf geprüft. Ein Countdown von einer Minute schaltete die Steckdose aus. Das Relais meldete „Aus“ und die gemessene Leistung fiel auf 0 W. Danach direkt auf Intervall mit einer Minute je Phase gewechselt. Die erste Einschaltung erfolgte nach rund zwei Minuten. Anschließend erfasste Home Assistant „Ein → Aus → Ein“ mit jeweils rund 60 Sekunden Abstand. Die Messwerte bestätigten den Wechsel. Zum Abschluss die zuvor gespeicherten Intervallwerte wiederhergestellt und die Zeitschaltung deaktiviert. Relaiszustand und Revision entsprachen dem Ausgangsstand.
- [ ] Weitere Wechsel zwischen den Timermodi an einer geeigneten Testlast prüfen. Die automatisierten Tests für 0.9.6 simulieren alle 20 gerichteten Wechsel und fünf unveränderte Eingaben. Sie können nicht nachweisen, welche inaktiven Felder die jeweilige Firmware beibehält.

### Heizplan und Regler

- [x] 0.9.7 am Einzelregler geprüft. Den Sommerzeitraum um einen Tag verschoben und über die Wochenvorlage wiederhergestellt. Alle sieben Tage, der Sommerbetrieb und die Revision entsprachen dem Ausgangsstand.
- [x] 0.9.9 am Einzelregler geprüft. An zwei Wochentagen jeweils ein zweites Komfortfenster ergänzt und zurückgelesen. Der Vergleich mit der Vorlage erkannte genau diese Tage. Nach Aktivierung der Vorlage stimmten alle sieben Tage, beide Temperaturen, der adaptive Heizbeginn, der Sommerbetrieb und die Revision wieder mit dem Ausgangsstand überein.
- [x] 0.9.9 am FRITZ!Smart Thermo 302 geprüft. Den adaptiven Heizbeginn ausgeschaltet, direkt aus der Box zurückgelesen und wieder eingeschaltet. Alle sieben Tage sowie Komfort- und Eco-Temperatur blieben gleich. Am Ende stimmte auch die Revision mit dem Ausgangsstand überein. Dieser Test prüft die Einstellung. Wann der Regler tatsächlich zu heizen beginnt, wurde nicht gemessen.
- [x] 0.9.9 am FRITZ!Smart Thermo 302 geprüft. Einen Boost für fünf Minuten gestartet und die Endzeit aus der Box zurückgelesen. Während des Boosts blieb die Bearbeitung gesperrt. Der Geräteverlauf in Home Assistant zeigte nach fünf Minuten die Rückkehr zu Eco. Die Box meldete den Boost ohne zweiten Schaltbefehl als beendet. Der Wochenplan und die Revision entsprachen dem Ausgangsstand. Eine neue Vorschau war wieder möglich. Die Ventildiagnose zeigte während des Boosts einen Anstieg auf den Rohwert 254 und eine zusätzliche Ventilbewegung. Die Messwerte treffen zeitversetzt ein. Für die zeitliche Einordnung zählt die Gerätenachricht.
- [x] 0.9.9 am FRITZ!Smart Thermo 302 geprüft. Den internen Offset von 0 auf +0,5 °C und wieder auf 0 °C gestellt. Danach eine FRITZ!Smart Energy 200 als externe Temperaturquelle ausgewählt und zum internen Sensor zurückgekehrt. Die Box bestätigte jeden Schritt. Wochenplan und Revision entsprachen nach beiden Tests dem Ausgangsstand. Geprüft wurde die Zuordnung. Die längerfristige Temperaturregelung mit der externen Quelle bleibt offen.
- [x] 0.9.9 am gleichen Einzelregler geprüft. Zunächst einen zukünftigen Urlaubszeitraum und danach zwei getrennte Zeiträume vor und nach dem Sommerbetrieb gespeichert, ausgelesen und jeweils vollständig entfernt. Nach dem Löschen meldete die Box eine leere Urlaubsliste ohne Temperaturangabe. Sommerbetrieb, Wochenplan und Revision entsprachen dem Ausgangsstand. Der Wechsel in den aktiven Urlaubsmodus wurde nicht ausgelöst.

### Fensterkontakte

- [x] 0.9.9 am Einzelregler geprüft. Bei geschlossenen Fenstern einen vierten Kontakt hinzugefügt, alle vier Namen zurückgelesen und die ursprünglichen drei Kontakte wiederhergestellt. Die Fensteransicht einschließlich ihrer Revision, der Wochenplan und die angezeigten Reglereinstellungen entsprachen dem Ausgangsstand.
- [x] Der Verlauf in Home Assistant zeigte nach der Wiederherstellung, dass der erste geöffnete zugeordnete Kontakt den Fenster-offen-Modus auslöste. Bei zwei gleichzeitig offenen Kontakten blieb der Modus aktiv, bis beide geschlossen waren. Ein weiterer offener Kontakt ohne Zuordnung zu diesem Regler hielt den Modus nicht aktiv.
- [x] Beim gesonderten Öffnen und Schließen des vierten Kontakts reagierte der Regler, dem dieser Kontakt zugeordnet war. Der andere Regler blieb im normalen Betrieb. Geprüft wurde die Meldung der Fenstererkennung. Die tatsächliche Ventilstellung wurde dabei nicht gemessen.
- [x] Die abweichende Reglerrevision mit 0.9.11 in der Simulation nachgestellt. Schon die Reihenfolge der verfügbaren oder der ausgewählten Kontakte änderte den Prüfwert. 0.9.12 vergleicht beide Listen bei gültiger Zuordnung unabhängig von ihrer Reihenfolge. Die ursprüngliche Geräteantwort liegt nicht vor.
- [x] [0.9.12](https://github.com/LCSMcNeil/ha-fritz-smart-control-plus/commit/891ba5da87b384dba67da2adc259269037ce24db) über den Marketplace installiert. Nach einem normalen Neustart waren alle 41 Entitäten wieder verfügbar. Bei geschlossenen Fenstern einem Einzelregler einen vierten Kontakt zugeordnet. Die neue Reglerrevision erkannte die geänderte Auswahl. Nach Rückkehr zu den drei ursprünglichen Kontakten stimmten Fensterzuordnung, Wochenplan, Reglereinstellungen und beide Prüfwerte wieder mit dem Ausgangsstand überein. Das bestätigte eine weitere Abfrage. Die frühere Abweichung trat am Gerät in diesem Durchlauf nicht auf. Eine Änderung der Listenreihenfolge während des Speicherns wurde nur in der Simulation nachgewiesen.

## Freigabe und Katalog

- [ ] Praxistests dokumentieren und offene Fehler bewerten.
- [ ] Versionsnummer, Panel-Dateipfad, Dokumentation und Änderungsübersicht auf 1.0 abstimmen.
- [ ] Alle automatisierten Prüfungen am endgültigen Commit erneut bestehen lassen.
- [ ] Geprüfte Version über den Marketplace installieren, Neustart und Entitäten kontrollieren.
- [ ] Erst nach Freigabe einen vollständigen GitHub-Release veröffentlichen.
- [ ] Als Eigentümer oder wesentlicher Mitwirkender den Eintrag für das Repository in `hacs/default` per Pull Request vorschlagen und das Formular mit Release- und Testlinks ausfüllen.

Eine Katalogaufnahme erfolgt nach Prüfung durch die zuständigen Betreuer. Solange sie aussteht, bleibt die Installation über den Repository-Link möglich.

Referenzen:

- [Anleitung zur Katalogaufnahme](https://contributors.home-assistant.io/marketplace/guides/catalog/)
- [Leitfaden für eigene Integrationen](https://contributors.home-assistant.io/marketplace/guides/integrations/)
- [Repository-Struktur](https://contributors.home-assistant.io/marketplace/reference/repository-structure/)
