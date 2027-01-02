# FRITZ!Smart Control Plus

## 0.9.12 · Prüfversion

- Regler & Boost prüft die verfügbaren und die zugeordneten Fensterkontakte unabhängig von ihrer Reihenfolge. Das gilt vor dem Speichern und beim anschließenden Rücklesen. Andere Kontakte, ein geänderter Modus oder abweichende Einstellungen lösen weiterhin einen Konflikt aus.
- Der administrative Leseaufruf `regulator_read` liefert mit `include_source: true` zur Diagnose zusätzlich `sourceRevision` nach dem Verfahren von 0.9.11. Für Änderungen gilt ausschließlich `revision`.

## 0.9.11 · Prüfversion

- Beim Start und beim Neuladen holt das Panel die Liste der FRITZ!Boxen und die gewählte Ansicht in einer Anfrage an Home Assistant.
- Regler & Boost zeigt vorhandene Werte schon während der Live-Abfrage an. Erst nach der Aktualisierung kannst du Einstellungen ändern.
- Während ein Raum lädt, kannst du direkt einen anderen wählen. Beim schnellen Zurückwechseln teilt das Panel eine noch laufende Leseanfrage für dieselbe Ansicht bis zu zwei Sekunden lang. Die zuletzt gewählte Ansicht bleibt sichtbar.

## 0.9.10 · Prüfversion

- Das Panel nutzt die Anmeldung für aufeinanderfolgende Lesezugriffe bis zu 30 Sekunden nach dem letzten Abruf und höchstens zwei Minuten lang. Bei einem Benutzerwechsel oder einer geänderten Verbindung beginnt eine neue Sitzung.
- Beim Wechsel vom Wochenplan zu den Fensterkontakten kann die zusätzliche Anfrage entfallen. Beide Ansichten verwenden dieselben Gerätedaten. Regler und Steckdosen werden weiterhin live abgefragt.
- Prüfungen, Schreibvorgänge und Diagnosen behalten eigene Sitzungen. Bei einer unterbrochenen Verbindung wird nur ein Leseabruf auf einer weiterverwendeten Verbindung erneut versucht.

## 0.9.9 · Prüfversion

- Die FRITZ!Box kann beim Abschalten die beiden Minutenwerte des Intervalls behalten. Die Integration erkennt vollständige, gültige Intervallzeiten als gespeicherten Plan, wenn die Box einen anderen Modus meldet.
- Für aktive und gespeicherte Intervalle gelten dieselben Grenzen von 1 bis 720 Minuten je Phase. Änderungen an einer der Zeiten machen eine offene Vorschau ungültig. Zusätzliche Countdown-Regeln bleiben gesperrt.

## 0.9.8 · Prüfversion

- Bei Countdown und Intervall bleiben gültige Tages- und Wochenzeiten der Box lesbar. Die Integration meldet die Namen der gespeicherten Pläne und übermittelt beim Speichern nur die gewählte Regel.
- Tests prüfen das erneute Abschalten, Änderungen zwischen Vorschau und Bestätigung sowie die Sperre bei ungültigen Plänen oder gleichzeitig gemeldeten Countdown- und Intervallregeln.

## 0.9.7 · Prüfversion

- Bei deaktivierter Zeitschaltung und beim Wechsel zwischen Tages- und Wochenplan darf die Box gültige Zeiten beider Pläne behalten. Die Integration prüft beide und übermittelt nur den gewählten Modus mit seinen aktiven Zeiten.
- Ändert sich ein gespeicherter Plan nach der Vorschau, verfällt die Bestätigung. Fehlerhafte oder unbekannte Zusatzdaten sperren die Bearbeitung weiterhin. Auch dann zeigt das Panel an, wenn die Box die Zeitschaltung als ausgeschaltet meldet.

## 0.9.6 · Prüfversion

- Der Steckdosen-Editor zeigt vor der Vorschau an, welche Schaltzeiten doppelt belegt sind oder zweimal hintereinander ein- oder ausschalten. Die Prüfung umfasst den Wechsel von Sonntag auf Montag.
- Bei identischen Tageszeiten sowie leeren oder ungültigen Minutenangaben für Countdown und Intervall bleibt der Entwurf zur Korrektur offen. Die Prüfung in Home Assistant bleibt bestehen.
- Automatisierte Tests prüfen alle Wechsel zwischen deaktivierter Zeitschaltung, Wochenplan, Tagesplan, Intervall und Countdown mit simulierten Geräten.

## 0.9.5 · Prüfversion

