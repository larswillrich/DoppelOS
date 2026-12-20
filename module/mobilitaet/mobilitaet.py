"""Mobilität: Fahrzeuge aus dem Knowledge Graph mit allem, was an ihnen hängt – Leasing oder Kauf, Versicherung, Werkstatt,
Bussen, Abos – samt Zeitstatus, offenen Fristen und (mit dem Modul Finanzen) den Zahlungen dazu. Nur lesend.

Ein Fahrzeug ist ein Eintrag vom Typ Objekt im Lebensbereich «Mobilität» (kategorien.py). Verträge und Firmen gehören dazu,
wenn eine aktive Beziehung sie mit dem Fahrzeug verbindet. Der Tesla-Anschluss (anschluesse/) liefert Live-Daten nur über den
MCP-Server «tesla», weil Tesla jede Abfrage abrechnet; die Seite ruft ihn nie von selbst auf.
"""
import datetime, json, os, re
from collections import defaultdict

import graph as G
import schluesselbund
import zeit as Z

BEREICH = "Mobilität"
ART = (("Versicherungen", None, "versicherung"), ("Mobilität", "Kauf & Leasing", "finanzierung"), ("Mobilität", "Werkstatt & Prüfung", "werkstatt"),
       ("Mobilität", "Verkehr & Bußgelder", "verkehr"), ("Finanzen", "Kredite", "finanzierung"))


LADEN = re.compile(r"wallbox|ladestation|lades[aä]ule|ladel[oö]sung|ladepunkt|charg|lade-?abo", re.I)
ZWEIRAD = re.compile(r"vespa|roller|scooter|motorrad|moped|bike|velo|fahrrad", re.I)
KENNZEICHEN = re.compile(r"kennzeichen|nummernschild|licen[cs]e plate|plate", re.I)
RANG = {"aktuell": 0, "endet_bald": 1, "unklar": 2, "ehemalig": 3}
KOSTEN_MONATE = 24


def _art(kat, name=""):
    if LADEN.search(name or ""):
        return "laden"
    b, u = kat or (None, None)
    return next((a for bb, uu, a in ART if b == bb and uu in (None, u)), "sonstiges")


def _form(name):
    """Bildsymbol: auto, zweirad oder laden (aus dem Namen; nur für die Anzeige)."""
    return "laden" if LADEN.search(name) else "zweirad" if ZWEIRAD.search(name) else "auto"


def _laeuft(v):
    z = v.get("zeit") or {}
    return z.get("status") in ("aktuell", "endet_bald") and z.get("art") != "angebot"


def _rolle(f):
    """fahrzeug (genutzt oder früher genutzt), laden (Ladeinfrastruktur) oder angebot (nur Angebote, Expertisen, Vergleiche)."""
    if LADEN.search(f["name"]):
        return "laden"
    if f["kennzeichen"] or any(_laeuft(v) and v["typ"] == "Vertrag" for v in f["vertraege"]):
        return "fahrzeug"
    if any(v["art"] in ("versicherung", "werkstatt", "verkehr") for v in f["vertraege"]):
        return "fahrzeug"
    if (f["zeit"] or {}).get("status") == "ehemalig":
        return "fahrzeug"
    return "angebot"


def _zahlungen_sicher(zahl):
    """Zahlungen kommen über ein Suchwort aus dem Namen. Treffen sie viele verschiedene Empfänger (z.B. «versicherung»), ist das
    Wort zu allgemein: dann zählen sie nicht zu den Kosten."""
    empf = {re.sub(r"[^a-z]", "", (u.get("gegenpartei") or u.get("beschreibung") or "").lower())[:24] for u in zahl.get("umsaetze", [])}
    return len(empf) <= 2


