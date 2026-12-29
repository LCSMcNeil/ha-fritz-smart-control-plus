# FRITZ!Smart Control Plus

**0.1.4 · Testversion für Home Assistant ab 2025.10**

Manueller Wochenplan-Editor für einzelne FRITZ!-Heizkörperregler. Der Plan bleibt in der FRITZ!Box und läuft auch bei ausgeschaltetem Home Assistant weiter. Grundlage ist die [Smart Home REST API für FRITZ!OS 8.5](https://fritz.support/resources/SmarthomeRestApiFRITZOS85.yaml). Mit simulierten Antworten getestet. Die Prüfung an einer realen Box steht aus.

## Installation über HACS

1. In HACS im Menü oben rechts **Benutzerdefinierte Repositories** öffnen.
2. `https://github.com/LCSMcNeil/ha-fritz-smart-control-plus` als **Integration** hinzufügen.
3. **FRITZ!Smart Control Plus** herunterladen und Home Assistant neu starten.
4. Über **Einstellungen → Geräte & Dienste → Integration hinzufügen** einrichten. Adresse und HTTPS-Port bestätigen. Den automatisch angezeigten SHA-256-Fingerabdruck mit dem Zertifikat der Box über eine bereits vertrauenswürdige Verbindung vergleichen. Nur bei Übereinstimmung bestätigen und anschließend die Zugangsdaten in Home Assistant eingeben. Bei einem Zertifikatswechsel unter **Konfigurieren** beide Fingerabdrücke prüfen. Erst nach Bestätigung und erfolgreichem Abruf der Geräte wird der neue Wert gespeichert. Danach **Konfigurieren** erneut öffnen.
5. Die Geräteübersicht benötigt Smart-Home-Zugriff. Zum Öffnen und Ändern der Pläne verlangt die API die Berechtigung `apps` oder `boxadmin`. Zugangsdaten und HA-Backups vertraulich behandeln. Keine Supportdaten oder Zugangsdaten in Issues veröffentlichen.

**Neu in 0.1.4** – Tagesansicht mit mehreren Komfortzeiten, Mehrfachauswahl beim Kopieren und gemeinsamer Vorschau aller Änderungen.

## Erster Test ohne Schreiben

Unter **Geräte & Dienste → FRITZ!Smart Control Plus → Konfigurieren** ein Thermostat auswählen. Alle sieben Tage und beide Temperaturen mit der Box vergleichen. Den Dialog schließen. Das Einrichten und Öffnen sendet keine Heizbefehle. Es entstehen keine Entitäten oder Automationen.

## Wochenplan ändern

- Den alten Plan vorher sichern, etwa per Screenshot. Die Zeitfenster wiederholen sich jede Woche. Änderungen können sofort wirken.
- In der Wochenübersicht einen Tag wählen. Eine vorhandene Komfortzeit antippen oder **Komfortzeit hinzufügen** wählen. Anfang und Ende in Viertelstunden auswählen. Zeiträume über Mitternacht aufteilen. Direkt anschließende Zeitfenster werden zu einer Phase zusammengefasst.
- **Tag kopieren** übernimmt alle Komfortzeiten des aktuellen Entwurfs für beliebig viele andere Tage. Vorhandene Zeiten dieser Tage werden im Entwurf ersetzt. Ein ganzer Eco-Tag lässt sich ebenfalls kopieren.
- Mit **Zur Wochenübersicht** weitere Tage bearbeiten oder **Änderungen prüfen** wählen. In der Vorschau ohne Haken weitergehen, um zum Entwurf zurückzukehren. Schließen verwirft den Entwurf.
- **Temperaturen & Heizbeginn** zeigt den Haken für adaptiven Heizbeginn, sofern die Box die Einstellung meldet. Der Wert gilt für den gesamten Regler. Beim Kopieren werden nur Zeitfenster übernommen.
- Viertelstunden, maximal vier Wechsel je Richtung und Tag. Die ganze Woche ausschließlich Eco ist im wöchentlichen Timer nicht zulässig. Temperaturen von 8 bis 28 °C in 0,5-Grad-Schritten gelten für alle entsprechenden Phasen des Reglers.
- Vorschau prüfen. Erst ein gesetzter Haken und das Absenden der Bestätigung erlauben einen einzelnen Schreibversuch. Für Zeitänderungen wird die gesamte Wochenliste gesendet. Geänderte Temperaturen werden separat als Felder desselben Aufrufs übermittelt.
- Direkt vorher wird der Plan erneut gelesen, danach mit dem gewünschten Ergebnis verglichen. Keine parallelen Änderungen vornehmen. Zwischen Lesen und Schreiben bleibt ein kurzes Zeitfenster. Bei unklarem Ausgang direkt in der Box prüfen. Kein automatischer Wiederholungsversuch oder Rollback. Die Prüfung bestätigt die gespeicherte Konfiguration, keine Ventilbewegung.

Nur verbundene Einzelregler mit bereits aktivem Wochenplan und regulären Temperaturwerten werden unterstützt. Gruppen, Vorlagen, Boost und Ventildiagnose bleiben außerhalb dieser Version. Ein vorhandener Ventildienst kann unabhängig weiterlaufen.

## Entwicklung

Mit installiertem Home Assistant im Projektverzeichnis `python -m unittest discover -s tests` ausführen. Die Tests verwenden simulierte Geräte. Keine Netzwerkverbindung zur Box erforderlich.
