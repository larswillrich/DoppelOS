"""Karriere: Lebenslauf, Bewerbungen, Recruiter und Lohnverlauf – alles aus Graph und Finanz-App abgeleitet, nur lesend.

Bewerbungen sind Projekte (oder Verfahren) im Lebensbereich «Arbeit & Karriere/Bewerbungen» oder Ziele einer Beziehung
bewirbt_sich_bei der Hauptperson. Ihr Stand, die Stelle und die Gehaltsvorstellung kommen aus den Eigenschaften, die die
Extraktion aus den Dokumenten liest (Feldnamen sind frei, darum hier über Muster). Recruiter sind Personen und Firmen unter
«Arbeit & Karriere/Personalvermittler». Den Lohn liefert das Modul Finanzen als Angebot «lohnverlauf», wenn es an ist.
"""
import datetime, json, re

import graph as G
import zeit as Z

BEREICH = "Arbeit & Karriere"
FELDER = {"stand": re.compile(r"^status$|stand|ergebnis|phase", re.I),
          "stelle": re.compile(r"stelle|position|rolle|funktion|titel|job", re.I),
          "gehalt": re.compile(r"gehalt|lohn|salär|salaer|package|vergütung|verguetung|tagessatz|salary", re.I),
          "ort": re.compile(r"^ort$|standort|arbeitsort", re.I)}
ABGESCHLOSSEN = re.compile(r"absage|abgesagt|abgelehnt|zurückgezogen|zurueckgezogen|kein .*mandat|nicht weiter|eingestellt|beendet", re.I)
ZUSAGE = re.compile(r"zusage|angebot erhalten|vertrag|unterschrieben|angenommen", re.I)


def _kategorien(db):
    try:
        return {e: (b, u) for e, b, u in db.execute("SELECT entity_id, bereich, unter FROM g_kategorien")}
    except Exception:
        return {}


def _felder(db, eid, typ):
    attrs = json.loads(db.execute("SELECT attrs FROM g_entities WHERE id=?", (eid,)).fetchone()[0] or "{}")
    eig = G.eigenschaften(db, eid, typ, G.attrs_aktiv(db, eid, attrs))
    aus = {}
    for x in eig:                       # die wichtigsten zuerst; je Feld gilt der erste Treffer
        for k, muster in FELDER.items():
            if k not in aus and muster.search(x["name"]):
                aus[k] = {"wert": x["wert"], "datum": x["datum"], "feld": x["name"]}
    return aus, [{"name": x["name"], "wert": x["wert"], "datum": x["datum"]} for x in eig[:8]]


def _zuletzt(db, ids):
    if not ids:
        return {}
    ph = ",".join("?" * len(ids))
    return {e: (d, n) for e, d, n in db.execute(f"""SELECT m.entity_id, MAX(COALESCE(NULLIF(g.datum,''), d.date)), COUNT(*) FROM g_mentions m
            JOIN docs d ON d.id=m.doc_id LEFT JOIN g_docs g ON g.doc_id=m.doc_id WHERE m.entity_id IN ({ph}) GROUP BY m.entity_id""", ids)}


def _partner(db, eid, ich):
    return [{"id": i, "name": n, "typ": t} for i, n, t in db.execute(f"""SELECT DISTINCT o.id, o.name, o.typ FROM g_relations r
            JOIN g_entities o ON o.id = CASE WHEN r.src=? THEN r.dst ELSE r.src END
            WHERE (r.src=? OR r.dst=?) AND o.id != ? AND o.typ IN ('Organisation','Person') AND {G.AKTIV} LIMIT 6""", (eid, eid, eid, ich or -1))]


RUHT_NACH = 90      # Tage ohne neues Dokument: eine offene Bewerbung gilt als ruhend