def _kosten(posten, seit):
    """posten: [(art, umsatz)] → {waehrung, monate: {JJJJ-MM: {art: betrag}}, summe_12, summe_24, je_art}; jede Buchung nur einmal."""
    gesehen, monate, waehrungen = set(), defaultdict(lambda: defaultdict(float)), defaultdict(int)
    for art, u in posten:
        k = (u["datum"], u["betrag"], u.get("gegenpartei"), u.get("konto_id"))
        if k in gesehen or u["datum"] < seit or u["betrag"] >= 0:
            continue
        gesehen.add(k)
        waehrungen[u["waehrung"]] += 1
        monate[(u["waehrung"], u["datum"][:7])][art] += -u["betrag"]
    if not waehrungen:
        return None
    w = max(waehrungen, key=waehrungen.get)
    grenze12 = (datetime.date.today().replace(day=1) - datetime.timedelta(days=334)).isoformat()[:7]
    m = {mo: {a: round(b, 2) for a, b in arten.items()} for (ww, mo), arten in sorted(monate.items()) if ww == w}
    je_art = defaultdict(float)
    for mo, arten in m.items():
        for a, b in arten.items():
            if mo >= grenze12:
                je_art[a] += b
    return {"waehrung": w, "monate": m, "summe_12": round(sum(je_art.values()), 2), "je_art_12": {a: round(b, 2) for a, b in je_art.items()},
            "summe_24": round(sum(b for arten in m.values() for b in arten.values()), 2)}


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
            eintrag = {"id": v, "name": namen[v], "typ": typen[v], "art": _art(kat.get(v), namen[v]), "unter": (kat.get(v) or (None, None))[1],
                       "zeit": z or None, "eigenschaften": _eigenschaften(db, v, typen[v], 4)}
            if mit_zahlungen and typen[v] in ("Vertrag", "Organisation") and (z or {}).get("art") != "angebot":
                try:
                    zahl = mit_zahlungen(db, v, anzahl=200)
                    if zahl:
                        zahl["sicher"] = _zahlungen_sicher(zahl)
                        eintrag["zahlungen"] = zahl
                except Exception as x:          # Finanz-DB gesperrt: Seite trotzdem zeigen
                    eintrag["zahlungen_fehler"] = str(x)
            vertraege.append(eintrag)
        vertraege.sort(key=lambda x: (RANG.get((x["zeit"] or {}).get("status"), 2), x["art"], x["name"]))
        ids = [a, *dazu]
        fristen = list({f["id"]: f for e in ids for f in G.fristen(db, tage=365, entity_id=e)}.values())      # eine Frist kann mehrere betreffen
        fristen.sort(key=lambda f: (f["datum"] is None, f["datum"] or ""))
        eig = _eigenschaften(db, a, "Objekt", 10)
        kz = next((e["wert"] for e in eig if KENNZEICHEN.search(e["name"])), None)
        f = {"id": a, "name": namen[a], "form": _form(namen[a]), "kennzeichen": kz, "zeit": zeit.get(a) or None,
             "eigenschaften": eig, "vertraege": vertraege, "fristen": fristen,
             "zuletzt": max([e["datum"] for e in eig if e.get("datum")] or [None], key=lambda d: d or "")}
        f["rolle"] = _rolle(f)
        aus.append(f)
    _kosten_zuordnen(aus)
    aus.sort(key=lambda x: (RANG.get((x["zeit"] or {}).get("status"), 2), -((x.get("kosten") or {}).get("summe_12") or 0), x["name"]))
    return aus


def _posten(f):
    """Zahlungen eines Fahrzeugs: Verträge zuerst; eine Firma zählt nur, wenn kein Vertrag derselben Art Zahlungen hat
    (Versicherer zahlt man über die Police, nicht doppelt). Unsichere Zuordnungen fehlen."""
    mit = [v for v in f["vertraege"] if v.get("zahlungen") and v["zahlungen"].get("sicher")]
    arten_vertrag = {v["art"] for v in mit if v["typ"] == "Vertrag"}
    return [(v["art"], u) for v in mit if v["typ"] == "Vertrag" or v["art"] not in arten_vertrag for u in v["zahlungen"]["umsaetze"]]


def _kosten_zuordnen(fahrzeuge):
    seit = (datetime.date.today().replace(day=1) - datetime.timedelta(days=31 * (KOSTEN_MONATE - 1))).replace(day=1).isoformat()
    for f in fahrzeuge:
        f["kosten"] = _kosten(_posten(f), seit) if f["rolle"] != "angebot" else None
        for v in f["vertraege"]:                 # die Seite braucht nur die letzten Buchungen je Vertrag
            if v.get("zahlungen"):
                v["zahlungen"]["umsaetze"] = v["zahlungen"]["umsaetze"][:12]


def gesamtkosten(fahrzeuge):
    """Kosten aller Fahrzeuge und Ladeanschlüsse zusammen, geteilte Zahlungen (z.B. Verkehrsamt für zwei Fahrzeuge) einmal."""
    seit = (datetime.date.today().replace(day=1) - datetime.timedelta(days=31 * (KOSTEN_MONATE - 1))).replace(day=1).isoformat()
    return _kosten([p for f in fahrzeuge if f["rolle"] != "angebot" for p in _posten(f)], seit)


def tesla_eingerichtet():
    return schluesselbund.vorhanden("wissen-tesla")


def kilometerplaene(db, f=None):
    import kilometer as K
    return K.plaene(db, f if f is not None else fahrzeuge(db), lambda eid, typ: _eigenschaften(db, eid, typ, 200))


def uebersicht(db, mit_zahlungen=None):
    f = fahrzeuge(db, mit_zahlungen)
    return {"fahrzeuge": f, "kosten": gesamtkosten(f), "kilometer": kilometerplaene(db, f), "heute": datetime.date.today().isoformat(), "tesla": tesla_eingerichtet(),
            "tesla_mcp": os.path.join(os.path.dirname(os.path.abspath(__file__)), "anschluesse", "tesla_mcp.py")}
