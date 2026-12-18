#!/bin/zsh -l
# Doppelklick: E-Mail-Rückstand (ab mails.nachholen_ab) nachholen, sehr streng: nur Mails mit PDF-/Word-Anhang, und davon behält das Modell
# nur wichtige Dokumente und eigene Scans (eigene Regeln: Einstellungen → Mails).
# Für lange Läufe gebaut: Bei Nutzungslimit wartet das Fenster und macht danach selbst weiter (Mac bleibt wach).
# Jederzeit abbrechbar (Fenster schließen) und fortsetzbar. Die Mails selbst holt ein Skript nur lesend per Gmail-API.
# Code liegt im Repository (Ordner dieses Skripts), gearbeitet wird im Ablageordner aus den Einstellungen (ABLAGE_DRIVE überschreibt ihn).
REPO="${0:A:h}"
eval "$(python3 "$REPO"/wissen/pfade.py)"   # REPO, DRIVE, EINGANG, EINGAENGE … aus den Einstellungen (wissen/einstellungen.py)
[[ -n $DRIVE ]] || { echo "Einstellungen nicht lesbar (siehe oben)."; exit 1; }
cd "$DRIVE" 2>/dev/null || { echo "Ablageordner nicht gefunden: $DRIVE (Cloud-Ordner aktiv? Einstellen: Leitstand → Einstellungen)"; exit 1; }
[[ -n $MAIL_ABRUF ]] || { echo "Das Modul «Mail und Kalender» ist ausgeschaltet (Einstellungen → App und Module)."; exit 1; }
export WISSEN_LLM=claude
export WISSEN_CLAUDE_MODEL=haiku   # günstig für den Massenlauf; unsichere Ablagen prüft Sonnet im zweiten Durchgang nach
WARTEN=1800                        # Sekunden Pause, wenn das Modell nicht erreichbar ist (Nutzungslimit)

warte_auf_modell() {
  until python3 "$REPO"/wissen/llm.py >/dev/null 2>&1; do
    echo "  $(date '+%H:%M') Modell nicht erreichbar (z.B. Nutzungslimit). Nächster Versuch in $((WARTEN / 60)) Minuten …"
    caffeinate -i sleep $WARTEN
  done
}

warte_auf_modell
fehler=0
while true; do
  caffeinate -i python3 "$MAIL_ABRUF" --nachholen --max 100; abruf=$?
  caffeinate -i python3 "$REPO"/scan_sortieren.py --yes --nur-alte-mails; sort=$?
  caffeinate -i ~/.local/share/wissen/venv/bin/python "$REPO"/wissen_aktualisieren.py
  caffeinate -i ~/.local/share/wissen/venv/bin/python "$REPO"/wissen_aktualisieren.py --graph --limit 300
  # sort: 0 = alles einsortiert, 3 = einzelne Dateien bleiben liegen (Hinweis oben), 1 = Modell weg
  if [ "$abruf" -eq 11 ]; then warte_auf_modell; continue; fi             # Nutzungslimit: warten, dann weiter
  if [ "$sort" -eq 1 ]; then warte_auf_modell; fi                         # Einsortieren abgebrochen: ggf. erst Limit abwarten
  if [ "$abruf" -eq 0 ] && [ "$sort" -ne 1 ]; then break; fi              # Rückstand fertig
  if [ "$abruf" -eq 0 ]; then sort_fehler=$((${sort_fehler:-0} + 1)); [ "$sort_fehler" -ge 5 ] && break; continue; fi
  if [ "$abruf" -eq 10 ]; then fehler=0; continue; fi
  fehler=$((fehler + 1))                                                # z.B. Google/Netz: einige Male erneut versuchen
  if [ "$fehler" -ge 5 ]; then break; fi
  echo "  Abruf fehlgeschlagen, neuer Versuch in 10 Minuten …"
  caffeinate -i sleep 600
done
echo
if [ "$abruf" -eq 0 ]; then echo "Rückstand vollständig abgearbeitet."; [ "$sort" -eq 3 ] && echo "Einzelne Dateien liegen noch im Eingang (siehe Hinweise oben)."
else echo "Abgebrochen (Mail-Abruf mehrfach fehlgeschlagen). Später erneut starten, es geht an derselben Stelle weiter."; fi
echo "Protokoll: _System/Mail/mail_log.csv · Fenster mit Enter schließen."
read -r