def bewerbungen(db, monate=24):
    """[{id, name, stand, stelle, gehalt, ort, phase (offen|zusage|ruhend|abgeschlossen), zuletzt, dokumente, mit, fristen}],
    laufende (offen, zusage) zuerst, dann ruhende und abgeschlossene, je neueste zuerst."""
    kat, ich = _kategorien(db), G.hauptperson_id(db)
    typen = dict(db.execute("SELECT id, typ FROM g_entities"))
    ids = {e for e, (b, u) in kat.items() if b == BEREICH and u == "Bewerbungen" and typen.get(e) in ("Projekt", "Verfahren")}
    if ich:
        ids |= {d for (d,) in db.execute(f"""SELECT r.dst FROM g_relations r JOIN g_entities o ON o.id=r.dst
                WHERE r.src=? AND r.typ='bewirbt_sich_bei' AND o.typ IN ('Projekt','Verfahren') AND {G.AKTIV}""", (ich,))}
    seit = (datetime.date.today() - datetime.timedelta(days=31 * monate)).isoformat()
    ruht = (datetime.date.today() - datetime.timedelta(days=RUHT_NACH)).isoformat()
    zuletzt, namen, aus = _zuletzt(db, sorted(ids)), dict(db.execute("SELECT id, name FROM g_entities")), []
    for e in ids:
        datum, n = zuletzt.get(e, ("", 0))
        if (datum or "") < seit:
            continue
        f, _ = _felder(db, e, typen[e])
        stand = (f.get("stand") or {}).get("wert", "")
        phase = "abgeschlossen" if ABGESCHLOSSEN.search(stand) else "zusage" if ZUSAGE.search(stand) else "offen"
        if phase == "offen" and (datum or "") < ruht:
            phase = "ruhend"
        aus.append({"id": e, "name": namen[e], "stand": stand, "stelle": (f.get("stelle") or {}).get("wert", ""),
                    "gehalt": (f.get("gehalt") or {}).get("wert", ""), "ort": (f.get("ort") or {}).get("wert", ""), "phase": phase,
                    "zuletzt": datum, "dokumente": n, "mit": _partner(db, e, ich), "fristen": G.fristen(db, tage=180, entity_id=e)})
    rang = {"zusage": 0, "offen": 0, "ruhend": 1, "abgeschlossen": 2}
    aus.sort(key=lambda x: x["zuletzt"] or "", reverse=True)
    return sorted(aus, key=lambda x: rang[x["phase"]])


def recruiter(db, monate=18, anzahl=20):
    """Personalvermittler (Firmen und Personen) mit Kontakt in den letzten Monaten, häufigste zuerst."""
    kat = _kategorien(db)
    typen = dict(db.execute("SELECT id, typ FROM g_entities"))
    namen = dict(db.execute("SELECT id, name FROM g_entities"))
    ids = [e for e, (b, u) in kat.items() if b == BEREICH and u == "Personalvermittler"]
    seit = (datetime.date.today() - datetime.timedelta(days=31 * monate)).isoformat()
    zuletzt = _zuletzt(db, ids)
    aus = [{"id": e, "name": namen[e], "typ": typen.get(e), "zuletzt": zuletzt[e][0], "dokumente": zuletzt[e][1]}
           for e in ids if e in zuletzt and (zuletzt[e][0] or "") >= seit]
    return sorted(aus, key=lambda x: (x["zuletzt"] or "", x["dokumente"]), reverse=True)[:anzahl]


def lebenslauf(db):
    """Arbeit und Ausbildung der Hauptperson (zeit.lebenslauf), neueste zuerst."""
    ich = G.hauptperson_id(db)
    if not ich:
        return []
    try:
        zeilen = Z.lebenslauf(db, ich)
    except Exception:                   # Zeit noch nicht berechnet
        return []
    return sorted((z for z in zeilen if z["art"] in ("arbeit", "ausbildung")), key=lambda z: (z.get("von") or ""), reverse=True)


def arbeitsvertrag(db):
    """Der laufende Arbeitsvertrag mit seinen wichtigsten Eigenschaften (Lohn, Kündigungsfrist …), falls im Graph."""
    kat, zeit = _kategorien(db), Z.zuordnung(db)
    typen = dict(db.execute("SELECT id, typ FROM g_entities"))
    namen = dict(db.execute("SELECT id, name FROM g_entities"))
    kandidaten = [e for e, (b, u) in kat.items() if b == BEREICH and u == "Arbeitgeber" and typen.get(e) == "Vertrag"
                  and (zeit.get(e) or {}).get("status") in ("aktuell", "endet_bald")]
    if not kandidaten:
        return None
    zuletzt = _zuletzt(db, kandidaten)
    e = max(kandidaten, key=lambda x: zuletzt.get(x, ("", 0))[0] or "")
    _, eig = _felder(db, e, "Vertrag")
    return {"id": e, "name": namen[e], "zeit": zeit.get(e), "eigenschaften": eig, "fristen": G.fristen(db, tage=365, entity_id=e)}


def uebersicht(db, lohnverlauf=None):
    lohn = None
    if lohnverlauf:
        try:
            lohn = lohnverlauf()
        except Exception as x:          # Finanz-DB gesperrt: Rest der Seite trotzdem zeigen
            lohn = {"jahre": [], "hinweis": str(x)}
    return {"arbeitsvertrag": arbeitsvertrag(db), "bewerbungen": bewerbungen(db), "recruiter": recruiter(db),
            "lebenslauf": lebenslauf(db), "lohn": lohn}
