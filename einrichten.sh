#!/bin/zsh
# Richtet DoppelOS auf diesem Mac ein oder baut es neu: Programme, Python-Umgebungen (Kern und Module), Dienste, Menüleisten-App, nächtliche Sicherung.
# Mehrfach aufrufbar; Vorhandenes bleibt. Persönliches (Name, Ordner, Zugänge) fragt danach die Website ab.
set -e
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
VENV=~/.local/share/wissen/venv
[[ -d .git ]] && git config core.hooksPath .githooks      # vor jedem Push: Prüfung auf Persönliches (.githooks/pre-push)

if ! xcode-select -p >/dev/null 2>&1; then
    xcode-select --install || true
    echo "Die Entwicklerwerkzeuge von Apple fehlen. Das Fenster zur Installation ist offen; starte dieses Skript danach nochmals."; exit 1
fi
if ! command -v brew >/dev/null; then
    echo "Homebrew fehlt: https://brew.sh installieren, dann dieses Skript nochmals starten."; exit 1
fi
command -v uv >/dev/null || brew install uv
command -v pdftotext >/dev/null || brew install poppler
[[ -x $VENV/bin/python ]] || uv venv --python 3.13 "$VENV"
"$VENV/bin/python" -c "import mcp, olefile, segno, sqlite_vec, yaml" 2>/dev/null || uv pip install --python "$VENV/bin/python" -r pyproject.toml
EINSTELLUNGEN=$("$VENV/bin/python" wissen/pfade.py); eval "$EINSTELLUNGEN"     # APP, KENNUNG, VENVS (eigene Umgebungen der Module)
for d in "${VENVS[@]}"; do [[ -x $d/.venv/bin/python ]] || (cd "$d" && uv sync --locked); done

"$VENV/bin/python" menueleiste/dienste.py --installieren
./sicherung/installieren.sh
command -v claude >/dev/null || echo "Claude Code fehlt noch: Ohne es sortiert $APP nichts ein. Den Befehl dazu zeigt die Einstellungsseite."

if ! "$VENV/bin/python" -c "import sys; sys.path.insert(0, 'wissen'); import einstellungen as E; sys.exit(not E.laden()['eingerichtet'])"; then
    for i in {1..60}; do curl -fs -o /dev/null http://127.0.0.1:8787/api/profil && break; sleep 1; done
    open "http://127.0.0.1:8787/#/einstellungen"
    echo "Weiter geht es im Browser: Name, Ablageordner und Abholordner angeben."
fi
