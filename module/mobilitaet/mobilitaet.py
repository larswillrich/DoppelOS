"""Mobilität: Fahrzeuge aus dem Knowledge Graph mit allem, was an ihnen hängt – Leasing oder Kauf, Versicherung, Werkstatt,
Bussen, Abos – samt Zeitstatus, offenen Fristen und (mit dem Modul Finanzen) den Zahlungen dazu. Nur lesend.

Ein Fahrzeug ist ein Eintrag vom Typ Objekt im Lebensbereich «Mobilität» (kategorien.py). Verträge und Firmen gehören dazu,
wenn eine aktive Beziehung sie mit dem Fahrzeug verbindet. Der Tesla-Anschluss (anschluesse/) liefert Live-Daten nur über den
MCP-Server «tesla», weil Tesla jede Abfrage abrechnet; die Seite ruft ihn nie von selbst auf.
"""
import json, os

import graph as G
import schluesselbund
import zeit as Z

BEREICH = "Mobilität"
ART = (("Versicherungen", None, "versicherung"), ("Mobilität", "Kauf & Leasing", "finanzierung"), ("Mobilität", "Werkstatt & Prüfung", "werkstatt"),
       ("Mobilität", "Verkehr & Bußgelder", "verkehr"), ("Finanzen", "Kredite", "finanzierung"))


def _art(kat):
    b, u = kat or (None, None)
    return next((a for bb, uu, a in ART if b == bb and uu in (None, u)), "sonstiges")


def _eigenschaften(db, eid, typ, n=6):
    attrs = json.loads(db.execute("SELECT attrs FROM g_entities WHERE id=?", (eid,)).fetchone()[0] or "{}")
    return [{"name": x["name"], "wert": x["wert"], "datum": x["datum"]} for x in G.eigenschaften(db, eid, typ, G.attrs_aktiv(db, eid, attrs))[:n]]


def _kategorien(db):
    try:
        return {e: (b, u) for e, b, u in db.execute("SELECT entity_id, bereich, unter FROM g_kategorien")}
    except Exception:
        return {}


def fahrzeuge(db, mit_zahlungen=None):
    """[{id, name, zeit, eigenschaften, vertraege: [{id, name, typ, art, zeit, eigenschaften, zahlungen?}], fristen}], laufende zuerst.
    mit_zahlungen: Funktion (db, entity_id) → Zahlungen (Angebot des Moduls Finanzen) oder None."""
    kat, zeit = _kategorien(db), Z.zuordnung(db)
    typen = dict(db.execute("SELECT id, typ FROM g_entities"))
    namen = dict(db.execute("SELECT id, name FROM g_entities"))
    ich = G.hauptperson_id(db)
    autos = [e for e, (b, u) in kat.items() if b == BEREICH and u == "Fahrzeuge" and typen.get(e) == "Objekt"]
    aus = []
    for a in autos:
        dazu = {}
        for o in (r[0] for r in db.execute(f"""SELECT CASE WHEN r.src=? THEN r.dst ELSE r.src END FROM g_relations r
                                               WHERE (r.src=? OR r.dst=?) AND {G.AKTIV}""", (a, a, a))):
            if o != ich and o != a and typen.get(o) in ("Vertrag", "Organisation", "Verfahren"):
                dazu[o] = True
        vertraege = []
        for v in dazu:
            if typen[v] == "Organisation" and _art(kat.get(v)) == "sonstiges":
                continue                    # Hersteller, Händler: stehen im Graph, hier zählt, was läuft und kostet
            z = zeit.get(v, {})
            eintrag = {"id": v, "name": namen[v], "typ": typen[v], "art": _art(kat.get(v)), "unter": (kat.get(v) or (None, None))[1],
                       "zeit": z or None, "eigenschaften": _eigenschaften(db, v, typen[v], 4)}
            if mit_zahlungen and typen[v] in ("Vertrag", "Organisation"):
                try:
                    zahl = mit_zahlungen(db, v)
                    if zahl:
                        eintrag["zahlungen"] = zahl
                except Exception as x:          # Finanz-DB gesperrt: Seite trotzdem zeigen
                    eintrag["zahlungen_fehler"] = str(x)
            vertraege.append(eintrag)
        rang = {"aktuell": 0, "endet_bald": 1, "unklar": 2, "ehemalig": 3}
        vertraege.sort(key=lambda x: (rang.get((x["zeit"] or {}).get("status"), 2), x["art"], x["name"]))
        ids = [a, *dazu]
        fristen = list({f["id"]: f for e in ids for f in G.fristen(db, tage=365, entity_id=e)}.values())      # eine Frist kann mehrere betreffen
        fristen.sort(key=lambda f: (f["datum"] is None, f["datum"] or ""))
        aus.append({"id": a, "name": namen[a], "zeit": zeit.get(a) or None, "eigenschaften": _eigenschaften(db, a, "Objekt"),
                    "vertraege": vertraege, "fristen": fristen})
    aus.sort(key=lambda x: ({"aktuell": 0, "endet_bald": 1, "unklar": 2, "ehemalig": 3}.get((x["zeit"] or {}).get("status"), 2), x["name"]))
    return aus


def tesla_eingerichtet():
    return schluesselbund.vorhanden("wissen-tesla")


def uebersicht(db, mit_zahlungen=None):
    return {"fahrzeuge": fahrzeuge(db, mit_zahlungen), "tesla": tesla_eingerichtet(),
            "tesla_mcp": os.path.join(os.path.dirname(os.path.abspath(__file__)), "anschluesse", "tesla_mcp.py")}
