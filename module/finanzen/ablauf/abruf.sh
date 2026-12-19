#!/bin/zsh
# Ablagelauf, Schritt 1 (neben dem Mail-Abruf): Finanz-Sync wie «Sync all» in der Finanz-App – neue Buchungen über
# Enable Banking plus neue Kontoauszüge (UBS-PDF/camt.053) aus den überwachten Ordnern, danach Sicherung ins Drive.
# Mit «dateien» (Nachlauf in Schritt 4): nur neue Kontoauszüge lesen, ohne Bankschnittstelle. Schritt 2 legt Auszüge erst nach
# dem Abruf in die überwachten Ordner; so stehen sie noch im selben Lauf in den Finanzdaten.
# Gibt eine kurze Zusammenfassung aus; Exit 0 = alles gut, 1 = Warnung (bricht die Ablage nie ab), 3 = übersprungen.
DIENST="${0:A:h:h}/dienst"
(( MIT_FINANZEN )) || { echo "  Finanzen: in den Einstellungen ausgeschaltet."; exit 3; }
[[ -x "$DIENST/.venv/bin/python" ]] || { echo "  Finanzen: übersprungen ($DIENST/.venv fehlt)."; exit 3; }
BEFEHL=sync
[[ $1 == dateien ]] && BEFEHL=files
LOG=$(mktemp -t finanz_sync)
( cd "$DIENST" && caffeinate -i .venv/bin/python -m app.cli $BEFEHL ) >"$LOG" 2>&1
code=$?
python3 - "$LOG" "$code" "$BEFEHL" <<'PY'
import json, sys
log, code = open(sys.argv[1]).read(), int(sys.argv[2])
try:
    r = json.loads(log[log.index("{"):])
except ValueError:
    print(f"  ⚠ Finanzen: Sync fehlgeschlagen (Exit {code}):")
    print("    " + "\n    ".join(log.strip().splitlines()[-5:]))
    sys.exit(1)
if sys.argv[3] == "files" and not r.get("files"):
    print("  Keine neuen Kontoauszüge.")
    sys.exit(3)
bad = False
for a in r.get("apis", []):
    if a.get("status") == "ok":
        print(f"  ✔ Revolut ({a.get('bank', 'Enable Banking')}): {a.get('new_transactions', 0)} neue Buchung(en)")
    else:
        bad = True
        print(f"  ⚠ Revolut: {a.get('status')}")
for f in r.get("files", []):
    if f.get("status") == "imported":
        print(f"  ✔ Datei {f['file'].rsplit('/', 1)[-1]}: {f.get('new_transactions', 0)} neue Buchung(en)")
        if not f.get("check", {}).get("ok", True):
            bad = True
            print("    ⚠ Saldo-Kontrolle stimmt nicht – Auszug in der Finanz-App prüfen")
    else:
        bad = True
        print(f"  ⚠ Datei {f['file'].rsplit('/', 1)[-1]}: {f.get('status')}")
b = str(r.get("backup", ""))
if b.startswith("error"):
    bad = True
    print(f"  ⚠ Finanz-Sicherung: {b}")
print(f"  Finanzen gesamt: {r.get('new_transactions', 0)} neue Buchung(en)")
sys.exit(1 if bad else 0)
PY
ergebnis=$?
rm -f "$LOG"
exit $ergebnis
