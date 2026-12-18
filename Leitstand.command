#!/bin/zsh -l
# Doppelklick: startet den Leitstand (lokale Website über Wissensdatenbank und Knowledge Graph) und öffnet den Browser.
# Läuft nur auf diesem Mac (127.0.0.1). Fenster schließen beendet ihn. Code: leitstand/ im Repository
# Code liegt im Repository (Ordner dieses Skripts), gearbeitet wird im Ablageordner aus den Einstellungen (ABLAGE_DRIVE überschreibt ihn).
REPO="${0:A:h}"
eval "$(python3 "$REPO"/wissen/pfade.py)"   # REPO, DRIVE, EINGANG, EINGAENGE … aus den Einstellungen (wissen/einstellungen.py)
[[ -n $DRIVE ]] || { echo "Einstellungen nicht lesbar (siehe oben)."; exit 1; }
if launchctl print "gui/$UID/$KENNUNG.leitstand" >/dev/null 2>&1; then exec open http://127.0.0.1:8787/; fi
cd "$DRIVE" 2>/dev/null || cd "$REPO"   # ohne Ablage öffnet sich die Einrichtung
exec ~/.local/share/wissen/venv/bin/python "$REPO"/leitstand/server.py --oeffnen