- Die Timerbearbeitung bleibt verfügbar, wenn die Box bei deaktivierter Zeitschaltung ein gültiges Paar aus täglicher Ein- und Ausschaltzeit speichert. Die Prüfung berücksichtigt auch Änderungen dieser Zeiten zwischen Vorschau und Bestätigung.
- Unbekannte Zusatzfelder, unvollständige Tageszeiten und Kombinationen mit anderen aktiven Timermodi bleiben gesperrt.

## 0.9.4 · Prüfversion

- Beim Laden von Geräteansichten bleibt der Wechsel zwischen Bereichen möglich. Verspätete Antworten und Fehler verlassen die aktuell gewählte Ansicht unverändert. Die Navigation bleibt bei Prüfungen und Schreibvorgängen gesperrt.
- Auf dem Handy belegen die fünf Bereiche zwei Zeilen. „Als Vorlage speichern“ steht bei den Speicheraktionen unter dem Wochenplan.
- Nach einem Benutzerwechsel verwirft das Panel ausstehende Vorschauen. Widerspricht das mitgesendete Ziel der Bestätigung, verwirft die Integration das Ticket.
- Neue Tests für gleichzeitige Bestätigungen, Benutzerwechsel und die Versionsangaben des Panels. Die Browserprüfung läuft in GitHub Actions mit Chromium und WebKit. Die Anleitung zeigt beide Bildschirmgrößen mit Beispieldaten.

## 0.9.3 · Prüfversion

- Wochenvorlagen direkt vom Regler übernehmen, Sommerbetrieb mitnehmen und Sonderwochen im grafischen Editor vorbereiten.
- Festtemperaturvorlagen für einen oder mehrere Einzelregler im Panel anlegen.
- Bearbeitbare Wochen- und Festtemperaturvorlagen kopieren und umbenennen. Die Vorschau nennt alle Regler und zeigt den Inhalt. Speichern und Aktivieren bleiben getrennt.
- Bei konkurrierenden Änderungen verfällt die Bestätigung. Nach dem Speichern kontrolliert die Integration die Antwort der Box ohne erneuten Schreibversuch.

## 0.9.2.1 · Prüfversion

- **Sommerbetrieb und Urlaub** bleiben bei einer leeren Urlaubsliste lesbar und bearbeitbar, wenn die Box den Temperaturmodus `unknown` meldet und kein Urlaub aktiv ist. Für den ersten Urlaub muss eine gültige Temperatur vorliegen. Die Prüfung vor dem Speichern berücksichtigt weiterhin die unveränderten Originaldaten.
- **Temperatursensor** zeigt an, wenn die Box einen externen Sensor verwendet, der in ihrer Auswahlliste fehlt. Bei eindeutiger Zuordnung in der Geräteübersicht erscheint sein Name. Die Sensorwahl bleibt in diesem Fall gesperrt.

## 0.9.2 · Prüfversion

- **Thermostate → Regler & Boost** ergänzt den Wochenplan um die Sensorwahl, den manuellen Offset für den internen Sensor und einen zeitlich begrenzten Boost mit Endzeit in der FRITZ!Box.
- Sommerbetrieb und bis zu vier jährliche Urlaubszeiträume können pro Einzelregler bearbeitet werden. Die Vorschau zeigt alle Zeiträume der jeweiligen Funktion. Die Prüfung berücksichtigt Überschneidungen über den Jahreswechsel.
- Eine Bestätigung gilt für genau eine Änderung. Die Integration prüft den Gerätestand erneut und kontrolliert die Antwort der Box. Bei unklarer Rückmeldung wiederholt sie keinen Schreibbefehl.

## 0.9.1 · Prüfversion

- Der erste Reiter heißt **Thermostate**. Das Panel merkt sich die letzte Auswahl je Ansicht und Box.
- Geräteliste und erste Details teilen sich eine Anmeldung. Doppelte Abfragen der Geräteübersicht innerhalb desselben Aufrufs entfallen. Beim Zurückwechseln zeigt das Panel kürzlich geladene Daten mit Zeitangabe. Vor Änderungen bleiben die Prüfungen direkt an der Box erhalten.
- Die Ventildiagnose unterstützt Intervalle von 5, 10, 15, 30 oder 60 Minuten und einen rein manuellen Betrieb. Ein neuer Knopf startet einen Abruf pro Box. Die Voreinstellung bleibt bei 15 Minuten.

## 0.9.0 · Prüfversion

