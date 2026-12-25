#!/bin/zsh -l
# Doppelklick: kompletter Ablauf in einem Lauf, von neuen Mails bis zur Analyse.
# 1) mail_abruf.py                      neue Mails nur lesend per Gmail-API nach scanned/ holen (Modul google); Relevanzprüfung mit Codex, sonst Claude
#    + gleichzeitig je Modul «abruf»    z.B. Finanz-Sync (module/finanzen/ablauf/abruf.sh: neue Buchungen und Kontoauszüge, Sicherung)
# 2) ordner_holen.py                    Dateien aus den eingestellten Ordnern (üblich ~/Downloads) nach Input/ holen (ohne Installer, unfertige und versteckte Dateien)
#    scan_sortieren.py --yes            Dateien aus scanned/, ScannerPro/ und Input/ (dort auch aus allen Unterordnern) lesen und einsortieren, ohne Rückfragen (Claude)
# 3) wissen_aktualisieren.py            neue Dateien indexieren (lokal über Ollama), Sicherung ins Drive
# 4) zusammenfassung.py                 Knowledge Graph + Analyse gegen Ziele und Status → _System/Scan-Sortierer/Ablage-Zusammenfassungen.md, _System/Ziele/Status.md
#    + danach je Modul «nachlauf»       z.B. Gesundheit: neue Befunde in den Gesundheitszwilling (module/gesundheit/befunde.py)
# Schlägt der Mail-Abruf fehl, läuft die Ablage trotzdem weiter und verarbeitet, was schon vorliegt.
# Jeder Schritt zeigt einen Ladebalken (wissen/fortschritt.py); am Ende stehen Dauer und Ergebnis aller Schritte
# in einer Übersicht, dazu eine macOS-Mitteilung. Start, Ende und Dauer jedes Schritts sowie die Übersicht stehen zusätzlich
# in _System/Scan-Sortierer/laufprotokoll.log (die Ladebalken selbst nicht, die brauchen das Terminal).
# Den Stand (Schritt, Ladebalken, Ergebnis) schreibt der Lauf zusätzlich nach ABLAGE_STATUS (JSON, lokal); daraus liest die
# Menüleisten-App DoppelOS (menueleiste/), die den Lauf auch ohne Terminal startet (dann ohne Enter am Ende).

# Code liegt im Repository (Ordner dieses Skripts), gearbeitet wird im Ablageordner aus den Einstellungen (ABLAGE_DRIVE überschreibt ihn).
REPO="${0:A:h}"
eval "$(python3 "$REPO"/wissen/pfade.py)"   # REPO, DRIVE, EINGANG, EINGAENGE … aus den Einstellungen (wissen/einstellungen.py)
[[ -n $DRIVE ]] || { echo "Einstellungen nicht lesbar (siehe oben)."; exit 1; }
cd "$DRIVE" 2>/dev/null || { echo "Ablageordner nicht gefunden: $DRIVE (Cloud-Ordner aktiv? Einstellen: Leitstand → Einstellungen)"; exit 1; }

typeset -a UEBERSICHT
PROTOKOLL=_System/Scan-Sortierer/laufprotokoll.log
export ABLAGE_STATUS=${ABLAGE_STATUS:-$HOME/.local/share/wissen/ablage_status.json}
status() { python3 "$REPO"/wissen/fortschritt.py status "$@" 2>/dev/null; }
protokoll() { print -r -- "$(date '+%Y-%m-%d %H:%M:%S')  $*" >>"$PROTOKOLL"; }
START_GESAMT=$SECONDS

dauer() {   # Sekunden → "42 s" / "4 min 12 s" / "1 h 03 min"
  local s=$1
  if (( s < 60 )); then print -n "${s} s"
  elif (( s < 3600 )); then printf "%d min %02d s" $((s/60)) $((s%60))
  else printf "%d h %02d min" $((s/3600)) $((s%3600/60)); fi
}

schritt_start() {   # schritt_start <nr> <titel>
  SCHRITT_NR=$1; SCHRITT_TITEL=$2; SCHRITT_T0=$SECONDS
  protokoll "Schritt $1/4 $2 · Start"
  status schritt "$1" "$2"
  echo
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  printf " Schritt %s/4 · %s · Start %s\n" "$1" "$2" "$(date '+%H:%M')"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
}

