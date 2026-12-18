#!/bin/zsh -l
# Claude-Sitzung, die deine To-dos für Claude abarbeitet (Liste: Leitstand #/todos, Daten: wissen/todos.py).
# Startet das Menüleisten-Symbol per Rechtsklick → „To-dos von Claude abarbeiten lassen“. Läuft sichtbar im Terminal mit den
# üblichen Rückfragen von Claude Code.
REPO="${0:A:h}"
eval "$(python3 "$REPO"/wissen/pfade.py)"   # REPO, DRIVE, EINGANG, EINGAENGE … aus den Einstellungen (wissen/einstellungen.py)
[[ -n $DRIVE ]] || { echo "Einstellungen nicht lesbar (siehe oben)."; read -r; exit 1; }
cd "$DRIVE" 2>/dev/null || { echo "Ablageordner nicht gefunden: $DRIVE (Cloud-Ordner aktiv? Einstellen: Leitstand → Einstellungen)"; read -r; exit 1; }
CLAUDE="$(command -v claude || echo "$HOME/.local/bin/claude")"
exec "$CLAUDE" "Arbeite meine offenen To-dos für Claude ab: todo_liste(wer=\"claude\") im MCP wissen, nacheinander in der gelieferten Reihenfolge; Punkte mit Status rueckfrage überspringen.
Nach jedem Punkt das Ergebnis sofort mit todo_aendern eintragen: erledigt mit kurzem Ergebnis und Quellen oder Dateipfaden; fehlt dir eine Angabe oder Entscheidung von mir, rueckfrage mit einer konkreten Frage, dann weiter mit dem nächsten Punkt.
Ein To-do erlaubt dir Recherche, Auswertungen und Entwürfe. Senden, bezahlen, bestellen, kündigen, löschen oder Termine mit anderen vereinbaren nur, wenn ich es hier in der Sitzung ausdrücklich bestätige; sonst den Entwurf vorbereiten und als rueckfrage eintragen.
Am Schluss kurz zusammenfassen, was erledigt ist und was auf mich wartet."
