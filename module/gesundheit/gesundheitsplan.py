#!/usr/bin/env python3
"""Gesundheitsplan: Aufgaben und wiederkehrende Termine für die Gesundheitsseite, in der lokalen Gesundheitsdatenbank.

Die Inhalte sind persönlich und kommen als JSON herein (Liste; Felder wie FELDER), nie aus dem Repository:
  gesundheitsplan.py --einlesen plan.json    legt Punkte an oder aktualisiert sie; abgehakte Schritte und eigene Termine bleiben
  gesundheitsplan.py --zeigen                Plan als JSON
Ein wiederkehrender Punkt rückt beim Erledigen um sein Intervall weiter ("3m" = Monate, "7t" = Tage).
"""
import argparse, calendar, datetime, json, os, re, sys

sys.path.insert(0, os.path.join(os.path.abspath(__file__).rsplit(os.sep + "module" + os.sep, 1)[0], "wissen"))   # Kern
import module as _module  # noqa: E402
_module.einhaengen(alle_module=True)   # Ordner der Module, z.B. anschluesse/

import gesundheit as H

SCHEMA = """
CREATE TABLE IF NOT EXISTS plan(
  schluessel TEXT PRIMARY KEY, titel TEXT NOT NULL, art TEXT NOT NULL, warum TEXT, bereich TEXT, schritte TEXT NOT NULL DEFAULT '[]',
  faellig TEXT NOT NULL, dauer INTEGER NOT NULL DEFAULT 1, intervall TEXT, messung TEXT, fehlt TEXT,
  fest INTEGER NOT NULL DEFAULT 0,      -- 1 = Termin von Nora eingetragen, Einlesen ändert ihn nicht
  erledigt TEXT, reihenfolge INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS plan_haken(
  schluessel TEXT NOT NULL REFERENCES plan(schluessel) ON DELETE CASCADE, runde INTEGER NOT NULL, schritt TEXT NOT NULL, am TEXT NOT NULL,
  PRIMARY KEY(schluessel, runde, schritt));
CREATE TABLE IF NOT EXISTS plan_erledigt(
  schluessel TEXT NOT NULL REFERENCES plan(schluessel) ON DELETE CASCADE, runde INTEGER NOT NULL, faellig TEXT NOT NULL, fest INTEGER NOT NULL,
  am TEXT NOT NULL, PRIMARY KEY(schluessel, runde));
"""
ARTEN = ("arzt", "messen", "geraet", "daten")
FELDER = ("schluessel", "titel", "art", "warum", "bereich", "schritte", "faellig", "dauer", "intervall", "messung", "fehlt")
ZIEL_MESSUNGEN = 28      # 7 Tage, morgens und abends je zwei


def _tag(s):
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise H.Datenfehler(f"Kein Datum: {s!r}")
    return datetime.date.fromisoformat(s)


def weiter(tag, intervall):
    m = re.fullmatch(r"([1-9]\d{0,2})([mt])", intervall or "")
    if not m:
        raise H.Datenfehler(f"Kein Intervall: {intervall!r}")
    n = int(m[1])
    if m[2] == "t":
        return tag + datetime.timedelta(days=n)
    j, mo = divmod(tag.year * 12 + tag.month - 1 + n, 12)
    return datetime.date(j, mo + 1, min(tag.day, calendar.monthrange(j, mo + 1)[1]))


def _schreiben():
    db = H._schreiben()
    db.executescript(SCHEMA)
    db.row_factory = H.sqlite3.Row
    return db


def einlesen(punkte):
    db = _schreiben()
    try:
        with db:
            for i, p in enumerate(punkte):
                if set(p) - set(FELDER) or p.get("art") not in ARTEN or not p.get("titel") or not p.get("schluessel"):
                    raise H.Datenfehler(f"Ungültiger Punkt: {p.get('schluessel')!r}")
                _tag(p["faellig"])
                if p.get("intervall"):
                    weiter(datetime.date(2026, 1, 1), p["intervall"])
                w = {k: p.get(k) for k in FELDER}
                w.update(schritte=json.dumps(p.get("schritte") or [], ensure_ascii=False), fehlt=json.dumps(p["fehlt"], ensure_ascii=False) if p.get("fehlt") else None,
                         dauer=p.get("dauer") or 1, reihenfolge=i)
                # Fälligkeit nur neu setzen, solange der Punkt weder abgehakt noch von Nora terminiert wurde
                db.execute(f"""INSERT INTO plan({','.join(w)}) VALUES({','.join(':' + k for k in w)}) ON CONFLICT(schluessel) DO UPDATE SET
                  {','.join(f'{k}=excluded.{k}' for k in w if k not in ('schluessel', 'faellig'))},
                  faellig=CASE WHEN fest=1 OR erledigt IS NOT NULL OR EXISTS(SELECT 1 FROM plan_erledigt e WHERE e.schluessel=plan.schluessel)
                          THEN faellig ELSE excluded.faellig END""", w)
        return len(punkte)
    finally:
        db.close()


def _runde(db, s):
    return db.execute("SELECT count(*) FROM plan_erledigt WHERE schluessel=?", (s,)).fetchone()[0]