schritt_ende() {    # schritt_ende <exitcode> [Text bei Warnung]
  local code=$1 hinweis=$2 d zeichen="✔" text="fertig"
  d=$(dauer $((SECONDS - SCHRITT_T0)))
  if (( code == 130 )); then zeichen="✖"; text="abgebrochen"
  elif (( code != 0 )); then zeichen="⚠"; text="${hinweis:-Exit $code}"; fi
  echo "── ${zeichen} Schritt ${SCHRITT_NR}/4 ${text} · ${d}"
  protokoll "${zeichen} Schritt ${SCHRITT_NR}/4 ${SCHRITT_TITEL} · ${text} · ${d}"
  status schritt_ende "$SCHRITT_NR" "$code" "$text" "$d"
  UEBERSICHT+=("$(printf ' %s %s/4  %-22s %13s  %s' "$zeichen" "$SCHRITT_NR" "$SCHRITT_TITEL" "$d" "$text")")
  if (( code == 130 )); then uebersicht; status ende "$(dauer $((SECONDS - START_GESAMT)))" "Abgebrochen"; exit 130; fi
}

uebersicht() {
  echo
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━ Übersicht ━━━━━━━━━━━━━━━━━━━━━━━━━"
  for z in "${UEBERSICHT[@]}"; do echo "$z"; done
  echo "   Gesamt: $(dauer $((SECONDS - START_GESAMT)))"
  protokoll "Gesamt: $(dauer $((SECONDS - START_GESAMT)))"
}

echo "Ablage komplett · $(date '+%d.%m.%Y %H:%M')"
print >>"$PROTOKOLL"
protokoll "Ablage komplett gestartet"
status start $$

# ------------------------------------------------------------------ 1
# Parallel zum Mail-Abruf: der Abruf jedes eingeschalteten Moduls (modul.json → ablauf.abruf, z.B. Finanz-Sync).
# Läuft im Hintergrund, die Ausgabe landet in einer temporären Datei und steht nach dem Mail-Abruf da.
# Exit 0 = gut, 3 = übersprungen, sonst Warnung; ein Fehler dort bricht die Ablage nie ab.
typeset -a ABRUF_PID ABRUF_LOG ABRUF_NAME
while IFS= read -r zeile; do
  [[ -n $zeile ]] || continue
  eval "$(python3 - "$zeile" <<'PY'
import json, shlex, sys
b = json.loads(sys.argv[1])
print(f"A_NAME={shlex.quote(b['name'])} A_ORDNER={shlex.quote(b['ordner'])}")
print("A_BEFEHL=(" + " ".join(map(shlex.quote, b["befehl"])) + ")")
PY
)"
  log=$(mktemp -t modul_abruf)
  ( cd "$A_ORDNER" && MIT_FINANZEN=$MIT_FINANZEN "${A_BEFEHL[@]}" ) >"$log" 2>&1 </dev/null &
  ABRUF_PID+=($!); ABRUF_LOG+=("$log"); ABRUF_NAME+=("$A_NAME")
done < <(python3 "$REPO"/wissen/module.py abruf)

schritt_start 1 "Mails & Finanzen abrufen"
if (( MIT_MAILS )); then
  export WISSEN_LLM=$MODELL_MAILS
  if [[ $WISSEN_LLM == codex ]] && ! python3 "$REPO"/wissen/llm.py >/dev/null 2>&1; then
    export WISSEN_LLM=claude
    echo "  Codex nicht erreichbar – Relevanzprüfung mit Claude."
  fi
  caffeinate -i python3 "$MAIL_ABRUF"
  abruf=$?
else
  echo "  Mails: in den Einstellungen ausgeschaltet."
  abruf=0
fi

