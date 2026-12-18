#!/usr/bin/env python3
"""Signalnetz für den Gesundheitszwilling: Gerät → Basissignal → Ergebnis.

Die Inhalte sind persönlich und kommen als JSON herein, nie aus dem Repository; sie liegen in der lokalen Gesundheitsdatenbank:
  gesundheitssignale.py --einlesen signale.json    ersetzt das Netz
  gesundheitssignale.py --zeigen
Aufbau:
  geraete:    [{schluessel, titel, hinweis, plan}]           plan = Punkt im Gesundheitsplan, solange der Kauf offen ist
  signale:    [{schluessel, titel, warum, frist, geraete: {schluessel: weg}, werte, ohne_import}]
  ergebnisse: [{schluessel, titel, haupt: [signal], dazu: [signal], kombination, grenze}]
weg: apple, withings, labor, hand. frist: Tage, bis ein Wert als veraltet gilt.
werte: "g:…" Gerätewert, "l:…" Laborwert (Schlüssel aus gesundheit.py), "e:…" Eintrag mit dieser daten.art (ekg, hoertest),
"t:…" Eintrag, dessen Titel so beginnt. ohne_import: Werte, die es noch nicht auf die Seite schaffen (nur Text).
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.join(os.path.abspath(__file__).rsplit(os.sep + "module" + os.sep, 1)[0], "wissen"))   # Kern
import module as _module  # noqa: E402
_module.einhaengen(alle_module=True)   # Ordner der Module, z.B. anschluesse/

import gesundheit as H

SCHEMA = "CREATE TABLE IF NOT EXISTS signale(schluessel TEXT PRIMARY KEY, reihenfolge INTEGER NOT NULL, inhalt TEXT NOT NULL)"
WEGE = ("apple", "withings", "labor", "hand")
FELDER = {"geraete": ({"schluessel", "titel"}, {"hinweis", "plan"}),
          "signale": ({"schluessel", "titel", "warum", "geraete"}, {"frist", "werte", "ohne_import"}),
          "ergebnisse": ({"schluessel", "titel", "haupt", "kombination"}, {"dazu", "grenze"})}


def _name(w):
    """Anzeigename eines Werts, auch wenn es noch keine Messung gibt."""
    art, _, k = w.partition(":")
    return H.GERAETE[k][0] if art == "g" else H.KATALOG[k][0] if art == "l" else {"ekg": "EKG", "hoertest": "Hörtest"}.get(k, k)


def _pruefen(netz):
    if set(netz) != set(FELDER):
        raise H.Datenfehler(f"Erwartet: {', '.join(FELDER)}")
    for teil, (pflicht, frei) in FELDER.items():
        for x in netz[teil]:
            if pflicht - set(x) or set(x) - pflicht - frei:
                raise H.Datenfehler(f"{teil}: ungültiger Eintrag {x.get('schluessel')!r}")
    alle = [x["schluessel"] for t in FELDER for x in netz[t]]
    if len(alle) != len(set(alle)):
        raise H.Datenfehler("Schlüssel kommen doppelt vor")
    geraete, signale = ({x["schluessel"] for x in netz[t]} for t in ("geraete", "signale"))
    for s in netz["signale"]:
        if not s["geraete"] or set(s["geraete"]) - geraete or set(s["geraete"].values()) - set(WEGE):
            raise H.Datenfehler(f"{s['schluessel']}: unbekanntes Gerät oder unbekannter Weg")
        for w in s.get("werte", []):
            art, _, k = w.partition(":")
            if not (art in ("e", "t") and k or art == "g" and k in H.GERAETE or art == "l" and k in H.KATALOG):
                raise H.Datenfehler(f"{s['schluessel']}: unbekannter Wert {w!r}")
    for e in netz["ergebnisse"]:
        von = e["haupt"] + e.get("dazu", [])
        if not e["haupt"] or set(von) - signale or len(von) != len(set(von)):
            raise H.Datenfehler(f"{e['schluessel']}: Signale fehlen, sind unbekannt oder doppelt")


def einlesen(netz):
    _pruefen(netz)
    db = H._schreiben()
    try:
        with db:
            db.execute(SCHEMA)
            db.execute("DELETE FROM signale")
            db.execute("INSERT INTO signale VALUES('netz',0,?)", (json.dumps(netz, ensure_ascii=False),))
        return {t: len(netz[t]) for t in FELDER}
    finally:
        db.close()


def signale():
    if not H.verfuegbar():
        return None
    with H._lesen() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='signale'").fetchone():
            return None
        r = db.execute("SELECT inhalt FROM signale WHERE schluessel='netz'").fetchone()
    if not r:
        return None
    netz = json.loads(r[0])
    netz["namen"] = {w: _name(w) for s in netz["signale"] for w in s.get("werte", [])}
    return netz


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--einlesen", metavar="JSON")
    p.add_argument("--zeigen", action="store_true")
    a = p.parse_args()
    if a.einlesen:
        with open(os.path.expanduser(a.einlesen), encoding="utf-8") as f:
            try:
                print(", ".join(f"{n} {t}" for t, n in einlesen(json.load(f)).items()), "eingelesen")
            except H.Datenfehler as e:
                sys.exit(str(e))
    elif a.zeigen:
        print(json.dumps(signale(), ensure_ascii=False, indent=1))
    else:
        p.print_help()


if __name__ == "__main__":
    main()
