# FRITZ!Smart Control Plus

**0.3.0 · Testversion für Home Assistant ab 2025.10**

Manueller Wochenplan-Editor für einzelne FRITZ!-Heizkörperregler. Der Plan bleibt in der FRITZ!Box und läuft auch bei ausgeschaltetem Home Assistant weiter. Grundlage ist die [Smart Home REST API für FRITZ!OS 8.5](https://fritz.support/resources/SmarthomeRestApiFRITZOS85.yaml). Seit 0.2.0 kommen automatisch erkannte Diagnosesensoren hinzu.

## Installation über HACS

1. In HACS im Menü oben rechts **Benutzerdefinierte Repositories** öffnen.
2. `https://github.com/LCSMcNeil/ha-fritz-smart-control-plus` als **Integration** hinzufügen.
3. **FRITZ!Smart Control Plus** herunterladen und Home Assistant neu starten.
4. Über **Einstellungen → Geräte & Dienste → Integration hinzufügen** einrichten. Adresse und HTTPS-Port bestätigen. Den automatisch angezeigten SHA-256-Fingerabdruck mit dem Zertifikat der Box über eine bereits vertrauenswürdige Verbindung vergleichen. Nur bei Übereinstimmung bestätigen und anschließend die Zugangsdaten in Home Assistant eingeben. Bei einem Zertifikatswechsel unter **Konfigurieren** beide Fingerabdrücke prüfen. Erst nach Bestätigung und erfolgreichem Abruf der Geräte wird der neue Wert gespeichert. Danach **Konfigurieren** erneut öffnen.
5. Die Geräteübersicht benötigt Smart-Home-Zugriff. Zum Öffnen und Ändern der Pläne verlangt die API die Berechtigung `apps` oder `boxadmin`. Zugangsdaten und HA-Backups vertraulich behandeln. Keine Supportdaten oder Zugangsdaten in Issues veröffentlichen.

## Ventildiagnose ab 0.2.0

**Auch bei bestehenden Installationen** startet nach dem Neustart ein lokaler Hintergrundabruf. Ein separater Container ist für die neuen Sensoren entbehrlich. Ein vorhandener Dienst oder eine REST-Konfiguration läuft unabhängig weiter und verursacht zusätzliche Exporte. Das Update ändert weder Heizpläne noch Dashboards.

- Alle 15 Minuten lädt die Integration für alle Regler zusammen einen normalen Supportexport über HTTPS. Die Erzeugung kann mehrere Minuten dauern. Der Wochenplan-Editor bleibt währenddessen nutzbar.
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

Nur verbundene Einzelregler mit bereits aktivem Wochenplan und regulären Temperaturwerten werden unterstützt. Gruppenpläne und Boost-Steuerung sind im Editor nicht enthalten.

## Heizvorlagen ab 0.3.0

Unter **Konfigurieren → Heizvorlagen** eine Vorlage der FRITZ!Box auswählen oder eine Temperaturvorlage erstellen. Für Einzelregler sind feste Sollwerte von 8 bis 28 °C in halben Schritten möglich.

- **Nur speichern** erstellt oder ersetzt eine Festtemperaturvorlage. Die Integration liest das Ergebnis zurück. Bereits vorhandene Verknüpfungen in der Box können die geänderte Vorlage künftig auslösen.
- **Jetzt anwenden** löst die ausgewählte Vorlage nach Bestätigung einmalig aus. Wochenvorlagen ersetzen die Wochenpläne der angezeigten Regler. Die Antwort der Box bestätigt die Annahme des Befehls. Die tatsächliche Umsetzung am Heizkörper separat prüfen.
- Bestehende reine Wochen-, Komfort- und Eco-Vorlagen lassen sich ansehen und anwenden. Bearbeiten ist für Festtemperaturen verfügbar. Szenarien, gemischte Aktionen, verzögerte Vorlagen und Gruppen sind ausgeschlossen.
- Ohne Haken kehrt die Bestätigung zur Vorschau oder zum Entwurf zurück. Schließen verwirft den Entwurf. Keine automatischen Auslösungen durch diese Integration.

Die Vorlagenfunktion ist mit simulierten Antworten getestet. Vor dem ersten Anwenden Geräte und Zeiten mit der Box abgleichen.

## Entwicklung

Mit installiertem Home Assistant im Projektverzeichnis `python -m unittest discover -s tests` ausführen. Die Tests verwenden simulierte Geräte. Keine Netzwerkverbindung zur Box erforderlich.