# Abrufe der Module abwarten und ihre Zusammenfassung zeigen; ein Fehler dort bricht die Ablage nie ab.
module_ok=1
for i in {1..$#ABRUF_PID}; do
  echo
  kill -0 ${ABRUF_PID[$i]} 2>/dev/null && echo "  ${ABRUF_NAME[$i]}: warte auf den Abruf …"
  wait ${ABRUF_PID[$i]}
  code=$?
  cat "${ABRUF_LOG[$i]}"
  rm -f "${ABRUF_LOG[$i]}"
  (( code == 0 || code == 3 )) || module_ok=0
done

case $abruf in
  0) if (( module_ok )); then schritt_ende 0; else schritt_ende 1 "Mails ok, Abruf eines Moduls mit Warnung (siehe oben)"; fi ;;
  130) schritt_ende 130 ;;
  10) schritt_ende 10 "Rest kommt beim nächsten Lauf" ;;
  *)  schritt_ende $abruf "fehlgeschlagen (Protokoll: _System/Mail/mail_log.csv) – Ablage läuft weiter" ;;
esac

# Ab hier läuft alles mit Claude: Lesen, Ablage und Graph mit dem eingestellten Modell (Haiku schont das Limit),
# unsichere Ablagen und die Analyse gegen Ziele und Status mit Sonnet (fest im Code).
export WISSEN_LLM=claude
export WISSEN_CLAUDE_MODEL=$MODELL_ABLAGE
if ! python3 "$REPO"/wissen/llm.py >/dev/null 2>&1; then
  echo
  echo "✖ Ablage abgebrochen: Claude nicht erreichbar (z.B. Nutzungslimit oder nicht angemeldet). Bereits abgerufene Mails bleiben im Eingang."
  echo "  Später erneut starten. Fenster mit Enter schließen."
  osascript -e 'display notification "Claude nicht erreichbar – später erneut starten." with title "Ablage abgebrochen"' 2>/dev/null
  status ende "$(dauer $((SECONDS - START_GESAMT)))" "Abgebrochen: Claude nicht erreichbar (Limit oder nicht angemeldet) – später erneut starten."
  [[ -t 0 ]] && read -r
  exit 1
fi

# ------------------------------------------------------------------ 2
schritt_start 2 "Dateien einsortieren"
# Dateien aus den eingestellten Ordnern (üblich ~/Downloads) zuerst nach Input/ holen; sie laufen dann wie jede Input-Datei mit (ohne Installer/Unfertiges).
python3 "$REPO"/scan_sortierer/ordner_holen.py || echo "  ⚠ Ordner konnten nicht übernommen werden – Ablage läuft weiter."
caffeinate -i python3 "$REPO"/scan_sortieren.py --yes
c=$?
case $c in
  3) schritt_ende 3 "einige Dateien bleiben liegen (nicht lesbar oder Modell nicht erreichbar)" ;;
  *) schritt_ende $c ;;
esac

# ------------------------------------------------------------------ 3
schritt_start 3 "Wissensdatenbank"
caffeinate -i ~/.local/share/wissen/venv/bin/python "$REPO"/wissen_aktualisieren.py
schritt_ende $? "einzelne Dateien nicht gelesen (siehe oben) – nächster Lauf versucht es erneut"

# ------------------------------------------------------------------ 4
schritt_start 4 "Graph & Analyse"
caffeinate -i ~/.local/share/wissen/venv/bin/python "$REPO"/scan_sortierer/zusammenfassung.py
c=$?
# Danach der Nachlauf jedes eingeschalteten Moduls (modul.json → ablauf.nachlauf), z.B. Gesundheit: neue Befunde in den
# Gesundheitszwilling übernehmen. Exit 0 = gut, 3 = nichts zu tun, sonst Warnung; bricht die Ablage nie ab.
nachlauf_ok=1
while IFS= read -r zeile; do
  [[ -n $zeile ]] || continue
  name=$(python3 -c 'import json,sys;print(json.loads(sys.argv[1])["name"])' "$zeile")
  befehl=("${(@f)$(python3 -c 'import json,sys;print("\n".join(json.loads(sys.argv[1])["befehl"]))' "$zeile")}")
  echo "── $name"
  MIT_FINANZEN=$MIT_FINANZEN caffeinate -i "${befehl[@]}"
  nc=$?
  (( nc == 0 || nc == 3 )) || { nachlauf_ok=0; protokoll "⚠ Nachlauf $name · Exit $nc"; }
