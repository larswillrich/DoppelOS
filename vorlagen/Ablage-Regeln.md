# Ablage-Regeln (Quelle der Wahrheit für den Scan-Sortierer)

Diese Datei steuert, wohin `scan_sortieren.py` neue Dateien legt und wie sie heißen. Änderungen wirken beim nächsten Lauf.
Zielpfade sind relativ zur Ablage und beginnen mit {{BEREICHE}}. Ergänze hier deine eigenen Regeln, je konkreter, desto besser.

## Grundregeln
- Eine Datei, ein Ort. Thema zuerst, dann Land oder Jahr.
- Bestehende Ordner bevorzugen (die aktuelle Ordnerliste wird beim Lauf mitgegeben).
- Neue Unterordner nur nach vorhandenem Muster, z.B. eine neue Reise `<YYYY_Ziel>`, ein neuer Arbeitgeber oder eine neue Bank mit ihrem Namen.
- Steuerunterlagen nach Steuerjahr, Lohnabrechnungen beim Arbeitgeber, Versicherungspolicen bei der Versicherungsart.
- Unsicher → trotzdem den plausibelsten Ort wählen und niedrige confidence angeben. `00_Inbox` ist kein Ziel.
  Nur ohne jeden Anhaltspunkt: `{{BEREICH}}/99_Archive/Nicht erkennbar`.

## E-Mails und Anhänge
- Antworten im selben Mailverlauf und Anhänge gehören an denselben Ort wie die Mail; das Thema der Mail entscheidet.

## Vorgänge (mehrere Dateien zum selben Thema in einem Lauf)
- Rechnung und Zahlungsbeleg, Antrag und Bestätigung, Brief und Antwort gehören in denselben Ordner: den des Vorgangs, nicht den der Bank.
- Zusammengehörig heißt: gleicher Betrag, gleiche Referenz-, Vertrags- oder Kontonummer. Dieselbe Bank allein reicht nicht.

## Dateinamen
Schema: `YYYY-MM-DD_Dokumenttyp_Absender[_Person].ext`
- Datum = Dokumentdatum aus dem Inhalt. Nur Monat bekannt → `YYYY-MM`, nur Jahr → `YYYY`.
- Dokumenttyp kurz, z.B. Rechnung, Vertrag, Kündigung, Bescheid, Police. Absender = Organisation in Kurzform.
- Person nur, wenn es nicht {{RUFNAME}} ist. Wörter mit `-`, Teile mit `_`, keine Leerzeichen, höchstens rund 80 Zeichen, Endung unverändert (klein).
