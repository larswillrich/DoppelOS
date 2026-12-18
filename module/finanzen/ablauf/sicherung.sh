#!/bin/zsh
# Nächtliche Sicherung (sicherung/sicherung.sh): Datenbank und Rohdaten-Archiv der Finanz-App → _System/Finanzen/, nur wenn geändert.
DIENST="${0:A:h:h}/dienst"
DATEN="$HOME/.local/share/PersonalAccountManager"
BAK="$DRIVE/_System/Finanzen/finance-backup.sqlite"
if [[ ! -f "$BAK" || "$DATEN/finance.db" -nt "$BAK" || -n $(find "$DATEN/archive" -type f -newer "$BAK" 2>/dev/null | head -1) ]]; then
  ( cd "$DIENST" && .venv/bin/python -m app.cli backup >/dev/null ) && echo "gesichert"
else
  echo "unverändert"
fi
