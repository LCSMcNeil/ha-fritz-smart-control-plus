# FRITZ!Smart Control Plus

## 0.6.0 · Prüfversion

- Unter **Heizpläne → Fenster** zeigt jeder Einzelregler seine aktuelle Fenstererkennung. Die Auswahl der externen Kontakte kommt von der FRITZ!Box.
- Entwurf, Vorher-Nachher-Vergleich und Bestätigung gelten jeweils für einen Regler. Änderungen an der Zuordnung oder den verfügbaren Kontakten erfordern eine neue Vorschau.
- Die Tests verwenden simulierte Antworten und Geräte. Das Verhalten an echter Hardware ist noch offen.

## 0.5.4

- Nach dem Speichern einer Vorlage liest die Integration bei einer veralteten Antwort oder einem vorübergehenden Verbindungsfehler bis zu zweimal erneut. Sie sendet den Schreibbefehl nur einmal.
- Die Prüfung berücksichtigt eine geänderte Reihenfolge der Aktionen und Geräte sowie leere Urlaubsangaben. Sie vergleicht weiterhin alle Wochentage, den Sommerbetrieb und die Zielgeräte.
- Auf neueren Home-Assistant-Versionen bleiben die Geräte der FRITZ!Box-Integration zugeordnet. Die Ventilsensoren werden mit diesen Geräten verknüpft.
- Speichern und Aktivieren bleiben getrennte Schritte mit eigener Bestätigung.

Die automatisierten Tests verwenden simulierte Geräte. Die tatsächliche Übernahme einer aktivierten Vorlage hängt von der FRITZ!Box und den verbundenen Reglern ab.
