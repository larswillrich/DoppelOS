#!/usr/bin/env python3
"""Leitstand: lokale Website über Wissensdatenbank und Knowledge Graph (Start: Leitstand.command im Drive-Root).

Läuft nur auf 127.0.0.1 und nutzt wissen.py und graph.py, statt Logik zu duplizieren.
Lesen geschieht über eine Read-only-Verbindung. Schreibzugriffe nur durch einen Klick: Fristenstatus, Zeit-Korrekturen,
eigene To-do-Liste (todos.py), die Einstellungen samt Profilbild (einstellungen.py, einrichtung.py) und was Module anbieten
(z.B. Gesundheitsplan). Module (module.py) bringen Seiten, Stylesheets, API und lokale Dateien mit:
    /modul/<id>/<datei>      Dateien aus module/<id>/leitstand/ (nur .js, .css, .json, Bilder)
    /api/<id>/<was>          GET → haken.api(was, q, db), POST → haken.api_post(was, daten)
    /modul-datei/<id>        haken.datei(q): lokale Datei des Moduls (z.B. Aufnahmen neben der Gesundheitsdatenbank)
Warten neue Dateien, bittet die Website beim Öffnen die Menüleisten-App um einen Ablagelauf und zeigt seinen Fortschritt (ablauf.py).
Selbst startet sie weder Modelle noch Läufe; Google, CDNs oder andere externe Dienste ruft sie nicht auf.
Einzige weitere lokale Verbindung: Ollama (127.0.0.1) für die Bedeutungssuche.
"""
import sys
sys.dont_write_bytecode = True

from pathlib import Path

import argparse, base64, binascii, collections, contextlib, csv, datetime, io, json, math, mimetypes, os, pwd, re, shutil, sqlite3, subprocess, threading, urllib.parse, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "wissen"))
import sqlite_vec  # noqa: E402
import wissen as W  # noqa: E402
import graph as G  # noqa: E402
import kategorien as K  # noqa: E402
import module as M  # noqa: E402
import todos  # noqa: E402
import ablauf  # noqa: E402
import einrichtung
import pakete  # noqa: E402
import mcp_liste  # noqa: E402
from pfade import APP, ARCHIV, BEREICHE, E, EINGAENGE as NEBENEINGAENGE, EINGANG, EINSTELLUNGEN, INBOX  # noqa: E402

STATIC = os.path.join(HIER, "static")
MODULE_AN = M.aktiv(EINSTELLUNGEN)      # eingeschaltete Module, mit denen dieser Dienst läuft
MODUL = {m.id: m for m in MODULE_AN}
ZUORDNUNG = os.path.join(W.DRIVE, "_System", "Leitstand", "ziele_zuordnung.json")   # Konfiguration bleibt im Drive
ANALYSE = os.path.join(W.DRIVE, "_System", "Scan-Sortierer", "Ablage-Zusammenfassungen.md")
PORT, ABSTAND = 8787, 787      # die Finanz-App läuft immer ABSTAND Ports tiefer (8000); so rechnen auch finanzseite.js und nav.js
LAGE_JE_ZIEL = 8
EINGAENGE = [EINGANG, *NEBENEINGAENGE, *(f"{b}/{INBOX}" for b in BEREICHE)]
STAND = E.stand(EINSTELLUNGEN)      # Einstellungen, mit denen dieser Dienst läuft
ABLAUF = os.environ.get("ABLAGE_STATUS") or os.path.expanduser("~/.local/share/wissen/ablage_status.json")
BILD_MAX = 3_000_000                 # Profilbild als base64; die Seite verkleinert es vorher auf 512 px

# Zugangsdaten gehören nicht in die Oberfläche (die Extraktion lässt sie weg, das hier ist die zweite Sicherung).
GEHEIM = re.compile(r"passwor|kennwort|(^|\W)pin(\W|$)|(^|\W)puk(\W|$)|(^|\W)tan(\W|$)|cvv|cvc|token|secret|api.?key|zugangsdaten|^zugang$|login|benutzername", re.I)

# Beziehungstypen sind ein festes Vokabular (G.REL_TYPEN); jede Art gehört genau einer Familie. Der Originaltyp bleibt in den Details sichtbar.
FAMILIEN = {
    "Familie": ["verheiratet_mit", "verlobt_mit", "partner_von", "kind_von", "geschwister_von"],
    "Gesundheit": ["patient_bei"],
    "Versicherung": ["versichert_bei"],
    "Wohnen": ["mietet", "vermietet", "wohnt_in", "inseriert_bei", "verwaltet"],
    "Besitz": ["besitzt", "teil_von"],
    "Finanzen": ["schuldet", "zahlt_an", "stellt_rechnung_an", "gefuehrt_bei", "finanziert"],
    "Recht & Behörden": ["beantragt", "veranlagt", "stellt_aus", "vertritt", "bearbeitet"],
    "Bildung": ["studiert_an"],
    "Karriere": ["arbeitet_bei", "bewirbt_sich_bei", "leitet", "autor_von", "verlegt", "vermittelt", "betreut", "interessiert_an"],
    "Verträge & Kunden": ["vertragspartner_von", "kunde_von", "kuendigt", "bietet_an", "betreibt", "beauftragt", "erbringt_leistung_fuer",
                          "bucht", "nutzt", "mitglied_bei"],
    "Kommunikation": ["kontaktiert"],
}
ALLGEMEIN = "Allgemein"     # beteiligt_an, betrifft, bezug, ersetzt und alles, was (noch) nicht im Vokabular steht
FAM_VON = {t: n for n, l in FAMILIEN.items() for t in l}
FAM_NAMEN = list(FAMILIEN) + [ALLGEMEIN]


def familie(typ):
    return FAM_VON.get(typ, ALLGEMEIN)


# ---------------------------------------------------------------- Datenbank
def lesen():
    """Read-only-Verbindung: Seiten können den Index nicht verändern."""
    db = sqlite3.connect(f"file:{urllib.parse.quote(W.DB_PATH)}?mode=ro", uri=True, timeout=30)
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)
    db.execute("PRAGMA busy_timeout=30000")
    return db


def stand():
    """Ändert sich, sobald der Index geschrieben wird."""
    t = []
    for s in ("", "-wal"):
        try:
            st = os.stat(W.DB_PATH + s)
            t += [st.st_mtime_ns, st.st_size]
        except OSError:
            t += [0, 0]
    return tuple(t)


_cache, _cache_lock = {}, threading.Lock()


def gecached(name, bauen):
    s = stand()
    with _cache_lock:
        c = _cache.get(name)
        if c and c[0] == s:
            return c[1]
    wert = bauen()
    with _cache_lock:
        _cache[name] = (s, wert)
    return wert


def docdatum(g_datum, d_datum):
    return (g_datum or d_datum or "") or ""


# ---------------------------------------------------------------- Graph
ZEIT_KURZ = {"aktuell": "a", "endet_bald": "b", "ehemalig": "e", "unklar": "u"}     # Status aus zeit.py, kurz für den Browser


