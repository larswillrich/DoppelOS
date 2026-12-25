#!/bin/zsh -l
# Claude-Code-Sitzung (CLI) im Ablageordner – dort liegen .claude/CLAUDE.md und .mcp.json mit den MCP-Servern „wissen“ und „finanzen“.
# Startet das Menüleisten-Symbol per Rechtsklick → „Claude-Sitzung im Terminal“.
REPO="${0:A:h}"
eval "$(python3 "$REPO"/wissen/pfade.py)"   # REPO, DRIVE, EINGANG, EINGAENGE … aus den Einstellungen (wissen/einstellungen.py)
[[ -n $DRIVE ]] || { echo "Einstellungen nicht lesbar (siehe oben)."; read -r; exit 1; }
cd "$DRIVE" 2>/dev/null || { echo "Ablageordner nicht gefunden: $DRIVE (Cloud-Ordner aktiv? Einstellen: Leitstand → Einstellungen)"; read -r; exit 1; }
CLAUDE="$(command -v claude || echo "$HOME/.local/bin/claude")"
exec "$CLAUDE"
