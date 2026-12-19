"""Zentrale Pfade: Code liegt im Repository, Daten in der Ablage (Einstellung ablage.ordner, siehe einstellungen.py).

Die Ablage lässt sich mit der Umgebungsvariable ABLAGE_DRIVE umstellen (z.B. für Tests).
Alles, was gepflegt wird oder was ein Lauf erzeugt (Regeln, Protokolle, Ziele, Status, Sicherungen, nicht_im_graph.txt,
ziele_zuordnung.json), bleibt in der Ablage unter _System/. Im Repository liegt nur Code.
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import einstellungen as E
import lesen
import module as M

lesen.cloud_nachladen()     # gilt für jeden Lauf und alle Programme, die er startet

EINSTELLUNGEN = E.laden()
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRIVE = os.environ.get("ABLAGE_DRIVE") or E.voll(EINSTELLUNGEN["ablage"]["ordner"])
SYSTEM = os.path.join(DRIVE, "_System")
OCR = os.path.join(REPO, "scan_sortierer", "ocr")   # gebaut aus scan_sortierer/ocr.swift (einrichten.sh)
DATEN = E.voll(EINSTELLUNGEN["daten"]["wissen"])    # index.sqlite, immer lokal

HAUPTPERSON, RUFNAME, _ = E.person(EINSTELLUNGEN)
BEREICHE = EINSTELLUNGEN["ablage"]["bereiche"]      # oberste Ordner, in die einsortiert wird
APP, KENNUNG, MODULE = EINSTELLUNGEN["app"]["name"], EINSTELLUNGEN["app"]["kennung"], EINSTELLUNGEN["module"]
AKTIV = {m.id: m for m in M.aktiv(EINSTELLUNGEN)}     # eingeschaltete Module (module/<id>/), siehe module.py
EINGANG = EINSTELLUNGEN["ablage"]["eingang"]        # beliebige Dateien, auch in Unterordnern
EINGAENGE = EINSTELLUNGEN["ablage"]["eingaenge"]    # weitere Eingänge, nur oberste Ebene
ARCHIV, INBOX = "99_Archive", "00_Inbox"            # feste Namen, in jedem Bereich möglich


def in_umgebung():
    """Für direkt gestartete Skripte: mit der Python-Umgebung von DoppelOS neu beginnen, falls ein anderes Python läuft."""
    venv = os.path.expanduser("~/.local/share/wissen/venv")
    if os.path.realpath(sys.prefix) != os.path.realpath(venv) and os.path.exists(venv + "/bin/python"):
        os.execv(venv + "/bin/python", [venv + "/bin/python", *sys.argv])


if __name__ == "__main__":   # für Shell-Skripte: eval "$(python3 wissen/pfade.py)"
    import shlex
    mail = os.path.join(AKTIV["google"].ordner, "mail_abruf.py") if "google" in AKTIV else ""
    werte = {"REPO": REPO, "DRIVE": DRIVE, "EINGANG": EINGANG, "BEREICH": BEREICHE[0],
             "MIT_MAILS": int(EINSTELLUNGEN["schritte"]["mails"] and bool(mail)), "MAIL_ABRUF": mail,
             "MIT_FINANZEN": int(EINSTELLUNGEN["schritte"]["finanzen"] and "finanzen" in AKTIV),
             "APP": APP, "KENNUNG": KENNUNG, "MODULE_AKTIV": " ".join(AKTIV),
             "MODELL_MAILS": EINSTELLUNGEN["modelle"]["mails"], "MODELL_ABLAGE": EINSTELLUNGEN["modelle"]["ablage"],
             "NACHHOLEN_AB": EINSTELLUNGEN["mails"]["nachholen_ab"]}
    print("\n".join(f"{k}={shlex.quote(str(v))}" for k, v in werte.items()))
    print(f"EINGAENGE=({' '.join(map(shlex.quote, EINGAENGE))})")
    print(f"VENVS=({' '.join(shlex.quote(d['venv']) for d in M.dienste(EINSTELLUNGEN) if d['venv'])})")     # eigene Umgebungen der Module