def graph_daten():
    db = lesen()
    try:
        heute = datetime.date.today().isoformat()
        nodes = {}
        for eid, typ, name, m, last in db.execute("""
                SELECT e.id, e.typ, e.name, COUNT(m.doc_id), MAX(COALESCE(NULLIF(g.datum,''), d.date))
                FROM g_entities e LEFT JOIN g_mentions m ON m.entity_id=e.id
                LEFT JOIN docs d ON d.id=m.doc_id LEFT JOIN g_docs g ON g.doc_id=d.id GROUP BY e.id"""):
            nodes[eid] = {"id": eid, "t": typ, "n": name, "m": m, "l": last or "", "d": 0, "f": 0, "u": 0}
        for eid, datum in db.execute("SELECT entity_id, datum FROM g_fristen WHERE status='offen' AND entity_id IS NOT NULL"):
            if eid in nodes:
                nodes[eid]["f"] += 1
                if datum and datum < heute:
                    nodes[eid]["u"] += 1
        paare = {}
        for src, typ, dst, datum in db.execute(f"""SELECT r.src, r.typ, r.dst, COALESCE(NULLIF(g.datum,''), d.date) FROM g_relations r
                  JOIN docs d ON d.id=r.doc_id LEFT JOIN g_docs g ON g.doc_id=r.doc_id WHERE {G.AKTIV}"""):     # widerlegte/überholte nicht
            if src not in nodes or dst not in nodes or src == dst:
                continue
            k = (min(src, dst), max(src, dst))
            p = paare.setdefault(k, {"n": 0, "typen": collections.Counter(), "richtung": collections.Counter(), "typ_richtung": collections.Counter(), "l": ""})
            p["n"] += 1
            p["typen"][typ] += 1
            p["richtung"][(src, dst)] += 1
            p["typ_richtung"][(typ, src, dst)] += 1
            p["l"] = max(p["l"], datum or "")
        kanten = []
        for k, p in paare.items():
            fam = collections.Counter()
            for typ, c in p["typen"].items():
                fam[familie(typ)] += c
            spezifisch = [(c, f) for f, c in fam.items() if f != ALLGEMEIN]
            haupt = max(spezifisch)[1] if spezifisch else ALLGEMEIN
            label = max((t for t in p["typen"] if familie(t) == haupt), key=lambda t: p["typen"][t])
            s, t = p["richtung"].most_common(1)[0][0]
            # Verwandtschaft bestimmt die Linie, auch wenn «kontaktiert» oder «zahlt an» häufiger vorkommt: Mutter bleibt Mutter
            verwandt = [ty for ty in p["typen"] if ty in G.VERWANDTSCHAFT]
            if verwandt:
                label = max(verwandt, key=lambda ty: p["typen"][ty])
                haupt = familie(label)
                s, t = max(((a, b) for ty, a, b in p["typ_richtung"] if ty == label), key=lambda r: p["typ_richtung"][(label, *r)])
            nodes[s]["d"] += 1
            nodes[t]["d"] += 1
            kanten.append({"s": s, "t": t, "n": p["n"], "h": FAM_NAMEN.index(haupt), "fam": [FAM_NAMEN.index(f) for f in fam],
                           "lab": label.replace("_", " "), "l": p["l"]})
        # Gemeinsam erwähnt (graph.gemeinsam_erwaehnt): oft zusammen vorkommend, ohne festgehaltene Beziehung.
        # Schwächer als eine Beziehung, deshalb eigens markiert (z=1) und ohne Einfluss auf d.
        ich = db.execute("SELECT id FROM g_entities WHERE name=?", (G.HAUPTPERSON,)).fetchone()
        for a, b, n, l in G.gemeinsam_erwaehnt(db):
            if (a, b) in paare or a not in nodes or b not in nodes:
                continue
            kanten.append({"s": a, "t": b, "n": n, "h": FAM_NAMEN.index(ALLGEMEIN), "fam": [FAM_NAMEN.index(ALLGEMEIN)],
                           "lab": "gemeinsam erwähnt", "l": l or "", "z": 1})
        # Hierarchie: b = Lebensbereich, u = Unterkategorie (Indizes in "ordnung"); ohne Einordnung landet ein Knoten in Sonstiges
        bereiche = list(K.ORDNUNG)
        try:
            zu = dict(((e, (b, u)) for e, b, u in db.execute("SELECT entity_id, bereich, unter FROM g_kategorien")))
        except sqlite3.OperationalError:
            zu = {}
        for eid, k in nodes.items():
            b, u = zu.get(eid, ("Sonstiges", "Sonstiges"))
            if b not in K.ORDNUNG or u not in K.ORDNUNG[b]:
                b, u = "Sonstiges", "Sonstiges"
            k["b"], k["u"] = bereiche.index(b), K.ORDNUNG[b].index(u)
        # Zugehörigkeit (persona.py), Zeit (zeit.py) und Firmengruppe (gruppen.py), soweit schon berechnet; die Module legen
        # ihre Tabellen selbst an, hier wird nur gelesen
        for sql, setzen in (
                ("SELECT entity_id, personen, rolle FROM g_persona", lambda k, r: k.update(p=json.loads(r[1] or "[]"), pr=r[2] or "")),
                ("SELECT entity_id, status, von, bis, quelle FROM g_zeit", lambda k, r: k.update(zs=ZEIT_KURZ.get(r[1], "u"), zv=r[2] or "", zb=r[3] or "",
                                                                                    **({"zk": 1} if r[4] == "hand" else {}))),
                ("SELECT entity_id, gruppe FROM g_gruppen", lambda k, r: k.update(gr=r[1]))):
            try:
                for r in db.execute(sql):
                    if r[0] in nodes:
                        setzen(nodes[r[0]], r)
            except (sqlite3.OperationalError, ValueError):
                pass
        fam = G.familie(db)
        weitere = G.erweiterte_familie(db, fam)                    # zweiter Ring: Stiefvater, Schwägerin, Nichten/Neffen, Großeltern
        return {"ich": ich[0] if ich else None, "familie": fam, "weitere_familie": weitere,
                "kontakte": G.wichtige_kontakte(db, gesamt=30, ohne={f["id"] for f in fam + weitere}), "familien": FAM_NAMEN, "typen": G.TYPEN,
                "ordnung": [[b, u] for b, u in K.ORDNUNG.items()],
                "knoten": list(nodes.values()), "kanten": kanten}
    finally:
        db.close()


def entitaet(db, eid):
    d = G.entity_detail(db, eid, max_docs=40, liste=True)
    if not d:
        return None
    d["eigenschaften"] = {k: v for k, v in d["eigenschaften"].items() if not GEHEIM.search(k)}
    d["eigenschaften_liste"] = [x for x in d.get("eigenschaften_liste", []) if not GEHEIM.search(x["name"])]
    d.pop("beziehungen", None)      # kommt im Browser aus dem Graph; Belege holt /api/kante
    alle = fristen_anreichern(db, [f for f in G.fristen(db, entity_id=eid, alle=True) if f["status"] == "offen"])
    d["offene_fristen"] = alle
    return d


def kante(db, a, b):
    rows = db.execute("""SELECT s.name, r.typ, t.name, r.von, r.bis, r.details, d.path, COALESCE(NULLIF(g.datum,''), d.date)
              FROM g_relations r JOIN g_entities s ON s.id=r.src JOIN g_entities t ON t.id=r.dst JOIN docs d ON d.id=r.doc_id
              LEFT JOIN g_docs g ON g.doc_id=r.doc_id
              WHERE ((r.src=? AND r.dst=?) OR (r.src=? AND r.dst=?)) AND """ + G.AKTIV + " ORDER BY 8 DESC LIMIT 100", (a, b, b, a)).fetchall()
    belege = [{"von_name": x[0], "typ": x[1].replace("_", " "), "familie": familie(x[1]), "nach_name": x[2], "von": x[3], "bis": x[4],
               "details": x[5], "pfad": x[6], "datum": x[7]} for x in rows]
    if not belege:      # Keine festgehaltene Beziehung: die Dokumente, die beide erwähnen
        namen = dict(db.execute("SELECT id, name FROM g_entities WHERE id IN (?, ?)", (a, b)))
        for pfad, datum, zus in G.gemeinsam_belege(db, a, b):
            belege.append({"von_name": namen.get(a, ""), "typ": "gemeinsam erwähnt", "familie": "kein ausdrücklicher Bezug", "nach_name": namen.get(b, ""),
                           "von": None, "bis": None, "details": zus, "pfad": pfad, "datum": datum})
    return belege


