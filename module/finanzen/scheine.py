"""QR-Einzahlungsscheine aus neu abgelegten Rechnungen für die Planseite bereitstellen (Ablagelauf, Schritt 4).

Liest nur den Swiss-QR-Code, ohne Modell. Die Finanz-App (app/slips.py) ordnet ihn über den Empfänger einem Planposten zu; jedes PDF
wird einmal angesehen, nach einer Änderung nochmals (Tabelle slips_seen).

    python scheine.py            neue PDFs ansehen      Exit 0 gut, 3 nichts Neues, 1 Warnung
    python scheine.py --alle     auch schon angesehene (z.B. nach einem neuen Planposten)
"""
import json, os, re, subprocess, sys, time

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HIER, "..", "..", "wissen")]
from pfade import BEREICHE, DRIVE  # noqa: E402

DIENST = os.path.join(HIER, "dienst")
AUSGELASSEN = re.compile(r"archiv|duplikat", re.I)
TAGE = 1100         # älter (Datum im Namen, sonst Änderung): nicht mehr ansehen; Scheine mit gleicher Referenz gelten oft jahrelang


def dateien(jetzt=None):
    ab = (jetzt or time.time()) - TAGE * 86400
    ab_tag = time.strftime("%Y-%m-%d", time.localtime(ab))
    for b in BEREICHE:
        for wurzel, dirs, files in os.walk(os.path.join(DRIVE, b)):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not AUSGELASSEN.search(d))
            for f in sorted(files):
                if not f.lower().endswith(".pdf") or f.startswith("."):
                    continue
                voll = os.path.join(wurzel, f)
                tag = re.match(r"\d{4}-\d{2}-\d{2}", f)
                if tag[0] >= ab_tag if tag else os.path.getmtime(voll) >= ab:
                    yield os.path.relpath(voll, DRIVE)


def main():
    python = os.path.join(DIENST, ".venv/bin/python")
    if not os.access(python, os.X_OK):
        print("  Einzahlungsscheine: übersprungen (Finanz-App nicht eingerichtet).")
        return 3
    auftrag = {"root": DRIVE, "paths": list(dateien()), "again": "--alle" in sys.argv}
    r = subprocess.run([python, "-m", "app.cli", "slips"], cwd=DIENST, text=True, input=json.dumps(auftrag), capture_output=True)
    try:
        a = json.loads(r.stdout)
    except ValueError:
        a = {"error": (r.stderr or r.stdout or f"Exit {r.returncode}").strip()[-300:]}
    if a.get("error"):
        print(f"  ⚠ Einzahlungsscheine: {a['error']}")
        return 1
    for s in a["stored"]:
        print(f"  ✔ Einzahlungsschein für «{s['item']}»: {os.path.basename(s['path'])}, Seite {s['page']}")
    for f in a["errors"]:
        print(f"  ⚠ PDF nicht lesbar: {f}")
    if not a["stored"]:
        print("  Keine neuen Einzahlungsscheine.")
    return 0 if a["stored"] else 3


if __name__ == "__main__":
    sys.exit(main())