- **Mit Reglern vergleichen** zeigt je Regler, welche Wochentage und Sommerzeiten eine Vorlage ändern würde. Bei einer Festtemperatur zeigt der Vergleich den aktuellen Sollwert, sofern die Box ihn eindeutig meldet.
- Das Panel kennzeichnet geprüfte Kombinationen aus Wochenplan und Sommerbetrieb als vollständig lesbar. Der bisherige Einrichtungsdialog behält seinen engeren Funktionsumfang.
- Bei doppelten Gerätekennungen, mehrdeutigen Reglernamen oder ungültigen Sommerzeiträumen bleibt die betroffene Vorlage im Panel vor Änderungen geschützt.
- Vor der Aktivierung werden Vorlage und Regler erneut geprüft. Bei verzögerten Antworten liest die Integration höchstens zweimal nach. Sie wiederholt den Schaltbefehl nie automatisch. Unerwartete Änderungen am Wochenplan verhindern auch bei Festtemperaturvorlagen eine Erfolgsbestätigung.

## 0.8.2 · Prüfversion

- Bei ausgeschalteter Abschaltautomatik dürfen Wattgrenze und Dauer in der Geräteantwort fehlen. Zum Aktivieren müssen beide Werte eingegeben und bestätigt werden. Ungültige Eingaben bleiben beim Wechsel der Regel gesperrt.
- Der Timer-Editor erkennt deaktivierte Sonnenzeiten mit gespeicherten Standortdaten. Geänderte Ortsangaben verhindern die Bestätigung. Koordinaten werden weder im Panel ausgegeben noch in den Schaltbefehl übernommen.
- Aktive Sonnenzeiten, unbekannte Felder und widersprüchliche Abschaltregeln bleiben geschützt.

## 0.8.1 · Prüfversion

- Die Steckdosenansicht erklärt, wenn die Box zusätzliche Sonnenzeiten meldet. Bei gesperrten Regeln liefert die Admin-Abfrage eine begrenzte Diagnose der bekannten Zeit- und Abschaltfelder. Sie ändert keine Einstellungen.

## 0.8.0 · Prüfversion

- **Firmware** zeigt pro Gerät Modell, Version, Erreichbarkeit und den Update-Status der Box. Fehlende Angaben werden ausdrücklich gekennzeichnet. Die Ansicht startet keine Updates.
- **Steckdosen** unterstützt tägliche Schaltzeiten und wiederkehrende Intervalle sowie eine separat bestätigte Abschaltautomatik für kompatible Geräte. Unklare Konfigurationen bleiben schreibgeschützt.
- Der Messverlauf zeigt Mittelwert oder Summe der vorhandenen Werte und macht Datenlücken sichtbar.

## 0.7.2 · Prüfversion

- Das Menü heißt **Smart Control+**. Wochenplan, Fenster, Vorlagen und Steckdosen bleiben über den bisherigen Link erreichbar.
- Nach dem Schalten prüft die Integration verzögerte Rückmeldungen erneut. Sie sendet den Schaltbefehl nur einmal und prüft auch bisher unbekannte Zeitplaneinstellungen auf Änderungen.
- Bei fehlenden, unvollständigen oder nicht unterstützten Zeitplandaten erklärt das Panel, warum sich die Zeitschaltung nicht bearbeiten lässt.

## 0.7.1 · Prüfversion

- Beide Bediensperren einer einzelnen Steckdose lassen sich getrennt ansehen und ändern. Der Dialog zeigt vor der Bestätigung den Gerätenamen und die bisherigen und neuen Werte.
- Der eigene Admin-Befehl akzeptiert keine Schalt- oder Zeitplanfelder. Eine ausstehende Bestätigung ist an Benutzer, Gerät und geprüften Stand gebunden.
- Tests prüfen unter anderem widersprüchliche Angaben, Geräteaustausch, gesperrte Relais und den unveränderten Schaltzustand nach der Änderung.

## 0.7.0 · Prüfversion

- Unter **Heizpläne → Steckdosen** stehen Schaltzustand, Verbrauch, Messwerte, Verlauf und Informationen zur Abschaltautomatik. Details werden auf Abruf geladen.
- Manuelles Schalten, Wochenzeiten und Countdown verwenden getrennte Vorschauen mit Bestätigung und anschließender Prüfung in der Box.
- Gesperrte, mehrdeutige und nicht erreichbare Geräte erhalten keine Schreibbefehle. Unbekannte Zeitschaltungen bleiben erhalten.
- Automatisierte Tests verwenden simulierte Geräte. Die Bestätigung des Schreibwegs an einer echten Steckdose steht aus.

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