# ---------------------------------------------------------------- Fristen & Ziele
def zuordnung():
    try:
        with open(ZUORDNUNG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def ziele_lesen():
    """Abschnitte aus Ziele.md: Nora pflegt die Datei, also werden Titel und Priorität jedes Mal von dort gelesen."""
    text, out = G.ziele_text(), []
    regeln = zuordnung()
    for m in re.finditer(r"^##\s+(\d+)\.\s*(.+?)\s*\((P\d)([^)]*)\)\s*\n(.*?)(?=^##\s|\Z)", text, re.M | re.S):
        titel = m.group(2)
        regel = next((r for r in regeln if r["ziel"].lower() in titel.lower()), None)
        punkte = re.findall(r"^- (.+)$", m.group(5), re.M)
        out.append({"nr": int(m.group(1)), "titel": titel, "prio": m.group(3), "zusatz": m.group(4).strip(" –-"),
                    "leitsatz": punkte[0] if punkte else "", "pfade": regel["pfade"] if regel else [],
                    "fokus_namen": regel.get("fokus", []) if regel else []})
    return out


def ziel_von(pfad, ziele):
    """Spezifischster Pfad gewinnt, damit ein Unterthema nicht im übergeordneten Ordner aufgeht."""
    best, laenge = None, -1
    for z in ziele:
        for p in z["pfade"]:
            if (pfad == p or pfad.startswith(p + "/")) and len(p) > laenge:
                best, laenge = z["titel"], len(p)
    return best


def fristen_anreichern(db, fr, ziele=None):
    ziele = ziele if ziele is not None else ziele_lesen()
    ids = {i: None for f in fr for i in f["ids"][:1]}
    if ids:
        for fid, eid in db.execute(f"SELECT id, entity_id FROM g_fristen WHERE id IN ({','.join('?' * len(ids))})", list(ids)):
            ids[fid] = eid
    heute = datetime.date.today()
    in_liste = todos.uebernommen()
    for f in fr:
        f["in_liste"] = todos.steht_drin(f["was"], f["datum"], in_liste)
        f["entity_id"] = ids.get(f["ids"][0])
        f["ziel"] = ziel_von(f["quelle"], ziele)
        if f["status"] == "offen" and f["datum"]:
            try:
                f["tage"] = (datetime.date.fromisoformat(f["datum"]) - heute).days
            except ValueError:
                f["tage"] = None
        else:
            f["tage"] = None
    return fr


def alle_fristen(db):
    """Alle offenen, ruhenden und bearbeiteten. Ausgeblendete (Themen laut Einstellungen, Archiv) bleiben ausgeblendet; 'ruhend' gilt nirgends als offen."""
    return fristen_anreichern(db, [f for f in G.fristen(db, alle=True) if f["status"] != "ausgeblendet"])


# ---------------------------------------------------------------- Leitstand
def letzte_zeile_csv(pfad):
    """Letzter Datensatz einer CSV, ohne die ganze Datei zu lesen."""
    try:
        with open(pfad, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 16384))
            stueck = f.read().decode("utf-8", "replace")
        rows = list(csv.reader(io.StringIO(stueck)))
        return rows[-1][0] if rows and rows[-1] else None
    except OSError:
        return None


def eingang_zaehlen():
    out = {}
    for name in EINGAENGE:
        n = 0
        for dp, dn, fn in os.walk(os.path.join(W.DRIVE, name)):
            dn[:] = [d for d in dn if not d.startswith(".")]
            n += sum(1 for f in fn if not f.startswith((".", "~$")) and f not in ("Thumbs.db", "desktop.ini", "Icon\r"))
        out[name] = n
    return out