done < <(python3 "$REPO"/wissen/module.py nachlauf)
case $c in
  1) schritt_ende 1 "Rest bleibt vorgemerkt (nächster Lauf)" ;;
  0) if (( nachlauf_ok )); then schritt_ende 0; else schritt_ende 1 "Analyse ok, Nachlauf eines Moduls mit Warnung (siehe oben)"; fi ;;
  *) schritt_ende $c ;;
esac

# ------------------------------------------------------------------ Abschluss
uebersicht
inbox=$(find "$BEREICH/00_Inbox" -type f ! -name '.DS_Store' 2>/dev/null | wc -l | tr -d ' ')
rest=$(find "${EINGAENGE[@]}" -maxdepth 1 -type f ! -name '.*' ! -name '~$*' 2>/dev/null | wc -l | tr -d ' ')
rest_input=$(find "$EINGANG" -type f ! -name '.DS_Store' ! -name 'Thumbs.db' ! -name 'desktop.ini' ! -name $'Icon\r' 2>/dev/null | wc -l | tr -d ' ')
unerkannt=$(find "$BEREICH/99_Archive/Nicht erkennbar" -type f ! -name '.*' 2>/dev/null | wc -l | tr -d ' ')
offen_analyse=$(python3 -c "import json;print(len(json.load(open('_System/Scan-Sortierer/offen_fuer_zusammenfassung.json'))))" 2>/dev/null || echo 0)
echo
typeset -a OFFEN
(( inbox > 0 )) && OFFEN+=("$inbox Datei(en) in $BEREICH/00_Inbox – von Hand zuordnen")
(( rest > 0 )) && OFFEN+=("$rest Datei(en) in ${(j:/:)EINGAENGE} – später nochmal starten")
(( rest_input > 0 )) && OFFEN+=("$rest_input Datei(en) in $EINGANG – Ausgabe von Schritt 2 prüfen")
(( offen_analyse > 0 )) && OFFEN+=("$offen_analyse Dokument(e) für die Analyse vorgemerkt – nächster Lauf")
(( unerkannt > 0 )) && OFFEN+=("$unerkannt Datei(en) nicht erkannt ($BEREICH/99_Archive/Nicht erkennbar) – bitte ansehen")
if [ "$unerkannt" -gt 0 ] || [ "$inbox" -gt 0 ] || [ "$rest" -gt 0 ] || [ "$rest_input" -gt 0 ] || [ "$offen_analyse" -gt 0 ]; then
  echo "Noch offen:"
  [ "$unerkannt" -gt 0 ] && echo "  • $unerkannt Datei(en) nicht erkannt ($BEREICH/99_Archive/Nicht erkennbar) – bitte ansehen"
  [ "$inbox" -gt 0 ] && echo "  • $inbox Datei(en) in $BEREICH/00_Inbox (von Hand zuordnen)"
  [ "$rest" -gt 0 ] && echo "  • $rest Datei(en) in ${(j:/:)EINGAENGE} (z.B. gerade erst synchronisiert) – später nochmal starten"
  [ "$rest_input" -gt 0 ] && echo "  • $rest_input Datei(en) in $EINGANG (gerade synchronisiert, Modell nicht erreichbar, schreibgeschützt oder macOS-Paket) – Ausgabe von Schritt 2 prüfen"
  [ "$offen_analyse" -gt 0 ] && echo "  • $offen_analyse Dokument(e) für die Analyse vorgemerkt – kommen beim nächsten Lauf dran"
  meldung="Fertig nach $(dauer $((SECONDS - START_GESAMT))) – es ist noch etwas offen."
  protokoll "Noch offen: nicht erkannt $unerkannt, Inbox $inbox, ${(j:/:)EINGAENGE} $rest, $EINGANG $rest_input, Analyse vorgemerkt $offen_analyse"
else
  echo "Alles einsortiert und analysiert – nichts mehr offen."
  meldung="Fertig nach $(dauer $((SECONDS - START_GESAMT))) – alles erledigt."
fi
status ende "$(dauer $((SECONDS - START_GESAMT)))" "$meldung" "${OFFEN[@]}"
osascript -e "display notification \"$meldung\" with title \"Ablage komplett\"" 2>/dev/null
echo
if [[ -t 0 ]]; then
  echo "Fertig. Fenster mit Enter schließen."
  read -r
fi
