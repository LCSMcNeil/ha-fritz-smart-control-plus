# FRITZ!Smart Control Plus

## 0.5.4

- Nach dem Speichern einer Vorlage liest die Integration bei einer veralteten Antwort oder einem vorübergehenden Verbindungsfehler bis zu zweimal erneut. Sie sendet den Schreibbefehl nur einmal.
- Die Prüfung berücksichtigt eine geänderte Reihenfolge der Aktionen und Geräte sowie leere Urlaubsangaben. Sie vergleicht weiterhin alle Wochentage, den Sommerbetrieb und die Zielgeräte.
- Auf neueren Home-Assistant-Versionen bleiben die Geräte der FRITZ!Box-Integration zugeordnet. Die Ventilsensoren werden mit diesen Geräten verknüpft.
- Speichern und Aktivieren bleiben getrennte Schritte mit eigener Bestätigung.

Die automatisierten Tests verwenden simulierte Geräte. Die tatsächliche Übernahme einer aktivierten Vorlage hängt von der FRITZ!Box und den verbundenen Reglern ab.