# ---------------------------------------------------------------- Einstellungen
def ablage_laeuft():
    """Läuft gerade eine Ablage? Dann bleiben Ordner und Regeln, wie sie sind: Ein Wechsel mittendrin verteilte die Dateien auf zwei Orte."""
    try:
        with open(ABLAUF, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("ende") or not d.get("pid"):
            return False
        os.kill(int(d["pid"]), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def profil(e=None):
    e = e or E.laden()
    try:
        bild = int(os.path.getmtime(E.BILD))
    except OSError:
        bild = 0
    return {"name": e["profil"]["name"], "rufname": e["profil"]["rufname"], "sprache": e["sprache"], "eingerichtet": e["eingerichtet"],
            "mails": e["schritte"]["mails"], "bild": bild}


def eigene_woerter():
    """{deutsch: englisch} aus woerter-en.json neben den Einstellungen: Begriffe, die nur in den eigenen Dokumenten vorkommen."""
    try:
        with open(os.path.join(os.path.dirname(E.DATEI), "woerter-en.json"), encoding="utf-8") as f:
            w = json.load(f)
        return {k: v for k, v in w.items() if isinstance(v, str)} if isinstance(w, dict) else {}
    except (OSError, ValueError):
        return {}


def modul_woerter():
    """Englisch der eingeschalteten Module (modul.json → leitstand.sprache_en)."""
    aus = {}
    for m in MODULE_AN:
        datei = (m.leitstand or {}).get("sprache_en")
        if datei and os.path.isfile(m.pfad(datei)):
            with open(m.pfad(datei), encoding="utf-8") as f:
                aus.update(json.load(f))
    return aus


def mit_namen(body):
    """Eigene Seiten und Texte nennen die App DoppelOS; ausgeliefert wird der eingestellte Name."""
    return body.replace(b"DoppelOS", APP.encode())


def einstellungen_zeigen():
    e = E.laden()
    wurzel = E.voll(e["ablage"]["ordner"])
    try:
        vorhanden = sorted(W.N(x.name) for x in os.scandir(wurzel) if x.is_dir() and not x.name.startswith((".", "_")))
    except OSError:
        vorhanden = None
    try:
        mcp, mcp_fehler = mcp_liste.liste(e), ""
    except E.Datenfehler as x:
        mcp, mcp_fehler = [], str(x)
    return {"einstellungen": e, "mcp": mcp, "mcp_fehler": mcp_fehler, "profil": profil(e), "vorhanden": vorhanden, "fehlt": einrichtung.fehlt(e), "laeuft": ablage_laeuft(),
            "neustart": E.stand(e) != STAND, "datei": E.kurz(E.DATEI),
            "module": [{"id": m.id, "name": m.name, "beschreibung": m.beschreibung, "en": m.en or {}, "felder": m.felder,
                        "braucht": m.braucht, "optional": m.optional} for m in M.alle()],
            "vorschlag": "" if e["eingerichtet"] else pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0],
            "region": E.region(e), "laender": [{"land": k, "name": p["name"], "waehrung": p["waehrung"], "zeitzone": p["zeitzone"],
                                                 "zahlenformat": p["zahlenformat"]} for k, p in sorted(pakete.laender().items())]}


def einstellungen_speichern(neu):
    alt = E.laden()
    neu = E.pruefen({**alt, **{k: v for k, v in neu.items() if k in E.STANDARD}, "eingerichtet": True})
    if E.stand(neu) != E.stand(alt):
        if ablage_laeuft():
            raise E.Datenfehler("Gerade läuft eine Ablage. Ordner, Name und Regeln lassen sich danach ändern.")
        if E.person(alt)[0] != E.person(neu)[0] and os.path.exists(W.DB_PATH):
            with contextlib.closing(W.connect()) as db:
                G.hauptperson_umbenennen(db, E.person(alt)[0], E.person(neu)[0])
        if alt["daten"]["wissen"] != neu["daten"]["wissen"]:
            einrichtung.wissen_umziehen(alt["daten"]["wissen"], neu["daten"]["wissen"])
    E.speichern(neu)
    return einstellungen_zeigen()


def bild_speichern(daten):
    """JPEG aus der Seite (dort zugeschnitten), None entfernt das Bild."""
    if daten is None:
        with contextlib.suppress(FileNotFoundError):
            os.remove(E.BILD)
        return
    try:
        roh = base64.b64decode(daten, validate=True)
    except (binascii.Error, TypeError, ValueError):
        raise E.Datenfehler("Bild nicht lesbar") from None
    if not roh.startswith(b"\xff\xd8\xff"):
        raise E.Datenfehler("Bild nicht lesbar")
    os.makedirs(os.path.dirname(E.BILD), exist_ok=True)
    with open(os.open(E.BILD + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(roh)
    os.replace(E.BILD + ".tmp", E.BILD)


def ordnerwahl(pfad):
    """Unterordner für die Ordnerauswahl: nur Namen, keine Dateien."""
    voll = E.voll(pfad or "~")
    while not os.path.isdir(voll):
        voll = os.path.dirname(voll)
    try:
        namen = sorted((x.name for x in os.scandir(voll) if x.is_dir() and not x.name.startswith(".")), key=str.lower)
    except OSError:
        raise E.Datenfehler("Kein Zugriff auf diesen Ordner (macOS: Systemeinstellungen → Datenschutz & Sicherheit → Dateien und Ordner)") from None
    cloud = os.path.expanduser("~/Library/CloudStorage")
    orte = [("Benutzerordner", "~"), ("Dokumente", "~/Documents")]
    with contextlib.suppress(OSError):
        orte += [(x.split("-")[0], E.kurz(os.path.join(cloud, x))) for x in sorted(os.listdir(cloud)) if not x.startswith(".")]
    if os.path.isdir(os.path.expanduser("~/Library/Mobile Documents/com~apple~CloudDocs")):
        orte.append(("iCloud Drive", "~/Library/Mobile Documents/com~apple~CloudDocs"))
    return {"pfad": E.kurz(voll), "oben": E.kurz(os.path.dirname(voll)), "ordner": namen, "orte": [{"name": n, "pfad": p} for n, p in orte]}


def ollama_laeuft():
    try:
        urllib.request.urlopen(W.OLLAMA_URL + "/api/version", timeout=1)
        return True
    except Exception:
        return False


def lagebild(db, fr, ziele, gd):
    """Knoten: Ziele und die Vorgänge, an denen jetzt etwas hängt (überfällig oder ≤30 Tage), dazu die Fokus-Entitäten."""
    namen = {n["id"]: n for n in gd["knoten"]}
    punkte = collections.defaultdict(lambda: {"u": 0, "b": 0, "ziele": collections.Counter()})
    for f in fr:
        if f["status"] != "offen" or f["tage"] is None or f["tage"] > 30 or not f["entity_id"]:
            continue
        p = punkte[f["entity_id"]]
        p["u" if f["tage"] < 0 else "b"] += 1
        p["ziele"][f["ziel"] or "Weitere"] += 1
    rang = sorted(punkte.items(), key=lambda kv: (-(kv[1]["u"] * 3 + kv[1]["b"]), kv[0]))
    knoten, kanten, gesehen = [], [], set()
    ziel_ids, je_ziel, mehr = {}, collections.Counter(), collections.Counter()
    for z in ziele:
        ziel_ids[z["titel"]] = f"z{z['nr']}"
        knoten.append({"id": f"z{z['nr']}", "ziel": z["titel"], "prio": z["prio"], "n": z["titel"]})
    for eid, p in rang:
        if eid not in namen or eid == gd["ich"]:
            continue
        ziel = p["ziele"].most_common(1)[0][0]
        if ziel not in ziel_ids:
            ziel_ids[ziel] = "zx"
            knoten.append({"id": "zx", "ziel": "Weitere", "prio": "", "n": "Weitere"})
        if je_ziel[ziel] >= LAGE_JE_ZIEL:       # Wichtigste zuerst; der Rest steht als Zähler am Ziel und in der Fristenliste
            mehr[ziel] += 1
            continue
        je_ziel[ziel] += 1
        gesehen.add(eid)
        n = namen[eid]
        knoten.append({"id": str(eid), "eid": eid, "t": n["t"], "n": n["n"], "u": p["u"], "b": p["b"]})
        kanten.append({"s": str(eid), "t": ziel_ids[ziel], "ziel": True})
    for k in knoten:
        if k.get("ziel") and mehr[k["ziel"]]:
            k["mehr"] = mehr[k["ziel"]]
    for z in ziele:
        for name in z["fokus_namen"]:
            t = G.find_entities(db, name, limit=1)
            if not t or t[0]["id"] == gd["ich"]:
                continue
            eid = t[0]["id"]
            z.setdefault("fokus", []).append({"id": eid, "name": t[0]["name"], "typ": t[0]["typ"]})
            if eid not in gesehen and eid in namen:
                gesehen.add(eid)
                knoten.append({"id": str(eid), "eid": eid, "t": namen[eid]["t"], "n": namen[eid]["n"], "u": 0, "b": 0})
                kanten.append({"s": str(eid), "t": ziel_ids[z["titel"]], "ziel": True})
    for k in gd["kanten"]:
        if k["s"] in gesehen and k["t"] in gesehen:
            kanten.append({"s": str(k["s"]), "t": str(k["t"]), "lab": k["lab"]})
    return {"knoten": knoten, "kanten": kanten}


def leitstand():
    db = lesen()
    try:
        heute = datetime.date.today()
        ziele = ziele_lesen()
        gd = gecached("graph", graph_daten)
        fr = alle_fristen(db)
        offen = [f for f in fr if f["status"] == "offen"]
        datiert = [f for f in offen if f["tage"] is not None]
        todos = [f for f in offen if f["art"] == "todo"]     # To-dos getrennt von Fristen & Terminen; ruhende zählen nicht als offen
        zahl = {"ueberfaellig": sum(f["tage"] < 0 for f in datiert), "t7": sum(0 <= f["tage"] <= 7 for f in datiert),
                "t30": sum(0 <= f["tage"] <= 30 for f in datiert), "ohne_datum": sum(f["datum"] is None for f in offen), "offen": len(offen),
                "fristen": len(offen) - len(todos), "fristen_ohne_datum": sum(f["datum"] is None for f in offen if f["art"] != "todo"),
                "todos": len(todos), "todos_ohne_datum": sum(f["datum"] is None for f in todos),
                "ruhend": sum(f["status"] == "ruhend" for f in fr)}

        # Fristen je Woche: überfällig als eigene Säule, dann 12 Wochen ab Montag dieser Woche
        montag = heute - datetime.timedelta(days=heute.weekday())
        wochen = [{"label": "Überfällig", "n": zahl["ueberfaellig"], "ueberfaellig": True}]
        for i in range(12):
            a = montag + datetime.timedelta(weeks=i)
            b = a + datetime.timedelta(days=6)
            wochen.append({"label": a.strftime("%d.%m."), "bis": b.strftime("%d.%m."), "kw": a.isocalendar()[1],
                           "n": sum(1 for f in datiert if f["tage"] >= 0 and a.isoformat() <= f["datum"] <= b.isoformat())})

        # Jetzt handeln: Überfälliges und die nächsten 14 Tage, zuerst nach Zielpriorität
        rang = {z["titel"]: (z["prio"], 0 if "zeitkritisch" in z["zusatz"].lower() else 1) for z in ziele}
        dringend = [f for f in datiert if f["tage"] <= 14]
        dringend.sort(key=lambda f: (*rang.get(f["ziel"], ("P9", 1)), f["datum"]))

        for z in ziele:
            eigene = [f for f in offen if f["ziel"] == z["titel"]]
            mit_datum = sorted((f for f in eigene if f["tage"] is not None and f["tage"] >= 0), key=lambda f: f["datum"])
            z["fristen_offen"] = len(eigene)
            z["ueberfaellig"] = sum(1 for f in eigene if f["tage"] is not None and f["tage"] < 0)
            z["naechste"] = mit_datum[0] if mit_datum else None
            n, last = 0, ""
            for p in z["pfade"]:
                r = db.execute("SELECT COUNT(*), MAX(date) FROM docs WHERE path>=? AND path<?", (p + "/", p + "/￿")).fetchone()
                n += r[0]
                last = max(last, r[1] or "")
            z["dokumente"], z["zuletzt"] = n, last
        bild = lagebild(db, offen, ziele, gd)

        # Bereiche: Dokumente und offene Fristen je Ablageordner
        bereiche = {}
        for path, date in db.execute("SELECT path, date FROM docs WHERE path LIKE '%/%/%'"):
            k = "/".join(path.split("/")[:2])
            b = bereiche.setdefault(k, {"pfad": k, "n": 0, "fristen": 0, "zuletzt": ""})
            b["n"] += 1
            b["zuletzt"] = max(b["zuletzt"], date or "")
        for f in offen:
            k = "/".join(f["quelle"].split("/")[:2])
            if k in bereiche:
                bereiche[k]["fristen"] += 1

        neu = [{"pfad": p, "datum": d, "typ": t, "zusammenfassung": z, "indexiert": i} for p, d, t, z, i in db.execute("""
                SELECT d.path, COALESCE(NULLIF(g.datum,''), d.date), g.doc_typ, g.zusammenfassung, d.indexed_at
                FROM docs d LEFT JOIN g_docs g ON g.doc_id=d.id WHERE d.path LIKE '%/%' ORDER BY d.indexed_at DESC, d.id DESC LIMIT 12""")]
        verfahren = G.laufende(db, "Verfahren", jahre=1, limit=8)
        for v in verfahren:
            v.pop("eigenschaften", None)

        idx = W.status(db)
        g = G.stats(db)
        ablage = letzte_zeile_csv(os.path.join(W.DRIVE, "_System", "Scan-Sortierer", "log.csv"))
        mail = letzte_zeile_csv(os.path.join(W.DRIVE, "_System", "Mail", "mail_log.csv"))
        return {"heute": heute.isoformat(), "zahl": zahl, "wochen": wochen, "dringend": dringend,
                "ziele": ziele, "lagebild": bild, "bereiche": sorted(bereiche.values(), key=lambda b: b["pfad"]),
                "neu": neu, "verfahren": verfahren, "doppeleintraege": G.dubletten_vorschlaege(db, limit=20),
                "system": {"index": {"dokumente": idx["dokumente"], "ohne_text": idx["ohne_text"], "zuletzt": idx["zuletzt_indexiert"]},
                           "graph": g, "kanten": len(gd["kanten"]), "ablage": ablage, "mail": mail,
                           "eingang": eingang_zaehlen(), "ollama": ollama_laeuft()}}
    finally:
        db.close()


# ---------------------------------------------------------------- Bibliothek & Dokumente
def regal_ordner():
    """[(Titel, Ordner)]: eingestellte Regale, dazu je Bereich die Unterordner, die in keinem stehen. So fehlt auch ein neuer Ordner nicht."""
    def unter(pfad=""):
        try:
            return sorted(W.N(x.name) for x in os.scandir(os.path.join(W.DRIVE, pfad)) if x.is_dir() and not x.name.startswith((".", "_")))
        except OSError:
            return []
    aus = [(r["titel"], list(r["ordner"])) for r in EINSTELLUNGEN["ablage"]["regale"]]
    vergeben, rand = {o for _, os_ in aus for o in os_}, []
    for b in BEREICHE:
        rand += [f"{b}/{x}" for x in (INBOX, ARCHIV) if x in unter(b)]
        rest = [f"{b}/{x}" for x in unter(b) if x not in (INBOX, ARCHIV) and f"{b}/{x}" not in vergeben]
        if rest:
            aus.append((b, rest))
    weitere = [x for x in unter() if x not in vergeben and x not in BEREICHE and x not in (EINGANG, *NEBENEINGAENGE)]
    return aus + [(t, o) for t, o in (("Weitere Ordner", weitere), ("Eingang & Archiv", sorted(rand, key=lambda p: ARCHIV in p))) if o]


def ordner_info(db, pfad):
    r = db.execute("SELECT COUNT(*), MAX(date) FROM docs WHERE path>=? AND path<?", (pfad + "/", pfad + "/￿")).fetchone()
    return {"pfad": pfad, "name": pfad.split("/")[-1], "n": r[0], "zuletzt": r[1] or ""}


def regale():
    db = lesen()
    try:
        return [{"titel": t, "ordner": [ordner_info(db, p) for p in ps]} for t, ps in regal_ordner()]
    finally:
        db.close()


def baum(db, pfad):
    pfad = W.N(pfad).strip("/")
    ordner = collections.OrderedDict()
    dok = []
    rows = db.execute("""SELECT d.path, d.date, d.ext, d.size, g.doc_typ, g.zusammenfassung, COALESCE(NULLIF(g.datum,''), d.date)
                         FROM docs d LEFT JOIN g_docs g ON g.doc_id=d.id WHERE d.path>=? AND d.path<? ORDER BY d.path""",
                      (pfad + "/", pfad + "/￿"))
    for path, date, ext, size, typ, zus, datum in rows:
        rest = path[len(pfad) + 1:]
        if "/" in rest:
            k = rest.split("/")[0]
            o = ordner.setdefault(k, {"pfad": f"{pfad}/{k}", "name": k, "n": 0, "zuletzt": ""})
            o["n"] += 1
            o["zuletzt"] = max(o["zuletzt"], date or "")
        else:
            dok.append({"pfad": path, "name": rest, "datum": datum or "", "ext": ext, "groesse": size, "typ": typ or "", "zusammenfassung": zus or ""})
    dok.sort(key=lambda d: d["datum"], reverse=True)
    return {"pfad": pfad, "ordner": list(ordner.values()), "dokumente": dok[:500], "dokumente_gesamt": len(dok)}


def dokument(db, pfad):
    pfad = W.N(pfad)
    r = db.execute("""SELECT d.id, d.path, d.ext, d.size, d.date, d.text_len, d.indexed_at, g.doc_typ, g.zusammenfassung, g.datum
                      FROM docs d LEFT JOIN g_docs g ON g.doc_id=d.id WHERE d.path=?""", (pfad,)).fetchone()
    if not r:
        return None
    ents, rels = G.doc_graph(db, r[0])
    fr = db.execute("SELECT art, beschreibung, datum, betrag, status FROM g_fristen WHERE doc_id=? AND status!='ausgeblendet' ORDER BY datum IS NULL, datum", (r[0],)).fetchall()
    text = W.document_text(db, r[1], max_chars=60000) or ""
    return {"pfad": r[1], "name": os.path.basename(r[1]), "ext": r[2], "groesse": r[3], "datum": r[9] or r[4] or "", "text_laenge": r[5], "indexiert": r[6],
            "typ": r[7] or "", "zusammenfassung": r[8] or "", "inline": r[2] in INLINE,
            "entitaeten": [{"id": e[0], "typ": e[1], "name": e[2], "rolle": e[3]} for e in ents],
            "beziehungen": [{"von": x[0], "typ": x[1].replace("_", " "), "nach": x[2]} for x in rels],
            "fristen": [{"art": f[0], "was": f[1], "datum": f[2], "betrag": f[3], "status": f[4]} for f in fr],
            "text": text, "text_gekuerzt": bool(r[5] and r[5] > 60000)}


def suche(db, q, bereich=None, von=None, bis=None, anzahl=20):
    entitaeten = G.find_entities(db, q, limit=8)
    modus = "hybrid"
    try:
        treffer = W.search(db, q, bereich=bereich, von=von, bis=bis, anzahl=anzahl)
    except Exception:           # Ollama nicht erreichbar: Stichwortsuche funktioniert trotzdem
        modus, treffer = "stichwort", stichwort(db, q, bereich, von, bis, anzahl)
    for d in treffer:
        r = db.execute("SELECT g.doc_typ, g.zusammenfassung FROM docs x LEFT JOIN g_docs g ON g.doc_id=x.id WHERE x.path=?", (d["pfad"],)).fetchone()
        d["typ"], d["zusammenfassung"] = (r[0] or "", r[1] or "") if r else ("", "")
    return {"modus": modus, "entitaeten": entitaeten, "dokumente": treffer}


def stichwort(db, q, bereich, von, bis, anzahl):
    fq = W._fts_query(q)
    if not fq:
        return []
    out = {}
    for path, date, text in db.execute("""SELECT d.path, d.date, c.text FROM fts_chunks f JOIN chunks c ON c.id=f.rowid JOIN docs d ON d.id=c.doc_id
                                          WHERE fts_chunks MATCH ? ORDER BY bm25(fts_chunks) LIMIT 300""", (fq,)):
        if bereich and W.N(bereich).strip("/").lower() not in path.lower():
            continue
        if (von and (not date or date < von)) or (bis and (not date or date[:len(bis)] > bis)):
            continue
        if path not in out and len(out) < anzahl:
            body = text.split("\n", 2)[2] if text.count("\n") >= 2 else text
            out[path] = {"pfad": path, "datum": date, "score": 0, "abschnitte": [body.strip()[:900]]}
    return list(out.values())


def analyse(anzahl=4):
    """Die neuesten Abschnitte aus Ablage-Zusammenfassungen.md (neueste stehen oben)."""
    try:
        with open(ANALYSE, encoding="utf-8") as f:
            kopf = f.read(200_000)
    except OSError:
        return []
    teile = re.split(r"^## (Ablage vom .+)$", kopf, flags=re.M)
    out = []
    for titel, inhalt in zip(teile[1::2], teile[2::2]):
        if len(out) >= anzahl:
            break
        block = re.search(r"```text\n(.*?)```", inhalt, re.S)
        out.append({"titel": titel, "text": (block.group(1) if block else inhalt).strip()[:12000],
                    "dateien": re.findall(r"^- `(.+?)`$", inhalt, re.M)[:30]})
    return out


# ---------------------------------------------------------------- HTTP
INLINE = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
          ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8", ".csv": "text/plain; charset=utf-8",
          ".eml": "text/plain; charset=utf-8", ".ics": "text/plain; charset=utf-8", ".tex": "text/plain; charset=utf-8"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
       "frame-src 'self' http://127.0.0.1:{finanzen} http://localhost:{finanzen}; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'")


class Handler(BaseHTTPRequestHandler):
    server_version = "Leitstand"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):      # Keine Pfade oder Suchbegriffe ins Terminal
        if args and str(args[1])[:1] in "45":
            sys.stderr.write(f"{self.log_date_time_string()} {str(args[0]).split('?')[0]} -> {args[1]}\n")

    def _host_ok(self):
        """Schutz gegen DNS-Rebinding: Nur Anfragen an die eigene lokale Adresse."""
        return self.headers.get("Host", "") in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}

    def _antwort(self, code, body, typ, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self._kopf_gesendet = True
            for i in range(0, len(body), 256 * 1024):
                self.wfile.write(body[i:i + 256 * 1024])

    def _json(self, daten, code=200, roh=False):
        self._antwort(code, daten if roh else json.dumps(daten, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8")

    def _fehler(self, code, text):
        self._json({"fehler": text}, code)

    def do_GET(self):
        if not self._host_ok():
            return self._fehler(403, "Host nicht erlaubt")
        u = urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if u.path == "/ablage-version":
                try:
                    stamp = (Path.home() / ".local/share/wissen/ablage-version").read_bytes()
                except FileNotFoundError:
                    stamp = b"0"
                return self._antwort(200, stamp, "text/plain")
            if u.path.startswith("/modul/"):
                return self._modul_static(u.path)
            if u.path.startswith("/modul-datei/"):
                m = MODUL.get(u.path.split("/")[2])
                f = dict(M.haken("datei", EINSTELLUNGEN)).get(m) if m else None
                return self._datei(None, f(q)) if f else self._fehler(404, "Nicht gefunden")
            if u.path.startswith("/api/") and u.path.count("/") >= 3 and u.path.split("/")[2] in MODUL:
                return self._modul_api(u.path.split("/")[2], u.path.split("/", 3)[3], q)
            if u.path.startswith("/api/"):
                return self._api(u.path[5:], q)
            if u.path == "/region.js":               # Zahlenformat und Währung für die Seiten (window.REGION)
                r = E.region()
                return self._antwort(200, f"window.REGION = {json.dumps(r)};".encode(), "text/javascript")
            if u.path == "/datei":
                return self._datei(q.get("pfad", ""))
            if u.path == "/profilbild":
                if not os.path.isfile(E.BILD):
                    return self._fehler(404, "Kein Bild")
                return self._antwort(200, Path(E.BILD).read_bytes(), "image/jpeg")
            return self._static(u.path)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as e:
            sys.stderr.write(f"Fehler bei {u.path}: {type(e).__name__}: {e}\n")
            if getattr(self, "_kopf_gesendet", False):      # Antwort läuft schon: nur abbrechen, nichts anhängen
                self.close_connection = True
            else:
                self._fehler(500, f"{type(e).__name__}: {e}")
        finally:
            self._kopf_gesendet = False

    do_HEAD = do_GET

    def _api(self, was, q):
        if was == "graph":
            return self._json(gecached("graph_json", lambda: json.dumps(gecached("graph", graph_daten), ensure_ascii=False).encode()), roh=True)
        if was == "ablage":          # Stand des Ablagelaufs für die Fortschrittskarte (ablauf.js)
            return self._json(ablauf.stand())
        if was == "profil":          # Kopfzeile jeder Seite
            return self._json(profil())
        if was == "einstellungen":
            return self._json(einstellungen_zeigen())
        if was == "programme":
            return self._json(einrichtung.pruefen(E.laden()))
        if was == "ordnerwahl":
            try:
                return self._json(ordnerwahl(q.get("pfad", "")))
            except E.Datenfehler as e:
                return self._fehler(400, str(e))
        if was == "leitstand":
            return self._json(leitstand())
        if was == "module":          # eingeschaltete Module mit Seiten und Stylesheets (app.js lädt sie)
            return self._json(M.leitstand(EINSTELLUNGEN))
        if was == "todos":           # Noras eigene Liste, eigene lokale Datenbank (wissen/todos.py)
            return self._json({"todos": todos.liste(mit_erledigten=True)})
        if was == "regale":
            return self._json(regale())
        if was == "ziele":
            return self._json({"text": G.ziele_text(), "ziele": ziele_lesen(), "analyse": analyse()})
        db = lesen()
        try:
            if was == "entitaet":
                d = entitaet(db, int(q.get("id", 0)))
                return self._json(d) if d else self._fehler(404, "Keine Entität")
            if was == "kante":
                return self._json(kante(db, int(q["a"]), int(q["b"])))
            if was in ("zeitleiste", "zeitstrahl"):   # Ereignisse eines Eintrags bzw. alle Lebensbereiche einer Person (zeit.py)
                try:
                    import zeit as Z
                    if was == "zeitleiste":
                        return self._json(Z.zeitleiste(db, int(q.get("id", 0))))
                    ich = db.execute("SELECT id FROM g_entities WHERE name=?", (G.HAUPTPERSON,)).fetchone()
                    personen = ([{"id": ich[0], "name": G.HAUPTPERSON, "rolle": "Ich"}] if ich else []) + \
                        [{"id": f["id"], "name": f["name"], "rolle": f["rolle"]} for f in G.familie(db)]
                    pid = int(q.get("id", 0)) or (personen[0]["id"] if personen else 0)
                    return self._json({**Z.zeitstrahl(db, pid), "personen": personen})
                except (ImportError, sqlite3.OperationalError, AttributeError) as e:
                    return self._fehler(503, f"Zeit nicht verfügbar: {e}")
            if was == "lebenslauf":       # Arbeit, Wohnen, Ausbildung einer Person (zeit.py)
                try:
                    import zeit as Z
                    return self._json(Z.lebenslauf(db, int(q.get("id", 0))))
                except (ImportError, sqlite3.OperationalError, AttributeError):
                    return self._json([])
            if was == "entitaet_suche":
                return self._json(G.find_entities(db, q.get("q", ""), limit=12))
            if was == "fristen":
                return self._json({"fristen": alle_fristen(db), "ziele": [z["titel"] for z in ziele_lesen()]})
            if was == "baum":
                return self._json(baum(db, q.get("pfad", "")))
            if was == "dok":
                d = dokument(db, q.get("pfad", ""))
                return self._json(d) if d else self._fehler(404, "Nicht im Index")
            if was == "suche":
                frage = q.get("q", "").strip()
                if not frage:
                    return self._json({"modus": "", "entitaeten": [], "dokumente": []})
                return self._json(suche(db, frage, q.get("bereich"), q.get("von"), q.get("bis")))
            return self._fehler(404, "Unbekannt")
        finally:
            db.close()

    def do_POST(self):
        self.close_connection = True      # Abgelehnte Anfragen lassen ihren Body ungelesen; er darf nicht als nächste Anfrage gelten
        if not self._host_ok():
            return self._fehler(403, "Host nicht erlaubt")
        origin = self.headers.get("Origin", "")
        if origin not in {f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"}:
            return self._fehler(403, "Origin nicht erlaubt")      # Andere Websites dürfen nichts auslösen
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._fehler(415, "Nur JSON")
        try:
            laenge = int(self.headers.get("Content-Length", 0))
            pfad = urllib.parse.urlsplit(self.path).path
            if not 0 <= laenge <= (BILD_MAX if pfad == "/api/profilbild" else 65536):
                return self._fehler(413, "Zu groß")
            d = json.loads(self.rfile.read(laenge) or b"{}")
            if pfad in ("/api/einstellungen", "/api/einrichten", "/api/profilbild", "/api/sprache", "/api/mcp"):
                return self._einstellungen(pfad[5:], d)
            if pfad == "/api/ablage_pruefen":
                return self._json(ablauf.pruefen())
            if pfad == "/api/frist":
                return self._frist(d)
            if pfad == "/api/finder":
                return self._finder(d)
            if pfad == "/api/zeit_korrektur":
                return self._zeit_korrektur(d)
            if pfad == "/api/todo":
                return self._todo(d)
            teile = pfad.split("/")
            if len(teile) >= 4 and teile[2] in MODUL:        # /api/<modul>/<was>
                f = dict(M.haken("api_post", EINSTELLUNGEN)).get(MODUL[teile[2]])
                try:
                    antwort = f(teile[3], d) if f else None
                except ValueError as e:
                    return self._fehler(400, str(e))
                return self._json(antwort) if antwort is not None else self._fehler(404, "Unbekannt")
            self._fehler(404, "Unbekannt")
        except Exception as e:
            sys.stderr.write(f"Fehler bei POST: {type(e).__name__}: {e}\n")
            self._fehler(500, f"{type(e).__name__}: {e}")

    def _einstellungen(self, was, d):
        if not isinstance(d, dict):
            return self._fehler(400, "Ungültig")
        try:
            if was == "einrichten":
                neu = einrichtung.anlegen(E.laden())
                return self._json({**einstellungen_zeigen(), "neu": neu})
            if was == "mcp":
                return self._json(mcp_liste.schalten(E.laden(), d.get("name"), d.get("an")))
            if was == "profilbild":
                bild_speichern(d.get("bild"))
                return self._json(profil())
            if was == "sprache":
                return self._json(profil(E.speichern({**E.laden(), "sprache": d.get("sprache")})))
            return self._json(einstellungen_speichern(d))
        except E.Datenfehler as e:
            return self._fehler(400, str(e))

    def _todo(self, d):
        was = d.pop("was", None)
        try:
            if was == "anlegen":
                return self._json(todos.anlegen(d.get("titel"), d.get("notiz"), d.get("wer") or "ich", d.get("faellig")))
            id = d.pop("id", None)
            if was == "uebernehmen" and isinstance(id, int):
                with contextlib.closing(lesen()) as db:
                    return self._json(todos.uebernehmen(db, id))
            if not isinstance(id, int) or was not in ("aendern", "antworten"):
                return self._fehler(400, "Ungültig")
            if was == "antworten":
                return self._json(todos.antworten(id, d.get("text")))
            t = todos.aendern(id, **d)
            if "status" in d and t["frist"]:
                with contextlib.closing(W.connect()) as db:
                    if todos.frist_nachziehen(db, t):
                        G.write_status(db)
            return self._json(t)
        except todos.Datenfehler as e:
            return self._fehler(400, str(e))

    def _frist(self, d):
        status = d.get("status")
        if status not in ("erledigt", "verworfen", "offen") or not isinstance(d.get("id"), int):
            return self._fehler(400, "Ungültig")
        notiz = (d.get("notiz") or "").strip() or None
        db = W.connect()
        try:
            r = db.execute("SELECT status FROM g_fristen WHERE id=?", (d["id"],)).fetchone()
            if not r:
                return self._fehler(404, "Keine Frist")
            if r[0] == "ausgeblendet":
                return self._fehler(409, "Frist ist ausgeblendet")
            G.set_frist_status(db, d["id"], status, notiz)
            todos.von_frist(db, d["id"], status)
            G.write_status(db)      # Status.md bleibt so aktuell wie beim MCP-Tool
            return self._json({"ok": True})
        finally:
            db.close()

    def _zeit_korrektur(self, d):
        """Nora korrigiert, ob ein Eintrag aktuell, endet bald, früher oder unklar ist (status None = Korrektur entfernen)."""
        import zeit as Z
        status = d.get("status")
        if not isinstance(d.get("id"), int) or (status is not None and status not in Z.STATUS):
            return self._fehler(400, "Ungültig")
        datum = lambda x: x if isinstance(x, str) and re.fullmatch(r"\d{4}(-\d{2}){0,2}", x) else None
        db = W.connect()
        try:
            if not db.execute("SELECT 1 FROM g_entities WHERE id=?", (d["id"],)).fetchone():
                return self._fehler(404, "Kein Eintrag")
            return self._json({"ok": True, "zeit": Z.korrigieren(db, d["id"], status, datum(d.get("von")), datum(d.get("bis")), (d.get("notiz") or "")[:200])})
        finally:
            db.close()

    def _finder(self, d):
        voll = self._drive_datei(d.get("pfad", ""))
        if not voll:
            return self._fehler(404, "Nicht im Index")
        subprocess.run(["open", "-R", voll], check=False, timeout=10)     # -R zeigt nur im Finder, startet nichts
        return self._json({"ok": True})

    def _drive_datei(self, pfad):
        """Nur Dateien, die im Index stehen und wirklich im Drive liegen."""
        pfad = W.N(pfad)
        db = lesen()
        try:
            if not db.execute("SELECT 1 FROM docs WHERE path=?", (pfad,)).fetchone():
                return None
        finally:
            db.close()
        voll = os.path.realpath(os.path.join(W.DRIVE, pfad))
        wurzel = os.path.realpath(W.DRIVE) + os.sep
        return voll if voll.startswith(wurzel) and os.path.isfile(voll) else None

    def _datei(self, pfad, voll=None):
        voll = voll or pfad and self._drive_datei(pfad)
        if not voll:
            return self._fehler(404, "Datei nicht gefunden")
        ext = os.path.splitext(voll)[1].lower()
        name = urllib.parse.quote(os.path.basename(voll))
        if ext in INLINE:
            typ, disp = INLINE[ext], f"inline; filename*=UTF-8''{name}"
        else:                       # HTML, Office & Co. nie im Kontext dieser Website ausführen
            typ, disp = "application/octet-stream", f"attachment; filename*=UTF-8''{name}"
        with open(voll, "rb") as f:
            groesse = os.fstat(f.fileno()).st_size
            self.send_response(200)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(groesse))
            self.send_header("Content-Disposition", disp)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if ext != ".pdf":       # Chromes PDF-Ansicht verträgt keine Sandbox, PDFs laufen aber ohnehin nicht im Seitenkontext
                self.send_header("Content-Security-Policy", "sandbox; default-src 'none'; img-src 'self'; style-src 'unsafe-inline'")
            self.end_headers()
            if self.command == "HEAD":
                return
            # In Stücken senden: macOS lehnt sehr große Einzel-Writes mit ENOBUFS ab
            self._kopf_gesendet = True
            while stueck := f.read(256 * 1024):
                self.wfile.write(stueck)

    def _modul_api(self, modul, was, q):
        f = dict(M.haken("api", EINSTELLUNGEN)).get(MODUL[modul])
        if not f:
            return self._fehler(404, "Unbekannt")
        db = lesen()
        try:
            antwort = f(was, q, db)
        except ValueError as e:
            return self._fehler(400, str(e))
        finally:
            db.close()
        return self._json(antwort) if antwort is not None else self._fehler(404, "Unbekannt")

    def _modul_static(self, pfad):
        """Dateien der Seiten eines eingeschalteten Moduls: /modul/<id>/<datei> aus module/<id>/ (nur unter leitstand/)."""
        teile = urllib.parse.unquote(pfad).split("/", 3)
        m = MODUL.get(teile[2]) if len(teile) == 4 else None
        if not m:
            return self._fehler(404, "Nicht gefunden")
        wurzel = os.path.realpath(m.pfad("leitstand"))
        voll = os.path.realpath(os.path.join(m.ordner, teile[3]))
        endung = os.path.splitext(voll)[1]
        if not voll.startswith(wurzel + os.sep) or not os.path.isfile(voll) or endung not in (".js", ".css", ".json", ".svg", ".png"):
            return self._fehler(404, "Nicht gefunden")
        typ = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
               ".svg": "image/svg+xml", ".png": "image/png"}[endung]
        with open(voll, "rb") as f:
            body = f.read()
        if typ.startswith("text/"):
            body = mit_namen(body)
        self._antwort(200, body, typ, {"Content-Security-Policy": CSP.replace("{finanzen}", str(self.server.server_port - ABSTAND))})

    def _static(self, pfad):
        rel = "index.html" if pfad == "/" else urllib.parse.unquote(pfad).lstrip("/")
        voll = os.path.realpath(os.path.join(STATIC, rel))
        if not voll.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(voll):
            return self._fehler(404, "Nicht gefunden")
        typ = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}.get(
            os.path.splitext(voll)[1], mimetypes.guess_type(voll)[0] or "application/octet-stream")
        with open(voll, "rb") as f:
            body = f.read()
        if "/vendor/" not in voll and typ.startswith("text/"):
            body = mit_namen(body)
        if rel == "sprache-en.js":                  # Wörterbücher der Module und eigene Übersetzungen (Rollen und Dokumentarten)
            body += f"\nObject.assign(EN, {json.dumps(modul_woerter())});\nObject.assign(EN, {json.dumps(eigene_woerter())});\n".encode()
        if rel == "index.html":                     # Stylesheets der eingeschalteten Module
            css = "".join(f'<link rel="stylesheet" href="{c}">\n' for m in M.leitstand(EINSTELLUNGEN) for c in m["css"])
            body = body.replace(b"<!-- module-css -->\n", css.encode())
        self._antwort(200, body, typ, {"Content-Security-Policy": CSP.replace("{finanzen}", str(self.server.server_port - ABSTAND))})


def laeuft_schon(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/app.js", timeout=1) as r:
            return r.status == 200 and "Leitstand" in r.headers.get("Server", "")
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser(description="Leitstand: lokale Website über die Wissensdatenbank")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--oeffnen", action="store_true", help="Browser öffnen")
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.port}/"
    if laeuft_schon(a.port):
        print(f"Leitstand läuft bereits: {url}")
        if a.oeffnen:
            webbrowser.open(url)
        return
    if not os.path.exists(W.DB_PATH):
        W.connect().close()         # Stellt den Index bei Bedarf aus der Drive-Sicherung wieder her
    W.connect().close()         # Schema nachziehen (z.B. Status-Spalten der Beziehungen); danach liest der Leitstand nur
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    srv.daemon_threads = True
    print(f"Leitstand läuft: {url}\nBeenden: dieses Fenster schließen oder Ctrl-C.")
    if a.oeffnen:
        threading.Timer(0.4, webbrowser.open, (url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nBeendet.")


if __name__ == "__main__":
    main()
