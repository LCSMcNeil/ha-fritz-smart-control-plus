# Vorbereitung der Version 1.0

Stand: 0.9.4. Diese Liste dokumentiert den Weg zur ersten regulären Veröffentlichung. Die Integration kann bereits über ihren GitHub-Link installiert werden.

## Projekt und Validierung

- [x] Öffentliches, aktives Repository mit MIT-Lizenz
- [x] Eigene Integrations-Domain, Manifest, `hacs.json`, Einrichtung über Home Assistant, lokales Symbol
- [x] Deutsche Anleitung für HACS und Marketplace sowie Bildschirmfotos mit Beispieldaten
- [x] Automatisierte Python-, Chromium- und WebKit-Prüfungen
- [x] HACS- und Hassfest-Prüfungen ohne ausgeschlossene Tests für 0.9.4
- [ ] Repository-Beschreibung, Themen und aktivierte Issues in den GitHub-Einstellungen abschließend prüfen
- [ ] Optional passende Marketplace-Kategorien und Verbindungsart im Manifest prüfen, unter Beachtung der Mindestversion von Home Assistant

## Praxistests

Die automatisierten Tests arbeiten mit simulierten Antworten. Die installierte Integration wurde bereits lesend auf einem realen System geprüft. Schreibfunktionen, die nur mit simulierten Antworten geprüft wurden, brauchen noch eine Freigabe und einen kontrollierten Praxistest. Dabei müssen Soll und Ist getrennt beurteilt werden.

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

### Offener Kompatibilitätsfehler vor 1.0

- FRITZ!Smart Energy 200, Firmware 04.32: Die tägliche Zeitschaltung lässt sich speichern und zurücklesen. Beim anschließenden Deaktivieren meldet die Box den Modus `disabled`, liefert aber weiterhin ein nicht leeres Feld `daily`. Die Integration meldet daraufhin `timerInfo.status = additional`, `mode = disabled`, `fields = ["daily"]`, und bietet keine Timerbearbeitung mehr an. Der Schaltzustand blieb eingeschaltet, die Abschaltautomatik deaktiviert und beide Bediensperren offen. Die ursprüngliche Rohkonfiguration konnte so nicht vollständig wiederhergestellt werden.
- Vor 1.0 die Behandlung solcher gespeicherten, inaktiven Tageszeiten im Parser und bei der Rückleseprüfung untersuchen. Bekannte inaktive Werte dürfen nur nach strenger Strukturprüfung akzeptiert werden. Unbekannte oder aktive Zusatzfunktionen müssen weiterhin gesperrt bleiben. Regressionstest für täglicher Timer → deaktiviert mit verbleibendem Tagesfeld ergänzen. Anschließend die Wiederherstellung sowie Wechsel zwischen weiteren Timermodi an echter Hardware prüfen.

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
