#!/bin/zsh
# Nächtliche Sicherung in die Ablage (LaunchAgent <Kennung>.sicherung, täglich 3:15; verpasste Läufe holt macOS
# beim Aufwachen nach). Gesichert wird nur, was sich seit der letzten Sicherung geändert hat:
#   - Wissensdatenbank + Knowledge Graph (index.sqlite) → _System/Wissen/index-backup.sqlite
#   - je eingeschaltetes Modul, was es in modul.json unter «sicherung» nennt, z.B. Finanzen → _System/Finanzen/,
#     Gesundheit verschlüsselt → _System/Gesundheit/
#   - eigene Einstellungen und Regeln (Wörter; von den Modulen z.B. Händler, Lohn-Layouts) → _System/Einstellungen/; Zugangsdaten sind keine darin
# Protokoll: ~/.local/share/wissen/sicherung.log
REPO="${0:A:h:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
eval "$(python3 "$REPO"/wissen/pfade.py)"
log() { print -r -- "$(date '+%Y-%m-%d %H:%M:%S')  $*" }

if [[ ! -d "$DRIVE/_System" ]]; then
  log "Drive nicht verfügbar ($DRIVE) – übersprungen"; exit 1
fi

# Wissensdatenbank + Knowledge Graph
if ergebnis=$("$HOME/.local/share/wissen/venv/bin/python" - "$REPO" 2>&1 <<'PY'
import sys, os
sys.path.insert(0, os.path.join(sys.argv[1], "wissen"))
import wissen as W
if W.backup_veraltet():
    W.backup(W.connect()); print("gesichert")
else:
    print("unverändert")
PY
); then log "Wissen ${ergebnis##*$'\n'}"
else log "Wissen: Sicherung FEHLGESCHLAGEN: ${ergebnis##*$'\n'}"; fehler=1; fi

# Module (module/<id>/modul.json → sicherung): je Modul ein Befehl, nur wenn seine Daten existieren; letzte Zeile = Ergebnis
export DRIVE
while IFS= read -r zeile; do
  [[ -n $zeile ]] || continue
  eval "$(python3 - "$zeile" <<'PY'
import json, shlex, sys
b = json.loads(sys.argv[1])
print(f"NAME={shlex.quote(b['name'])} WENN={shlex.quote(b['wenn'])} ORDNER={shlex.quote(b['ordner'])}")
print("BEFEHL=(" + " ".join(map(shlex.quote, b["befehl"])) + ")")
PY
)"
  [[ -z $WENN || -e $WENN ]] || continue
  if ergebnis=$(cd "$ORDNER" && "${BEFEHL[@]}" 2>&1 </dev/null); then log "$NAME ${ergebnis##*$'\n'}"
  else log "$NAME: Sicherung FEHLGESCHLAGEN: ${ergebnis##*$'\n'}"; fehler=1; fi
done < <(python3 "$REPO"/wissen/module.py sicherung)

# Eigene Einstellungen und Regeln: klein, lokal und nirgends sonst vorhanden
mkdir -p "$DRIVE/_System/Einstellungen"
EIGENE=(~/.local/share/doppelos/*.(json|txt|jpg)(N))
while IFS= read -r p; do [[ -n $p && -e $p ]] && EIGENE+=("$p"); done < <(python3 "$REPO"/wissen/module.py eigene_dateien)
if (( ! $#EIGENE )) || rsync -rt --exclude __pycache__ "${EIGENE[@]}" "$DRIVE/_System/Einstellungen/"; then log "Einstellungen gesichert"
else log "Einstellungen: Sicherung FEHLGESCHLAGEN"; fehler=1; fi

exit ${fehler:-0}