def aendern(d, heute=None):
    """Klicks von der Website: schritt (an/aus), erledigt, zurueck (letztes Erledigen), termin (Datum selbst setzen)."""
    heute = heute or H._heute()
    db = _schreiben()
    try:
        with db:
            p = db.execute("SELECT * FROM plan WHERE schluessel=?", (d.get("schluessel"),)).fetchone()
            if not p:
                raise H.Datenfehler("Unbekannter Punkt")
            s, was, runde = p["schluessel"], d.get("was"), _runde(db, p["schluessel"])
            if was == "schritt":
                if d.get("schritt") not in json.loads(p["schritte"]):
                    raise H.Datenfehler("Unbekannter Schritt")
                if d.get("an"):
                    db.execute("INSERT OR IGNORE INTO plan_haken VALUES(?,?,?,?)", (s, runde, d["schritt"], heute.isoformat()))
                else:
                    db.execute("DELETE FROM plan_haken WHERE schluessel=? AND runde=? AND schritt=?", (s, runde, d["schritt"]))
            elif was == "erledigt":
                if p["erledigt"]:
                    raise H.Datenfehler("Schon erledigt")
                db.execute("INSERT INTO plan_erledigt VALUES(?,?,?,?,?)", (s, runde, p["faellig"], p["fest"], heute.isoformat()))
                if p["intervall"]:      # ab dem späteren Datum zählen: verspätet Erledigtes ist nicht gleich wieder fällig
                    neu = weiter(max(_tag(p["faellig"]), heute), p["intervall"])
                    db.execute("UPDATE plan SET faellig=?, fest=0 WHERE schluessel=?", (neu.isoformat(), s))
                else:
                    db.execute("UPDATE plan SET erledigt=? WHERE schluessel=?", (heute.isoformat(), s))
            elif was == "zurueck":
                e = db.execute("SELECT * FROM plan_erledigt WHERE schluessel=? AND runde=?", (s, runde - 1)).fetchone()
                if not e:
                    raise H.Datenfehler("Nichts rückgängig zu machen")
                db.execute("DELETE FROM plan_haken WHERE schluessel=? AND runde=?", (s, runde))
                db.execute("DELETE FROM plan_erledigt WHERE schluessel=? AND runde=?", (s, runde - 1))
                db.execute("UPDATE plan SET faellig=?, fest=?, erledigt=NULL WHERE schluessel=?", (e["faellig"], e["fest"], s))
            elif was == "termin":
                db.execute("UPDATE plan SET faellig=?, fest=1 WHERE schluessel=?", (_tag(d.get("datum")).isoformat(), s))
            else:
                raise H.Datenfehler("Unbekannte Aktion")
    finally:
        db.close()


def plan(heute=None):
    heute = heute or H._heute()
    if not H.verfuegbar():
        return {"heute": heute.isoformat(), "punkte": []}
    with H._lesen() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='plan'").fetchone():
            return {"heute": heute.isoformat(), "punkte": []}
        punkte = []
        for r in db.execute("SELECT * FROM plan ORDER BY faellig, reihenfolge").fetchall():
            p = {k: r[k] for k in ("schluessel", "titel", "art", "warum", "bereich", "faellig", "dauer", "intervall", "messung", "erledigt")}
            haken = {h[0] for h in db.execute("SELECT schritt FROM plan_haken WHERE schluessel=? AND runde=?", (r["schluessel"], _runde(db, r["schluessel"]) - bool(r["erledigt"])))}
            tag = _tag(r["faellig"])
            ende = tag + datetime.timedelta(days=r["dauer"] - 1)
            p.update(fest=bool(r["fest"]), fehlt=json.loads(r["fehlt"]) if r["fehlt"] else [], ende=ende.isoformat(),
                     schritte=[{"text": t, "an": t in haken} for t in json.loads(r["schritte"])],
                     verlauf=[e[0] for e in db.execute("SELECT am FROM plan_erledigt WHERE schluessel=? ORDER BY runde DESC LIMIT 5", (r["schluessel"],))],
                     spaeter=[])
            if p["intervall"] and not p["erledigt"] and ende >= heute:      # Überfälliges zählt erst ab dem Erledigen weiter
                t, grenze = tag, weiter(heute, "12m")
                while (t := weiter(t, p["intervall"])) <= grenze:
                    if t > heute:
                        p["spaeter"].append(t.isoformat())
            if p["messung"] == "blutdruck":
                p["gemessen"] = db.execute("SELECT count(*) FROM geraetewerte WHERE groesse='rr_sys' AND substr(zeit,1,10) BETWEEN ? AND ?", (tag.isoformat(), ende.isoformat())).fetchone()[0]
                p["soll"] = ZIEL_MESSUNGEN
            p["stand"] = "erledigt" if p["erledigt"] else "ueberfaellig" if ende < heute else "jetzt" if tag <= heute else "bald" if (tag - heute).days <= 31 else "spaeter"
            punkte.append(p)
    return {"heute": heute.isoformat(), "punkte": punkte}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Gesundheitsplan")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--einlesen", metavar="JSON")
    g.add_argument("--zeigen", action="store_true")
    a = ap.parse_args()
    if a.einlesen:
        with open(os.path.expanduser(a.einlesen), encoding="utf-8") as f:
            print(f"{einlesen(json.load(f))} Punkte eingelesen")
    else:
        json.dump(plan(), sys.stdout, ensure_ascii=False, indent=1)
        print()
