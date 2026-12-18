"""Gesundheitsdaten abfragen und ändern: die Logik hinter dem MCP-Server «gesundheit» (gesundheit_mcp.py).

Jede Änderung steht mit dem Stand davor und danach im Protokoll (Tabelle aenderungen) und lässt sich rückgängig machen; danach folgt die
verschlüsselte Sicherung. Gerätewerte kommen nur aus dem Apple-Health-Export und werden von jedem neuen Export ersetzt. Von Hand
Erfasstes liegt deshalb immer bei einer anderen Quelle (messwerte, eintraege) und übersteht jeden Import.
"""
import contextlib, datetime, glob, json, os, re, shutil, sqlite3, statistics, time, zipfile

import gesundheit as H
import gesundheitsplan as P
from pfade import DRIVE, RUFNAME

SCHEMA = """CREATE TABLE IF NOT EXISTS aenderungen(
  id INTEGER PRIMARY KEY AUTOINCREMENT, am TEXT NOT NULL, was TEXT NOT NULL,
  stand TEXT,                -- JSON [[tabelle, schlüssel, vorher, nachher], …]; NULL: nicht rückgängig zu machen
  zurueck TEXT);"""
# Eltern vor Kindern: in dieser Reihenfolge einfügen, umgekehrt löschen
TABELLEN = {"quellen": ("id",), "eigene_groessen": ("schluessel",), "ausschluss": ("zeit",), "messwerte": ("id",), "eintraege": ("id",),
            "geraetewerte": ("groesse", "zeit"), "plan": ("schluessel",), "plan_haken": ("schluessel", "runde", "schritt"), "plan_erledigt": ("schluessel", "runde")}
KINDER = {"quellen": (("messwerte", "quelle_id"), ("eintraege", "quelle_id"), ("geraetewerte", "quelle_id")),
          "plan": (("plan_haken", "schluessel"), ("plan_erledigt", "schluessel"))}
ARTEN = ("diagnose", "medikament", "eingriff", "untersuchung", "impfung", "tracker", "offen")
EINTRAG_FELDER = ("art", "titel", "von", "bis", "status", "details", "gueltig_bis", "vertraulich", "erklaert", "bereich", "auffaellig")
GEPRUEFT = ("original", "text", "selbstangabe")
APPLE = "apple-health"


def _db():
    db = P._schreiben()
    db.executescript(SCHEMA)
    return db


def _bild(db):
    return {t: {tuple(r[k] for k in s): dict(r) for r in db.execute(f"SELECT * FROM {t}")} for t, s in TABELLEN.items()}


def _unterschied(a, b):
    return [[t, list(k), a[t].get(k), b[t].get(k)] for t in TABELLEN for k in {**a[t], **b[t]} if a[t].get(k) != b[t].get(k)]


def _sichern():
    try:
        H.sichern()
        return "verschlüsselt ins Drive geschrieben"
    except Exception as e:      # die Änderung selbst ist gespeichert, die nächtliche Sicherung holt es nach
        return f"FEHLGESCHLAGEN ({type(e).__name__}: {e}); die Änderung ist lokal gespeichert"


def _protokoll(db, was, stand):
    return db.execute("INSERT INTO aenderungen(am,was,stand) VALUES(?,?,?)", (datetime.datetime.now().isoformat(timespec="seconds"), was,
                      None if stand is None else json.dumps(stand, ensure_ascii=False))).lastrowid


@contextlib.contextmanager
def _aendern(was):
    """Eine Änderung ganz oder gar nicht; liefert (db, ergebnis) und ergänzt ergebnis um Protokollnummer und Sicherung."""
    db, e = _db(), {}
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            vorher = _bild(db)
            yield db, e
            if stand := _unterschied(vorher, _bild(db)):
                e["aenderung"] = _protokoll(db, was, stand)
    finally:
        db.close()
    e["sicherung"] = _sichern() if "aenderung" in e else "nichts geändert"


# ---------------------------------------------------------------- Prüfen
def _datum(s, zukunft=True, kurz=True):
    """JJJJ-MM-TT, auf Wunsch auch JJJJ oder JJJJ-MM."""
    if not re.fullmatch(r"\d{4}(-\d\d(-\d\d)?)?" if kurz else r"\d{4}-\d\d-\d\d", s or ""):
        raise H.Datenfehler(f"Kein Datum: {s!r} (JJJJ-MM-TT)")
    try:
        datetime.date.fromisoformat((s + "-01-01")[:10])
    except ValueError:
        raise H.Datenfehler(f"Kein gültiges Datum: {s!r}") from None
    if not zukunft and s > H._heute().isoformat():
        raise H.Datenfehler(f"Datum liegt in der Zukunft: {s}")
    return s


def _zeit(s):
    """Messzeitpunkt JJJJ-MM-TT oder JJJJ-MM-TTThh:mm, nicht in der Zukunft."""
    m = re.fullmatch(r"(\d{4}-\d\d-\d\d)(?:[T ]([01]\d|2[0-3]):([0-5]\d))?", s or "")
    if not m:
        raise H.Datenfehler(f"Kein Zeitpunkt: {s!r} (JJJJ-MM-TT oder JJJJ-MM-TTThh:mm)")
    _datum(m[1], zukunft=False, kurz=False)
    return m[1] + (f"T{m[2]}:{m[3]}" if m[2] else "")


def _quelle(db, q):
    """Quelle finden oder anlegen. Ohne Angabe: Angaben von Nora an diesem Tag."""
    q = q or {}
    if frei := set(q) - {"pfad", "url", "titel", "herkunft", "datum", "geprueft", "notiz"}:
        raise H.Datenfehler(f"Unbekannte Felder der Quelle: {', '.join(sorted(frei))}")
    heute = H._heute().isoformat()
    if q.get("pfad"):
        pfad = os.path.normpath(q["pfad"])
        if os.path.isabs(pfad) or pfad.startswith("..") or not os.path.isfile(os.path.join(DRIVE, pfad)):
            raise H.Datenfehler(f"Dokument nicht gefunden (Pfad relativ zur Ablage): {q['pfad']}")
        schluessel = pfad
    elif q.get("url"):
        if not q["url"].startswith("https://mail.google.com/"):
            raise H.Datenfehler("Als URL sind nur Gmail-Links vorgesehen")
        pfad, schluessel = None, q["url"]
    else:
        tag = datetime.date.fromisoformat(heute).strftime("%d.%m.%Y")
        pfad, schluessel = None, f"angabe:{heute}" + (f":{q['titel']}" if q.get("titel") else "")
        q = {"titel": f"Angaben von {RUFNAME} am {tag}", **q, "geprueft": "selbstangabe", "datum": q.get("datum") or heute}
    if r := db.execute("SELECT id FROM quellen WHERE schluessel=?", (schluessel,)).fetchone():
        return r[0]
    if not q.get("titel") or q.get("geprueft") not in GEPRUEFT:
        raise H.Datenfehler(f"Neue Quelle braucht titel und geprueft ({', '.join(GEPRUEFT)})")
    return db.execute("INSERT INTO quellen(schluessel,pfad,url,titel,herkunft,datum,geprueft,notiz) VALUES(?,?,?,?,?,?,?,?)",
                      (schluessel, pfad, q.get("url"), q["titel"], q.get("herkunft"), _datum(q["datum"]) if q.get("datum") else None, q["geprueft"], q.get("notiz"))).lastrowid


def _zeile(db, tabelle, nr):
    r = db.execute(f"SELECT t.*, q.schluessel q FROM {tabelle} t JOIN quellen q ON q.id=t.quelle_id WHERE t.id=?", (nr,)).fetchone()
    if not r:
        raise H.Datenfehler(f"Nicht gefunden: {tabelle} {nr}")
    if r["q"] == APPLE:
        raise H.Datenfehler("Stammt aus Apple Health und käme mit dem nächsten Export unverändert zurück. Falsche Messungen mit messung_ausschliessen entfernen.")
    return r


def _eintrag_pruefen(e):
    if frei := set(e) - set(EINTRAG_FELDER):
        raise H.Datenfehler(f"Unbekannte Felder: {', '.join(sorted(frei))}. Möglich: {', '.join(EINTRAG_FELDER)}")
    e = {k: (v.strip() or None if isinstance(v, str) else v) for k, v in e.items()}
    if "art" in e and e["art"] not in ARTEN:
        raise H.Datenfehler(f"Unbekannte Art {e['art']!r}. Möglich: {', '.join(ARTEN)}")
    if "titel" in e and not e["titel"]:
        raise H.Datenfehler("Titel fehlt")
    if e.get("bereich") and e["bereich"] not in H.BEREICHE:
        raise H.Datenfehler(f"Unbekannter Körperbereich {e['bereich']!r}. Möglich: {', '.join(H.BEREICHE)}")
    for k in ("von", "bis", "gueltig_bis"):
        if e.get(k):
            _datum(e[k])
    for k in ("vertraulich", "auffaellig"):
        if k in e:
            e[k] = int(bool(e[k]))
    return e


# ---------------------------------------------------------------- Schreiben
def werte_eintragen(zeit, werte, quelle=None):
    zeit = _zeit(zeit)
    if not werte:
        raise H.Datenfehler("Keine Werte angegeben")
    with _aendern(f"{len(werte)} Messwerte vom {zeit}: " + ", ".join(str(w.get("groesse")) for w in werte)) as (db, aus):
        kat, aus["eingetragen"], aus["schon_vorhanden"] = H.katalog(db), [], []
        qid = None
        for w in werte:
            if frei := set(w) - {"groesse", "wert", "einheit", "referenz", "markierung", "notiz"}:
                raise H.Datenfehler(f"Unbekannte Felder im Messwert: {', '.join(sorted(frei))}")
            g = w.get("groesse")
            z = H.messwert(g, str(w.get("wert", "")), w.get("einheit"), w.get("referenz"), w.get("markierung"), w.get("notiz"), kat)
            if z["wert"] is None:
                raise H.Datenfehler(f"{g}: Einheit fehlt (üblich: {kat[g][2]})")
            alt = db.execute("SELECT id FROM messwerte WHERE groesse=? AND zeit=? AND operator=? AND abs(wert-?)<1e-6", (g, zeit, z["operator"], z["wert"])).fetchone()
            if alt:
                aus["schon_vorhanden"].append({"id": alt[0], "groesse": g})
                continue
            qid = qid or _quelle(db, quelle)
            nr = db.execute(f"INSERT INTO messwerte(quelle_id,zeit,{','.join(z)}) VALUES(?,?,{','.join('?' * len(z))})", (qid, zeit, *z.values())).lastrowid
            aus["eingetragen"].append({"id": nr, "name": kat[g][0], "wert": z["wert"], "einheit": z["einheit"], "markierung": z["markierung"]})
    return aus


def wert_aendern(nr, felder):
    if not felder or set(felder) - {"zeit", "wert", "einheit", "referenz", "markierung", "notiz"}:
        raise H.Datenfehler("Änderbar sind zeit, wert, einheit, referenz, markierung, notiz")
    with _aendern(f"Messwert {nr} geändert: {', '.join(felder)}") as (db, aus):
        r = _zeile(db, "messwerte", nr)
        rechnen = bool({"wert", "einheit", "referenz"} & set(felder))
        z = H.messwert(r["groesse"], str(felder.get("wert", r["original"])), felder.get("einheit", r["original_einheit"]), felder.get("referenz", r["original_ref"]) or None,
                       felder.get("markierung", None if rechnen else r["markierung"]), felder.get("notiz", r["notiz"]) or None, H.katalog(db))
        z["zeit"] = _zeit(felder["zeit"]) if "zeit" in felder else r["zeit"]
        db.execute(f"UPDATE messwerte SET {','.join(f'{k}=?' for k in z)} WHERE id=?", (*z.values(), nr))
        aus.update(id=nr, vorher={k: r[k] for k in z}, nachher=z)
    return aus


def eintrag_anlegen(eintrag, quelle=None):
    e = _eintrag_pruefen(eintrag)
    if not e.get("art") or not e.get("titel"):
        raise H.Datenfehler("art und titel sind nötig")
    with _aendern(f"Eintrag angelegt: {e['art']} «{e['titel']}»") as (db, aus):
        alt = db.execute("SELECT id FROM eintraege WHERE art=? AND lower(titel)=lower(?) AND COALESCE(von,'')=?", (e["art"], e["titel"], e.get("von") or "")).fetchone()
        if alt:
            raise H.Datenfehler(f"Gibt es schon als Eintrag {alt[0]}; dort ändern statt doppelt anlegen")
        aus["id"] = db.execute(f"INSERT INTO eintraege(quelle_id,{','.join(e)}) VALUES(?,{','.join('?' * len(e))})", (_quelle(db, quelle), *e.values())).lastrowid
    return aus


def eintrag_aendern(nr, felder):
    e = _eintrag_pruefen(felder or {})
    if not e:
        raise H.Datenfehler("Keine Felder angegeben")
    with _aendern(f"Eintrag {nr} geändert: {', '.join(e)}") as (db, aus):
        r = _zeile(db, "eintraege", nr)
        db.execute(f"UPDATE eintraege SET {','.join(f'{k}=?' for k in e)} WHERE id=?", (*e.values(), nr))
        aus.update(id=nr, titel=e.get("titel", r["titel"]), vorher={k: r[k] for k in e}, nachher=e)
    return aus


def loeschen(was, nr):
    tabelle = {"wert": "messwerte", "eintrag": "eintraege", "quelle": "quellen"}.get(was)
    if not tabelle:
        raise H.Datenfehler("was muss wert, eintrag oder quelle sein")
    with _aendern(f"Gelöscht: {was} {nr}") as (db, aus):
        if was == "quelle":
            r = db.execute("SELECT * FROM quellen WHERE id=?", (nr,)).fetchone()
            if not r or r["schluessel"] == APPLE:
                raise H.Datenfehler("Quelle nicht gefunden" if not r else "Apple Health wird nur durch einen neuen Export ersetzt")
            aus["mitgeloescht"] = {t: db.execute(f"SELECT count(*) FROM {t} WHERE quelle_id=?", (nr,)).fetchone()[0] for t in ("messwerte", "eintraege")}
        else:
            r = _zeile(db, tabelle, nr)
        db.execute(f"DELETE FROM {tabelle} WHERE id=?", (nr,))
        aus["geloescht"] = {k: r[k] for k in r.keys() if k not in ("daten", "q") and r[k] is not None}
    return aus


def groesse_anlegen(schluessel, name, gruppe, einheit):
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,39}", schluessel or "") or not name.strip() or not gruppe.strip():
        raise H.Datenfehler("schluessel: Kleinbuchstaben, Ziffern, _; name und gruppe sind nötig")
    with _aendern(f"Messgrösse angelegt: {name}") as (db, aus):
        if schluessel in (kat := H.katalog(db)) or name.strip().lower() in {v[0].lower() for v in kat.values()}:
            raise H.Datenfehler("Diese Messgrösse gibt es schon (siehe datenmodell)")
        db.execute("INSERT INTO eigene_groessen VALUES(?,?,?,?)", (schluessel, name.strip(), gruppe.strip(), einheit.strip()))
        aus["angelegt"] = schluessel
    return aus


def ausschliessen(zeit, grund):
    if not grund.strip():
        raise H.Datenfehler("Grund fehlt")
    with _aendern(f"Gerätemessung ausgeschlossen: {zeit} ({grund})") as (db, aus):
        zeilen = db.execute("SELECT groesse,wert,geraet FROM geraetewerte WHERE zeit=?", (zeit,)).fetchall()
        if not zeilen:
            raise H.Datenfehler(f"Keine Gerätemessung um {zeit}")
        db.execute("DELETE FROM geraetewerte WHERE zeit=?", (zeit,))
        db.execute("INSERT OR REPLACE INTO ausschluss(zeit,grund) VALUES(?,?)", (zeit, grund.strip()))
        aus["entfernt"] = [dict(r) for r in zeilen]
    return aus


def _ueber_plan(was, aktion):
    """Änderung über gesundheitsplan.py (eigene Transaktion dort), hier nur protokolliert."""
    db = _db()
    try:
        vorher = _bild(db)
        aktion(db)
        stand, aus = _unterschied(vorher, _bild(db)), {}
        if stand:
            with db:
                aus["aenderung"] = _protokoll(db, was, stand)
    finally:
        db.close()
    aus["sicherung"] = _sichern() if stand else "nichts geändert"
    return aus


def _punkt(schluessel):
    return next((p for p in P.plan()["punkte"] if p["schluessel"] == schluessel), None)


def plan_aktion(schluessel, was, schritt="", datum=""):
    """was: erledigt, zurueck, termin, schritt_an, schritt_aus, loeschen"""
    if was == "loeschen":
        with _aendern(f"Plan: {schluessel} gelöscht") as (db, aus):
            if not db.execute("DELETE FROM plan WHERE schluessel=?", (schluessel,)).rowcount:
                raise H.Datenfehler("Unbekannter Punkt")
        return aus
    d = {"schluessel": schluessel, "was": "schritt", "schritt": schritt, "an": was == "schritt_an"} if was.startswith("schritt_") else {"schluessel": schluessel, "was": was, "datum": datum}
    aus = _ueber_plan(f"Plan: {schluessel} {was}{' ' + (schritt or datum) if schritt or datum else ''}", lambda db: P.aendern(d))
    return {**aus, "punkt": _punkt(schluessel)}


def plan_speichern(punkt):
    """Legt einen Punkt an oder ändert nur die angegebenen Felder; abgehakte Schritte und Reihenfolge bleiben."""
    if frei := set(punkt) - set(P.FELDER):
        raise H.Datenfehler(f"Unbekannte Felder: {', '.join(sorted(frei))}. Möglich: {', '.join(P.FELDER)}")
    s = punkt.get("schluessel") or ""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,59}", s):
        raise H.Datenfehler("schluessel: Kleinbuchstaben, Ziffern, _ und -")
    if punkt.get("bereich") and punkt["bereich"] not in H.BEREICHE:
        raise H.Datenfehler(f"Unbekannter Körperbereich. Möglich: {', '.join(H.BEREICHE)}")
    if punkt.get("intervall"):
        P.weiter(H._heute(), punkt["intervall"])
    if punkt.get("faellig"):
        P._tag(punkt["faellig"])
    with _aendern(f"Plan: {s} gespeichert ({', '.join(k for k in punkt if k != 'schluessel')})") as (db, aus):
        w = {k: json.dumps(v, ensure_ascii=False) if k in ("schritte", "fehlt") else v for k, v in punkt.items()}
        if db.execute("SELECT 1 FROM plan WHERE schluessel=?", (s,)).fetchone():
            if "art" in w and w["art"] not in P.ARTEN or "titel" in w and not w["titel"]:
                raise H.Datenfehler(f"art muss eine von {', '.join(P.ARTEN)} sein, titel darf nicht leer sein")
            if "faellig" in w:
                w["fest"] = 1
            db.execute(f"UPDATE plan SET {','.join(f'{k}=:{k}' for k in w)} WHERE schluessel=:schluessel", w)
        else:
            if not w.get("titel") or w.get("art") not in P.ARTEN or not w.get("faellig"):
                raise H.Datenfehler(f"Neuer Punkt braucht titel, art ({', '.join(P.ARTEN)}) und faellig")
            w["reihenfolge"] = db.execute("SELECT COALESCE(max(reihenfolge),-1)+1 FROM plan").fetchone()[0]
            db.execute(f"INSERT INTO plan({','.join(w)}) VALUES({','.join(':' + k for k in w)})", w)
    return {**aus, "punkt": _punkt(s)}


def aenderungen(anzahl=20):
    db = _db()
    try:
        return [{"aenderung": r["id"], "am": r["am"], "was": r["was"], "rueckgaengig_gemacht": r["zurueck"], "rueckgaengig_moeglich": bool(r["stand"]) and not r["zurueck"]}
                for r in db.execute("SELECT * FROM aenderungen ORDER BY id DESC LIMIT ?", (max(1, min(anzahl, 200)),))]
    finally:
        db.close()


def rueckgaengig(nr):
    """Stellt den Stand vor einer Änderung wieder her, sofern die betroffenen Zeilen seither unverändert sind."""
    db = _db()
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            r = db.execute("SELECT * FROM aenderungen WHERE id=?", (nr,)).fetchone()
            if not r or not r["stand"] or r["zurueck"]:
                raise H.Datenfehler("Änderung nicht gefunden" if not r else "Schon rückgängig gemacht" if r["zurueck"] else "Diese Änderung lässt sich nicht rückgängig machen")
            stand, jetzt = json.loads(r["stand"]), _bild(db)
            if any(jetzt[t].get(tuple(k)) != nachher for t, k, _, nachher in stand):
                raise H.Datenfehler("Die Daten wurden seither weiter geändert. Zuerst die spätere Änderung zurücknehmen oder von Hand korrigieren.")
            reihe = list(TABELLEN)
            wo = lambda t: " AND ".join(f"{s}=?" for s in TABELLEN[t])
            for t, k, vorher, nachher in sorted(stand, key=lambda x: -reihe.index(x[0])):
                if nachher is not None and vorher is None:
                    if any(db.execute(f"SELECT 1 FROM {kind} WHERE {sp}=?", (k[0],)).fetchone() for kind, sp in KINDER.get(t, ())):
                        if t == "quellen":      # andere Angaben stützen sich inzwischen auf die Quelle: sie bleibt
                            continue
                        raise H.Datenfehler("Zu diesem Punkt kamen später weitere Angaben dazu. Zuerst diese zurücknehmen.")
                    db.execute(f"DELETE FROM {t} WHERE {wo(t)}", k)
            for t, k, vorher, nachher in sorted(stand, key=lambda x: reihe.index(x[0])):
                if vorher is not None and nachher is None:
                    db.execute(f"INSERT INTO {t}({','.join(vorher)}) VALUES({','.join('?' * len(vorher))})", list(vorher.values()))
                elif vorher is not None:
                    db.execute(f"UPDATE {t} SET {','.join(f'{s}=?' for s in vorher)} WHERE {wo(t)}", [*vorher.values(), *k])
            db.execute("UPDATE aenderungen SET zurueck=? WHERE id=?", (datetime.datetime.now().isoformat(timespec="seconds"), nr))
    except sqlite3.IntegrityError as e:
        raise H.Datenfehler(f"Passt nicht mehr zum heutigen Stand, z.B. nach einem neuen Apple-Health-Export ({e})") from None
    finally:
        db.close()
    return {"rueckgaengig": nr, "was": r["was"], "sicherung": _sichern()}


# ---------------------------------------------------------------- Apple Health
def _ist_export(p):
    try:
        with zipfile.ZipFile(p) as z:
            return any(n.startswith("apple_health_export/") and n.endswith(".xml") for n in z.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def apple_importieren(datei="", trotzdem=False, downloads="~/Downloads"):
    if datei:
        datei = os.path.realpath(os.path.expanduser(datei))
        if not _ist_export(datei):
            raise H.Datenfehler(f"Kein Apple-Health-Export (ZIP mit apple_health_export/): {datei}")
    else:
        ordner = os.path.expanduser(downloads)
        funde = [p for p in glob.glob(os.path.join(ordner, "*.zip")) + glob.glob(os.path.join(ordner, "*.ZIP")) if _ist_export(p)]
        if not funde:
            raise H.Datenfehler("Entpackter Ordner apple_health_export gefunden, gebraucht wird die ZIP-Datei." if os.path.isdir(os.path.join(ordner, "apple_health_export"))
                                else "Kein Apple-Health-Export in Downloads gefunden. Auf dem iPhone: Health → Profilbild → Alle Gesundheitsdaten exportieren, dann per AirDrop an den Mac.")
        datei = max(set(funde), key=os.path.getmtime)
        if time.time() - os.path.getmtime(datei) < 10:
            raise H.Datenfehler("Die Datei ist gerade erst angekommen, bitte in ein paar Sekunden nochmals")

    def lage(db):
        je = {r[0]: {"anzahl": r[1], "letzte": r[2]} for r in db.execute("SELECT groesse,count(*),max(zeit) FROM geraetewerte GROUP BY groesse")}
        return je, {(r[0], r[1]) for r in db.execute("SELECT e.titel,COALESCE(e.von,'') FROM eintraege e JOIN quellen q ON q.id=e.quelle_id WHERE q.schluessel=?", (APPLE,))}
    with contextlib.closing(_db()) as db:
        vorher, e_vorher = lage(db)
    try:
        H.apple_health(datei, trotzdem)
    except H.Datenfehler:
        raise
    except Exception as e:      # beschädigtes oder unbekanntes Format; die Datenbank ist unverändert
        raise H.Datenfehler(f"Export nicht lesbar ({type(e).__name__}: {e}). Nichts geändert.") from e
    with contextlib.closing(_db()) as db:
        nachher, e_nachher = lage(db)
        stand = db.execute("SELECT datum FROM quellen WHERE schluessel=?", (APPLE,)).fetchone()[0]
        with db:
            _protokoll(db, f"Apple-Health-Export vom {stand} eingelesen", None)
    name = lambda k: H.GERAETE[k][0] if k in H.GERAETE else k
    aus = {"export_vom": stand, "werte": sum(x["anzahl"] for x in nachher.values()), "werte_vorher": sum(x["anzahl"] for x in vorher.values()),
           "je_groesse": [{"name": name(k), "neu": x["anzahl"] - vorher.get(k, {"anzahl": 0})["anzahl"], "letzte": x["letzte"]} for k, x in nachher.items()],
           "weggefallen": [name(k) for k in vorher if k not in nachher], "neue_eintraege": [f"{t} ({v})" for t, v in sorted(e_nachher - e_vorher)], "sicherung": _sichern()}
    # Das ZIP enthält alles unverschlüsselt: weg aus Downloads, zu den früheren Exporten neben der Datenbank
    archiv = os.path.join(os.path.dirname(H.DB), "apple-health")
    if os.path.dirname(datei) != os.path.realpath(archiv):
        os.makedirs(archiv, mode=0o700, exist_ok=True)
        ziel, i = os.path.join(archiv, f"export_{stand[:10]}.zip"), 2
        while os.path.exists(ziel):
            ziel, i = os.path.join(archiv, f"export_{stand[:10]}_{i}.zip"), i + 1
        try:
            shutil.move(datei, ziel)
            os.chmod(ziel, 0o600)
            aus["zip_verschoben_nach"] = ziel
        except OSError as e:
            aus["hinweis"] = f"Eingelesen, aber das ZIP liess sich nicht verschieben ({e}). Es liegt noch unter {datei}."
    return aus


# ---------------------------------------------------------------- Lesen
def _passt(suche, *texte):
    """Komma = oder; Wörter eines Begriffs müssen alle vorkommen."""
    t = " ".join(x for x in texte if x).lower()
    return not suche.strip() or any(b.strip() and all(w in t for w in b.lower().split()) for b in suche.split(","))


def _quelltext(q):
    return {k: v for k, v in {"id": q["id"], "titel": q["titel"], "datum": q["datum"], "geprueft": q["geprueft"], "ort": q["pfad"] or q["url"],
                              "lokal": q["schluessel"][6:] if q["schluessel"].startswith("lokal:") else None, "notiz": q["notiz"]}.items() if v}


def werte(suche="", von="", bis="", buendelung="auto", hoechstens=400):
    """Verlauf aus Befunden (Einzelwerte mit id) und Geräten (je Tag, Woche, Monat gebündelt)."""
    if buendelung not in ("auto", "einzeln", "woche", "monat", "jahr"):
        raise H.Datenfehler("buendelung: auto, einzeln, woche, monat oder jahr")
    if not suche.strip() and not von:
        raise H.Datenfehler("suche oder von angeben. Alle jüngsten Werte auf einen Blick: ueberblick")
    for x in (von, bis):
        if x:
            _datum(x)
    ende = bis + "~" if bis else "~"       # «~» sortiert hinter jede Uhrzeit, so zählt der letzte Tag ganz
    aus, gekuerzt = {"befunde": [], "geraete": [], "quellen": {}}, False
    with H._lesen() as db:
        quellen = {r["id"]: _quelltext(r) for r in db.execute("SELECT * FROM quellen")}
        for k, (name, gruppe, einheit, _) in H.katalog(db).items():
            if not _passt(suche, k, name, gruppe):
                continue
            zeilen = db.execute("SELECT * FROM messwerte WHERE groesse=? AND zeit>=? AND zeit<=? ORDER BY zeit,id", (k, von, ende)).fetchall()
            if zeilen:
                aus["befunde"].append({"groesse": k, "name": name, "gruppe": gruppe, "einheit": einheit, "werte": [
                    {s: v for s, v in {"id": r["id"], "zeit": r["zeit"], "wert": r["wert"], "operator": r["operator"], "referenz": [r["ref_min"], r["ref_max"]] if (r["ref_min"], r["ref_max"]) != (None, None) else None,
                     "markierung": r["markierung"], "original": f"{r['original']} {r['original_einheit'] or '(Einheit unklar)'}" if r["original_einheit"] != r["einheit"] else None, "notiz": r["notiz"], "quelle": r["quelle_id"]}.items()
                     if v not in (None, "")} for r in zeilen]})
                aus["quellen"].update({r["quelle_id"]: quellen[r["quelle_id"]] for r in zeilen})
        for k, (name, einheit) in H.GERAETE.items():
            if not _passt(suche, k, name, "gerät"):
                continue
            ps = [tuple(r) for r in db.execute("SELECT zeit,wert,geraet FROM geraetewerte WHERE groesse=? AND zeit>=? AND zeit<=? ORDER BY zeit", (k, von, ende))]
            if not ps:
                continue
            stufe = buendelung if buendelung != "auto" else "einzeln" if len(ps) <= 60 else "monat" if len(ps) <= 1500 else "jahr"
            g = {"groesse": k, "name": name, "einheit": einheit, "anzahl": len(ps), "erste": ps[0][0], "letzte": ps[-1][0], "median": round(statistics.median(p[1] for p in ps), 2),
                 "min": min(p[1] for p in ps), "max": max(p[1] for p in ps), "geraete": sorted({p[2] for p in ps if p[2]}), "buendelung": stufe}
            if k in H.ZUHAUSE:
                g["richtwert_unter"] = H.ZUHAUSE[k]
            if stufe == "einzeln":
                g["werte"] = [[z, round(w, 2), ge] for z, w, ge in ps[-hoechstens:]]
                gekuerzt |= len(ps) > hoechstens
            else:
                je = {}
                for z, w, _ in ps:
                    t = datetime.date.fromisoformat(z[:10])
                    je.setdefault(z[:4] if stufe == "jahr" else z[:7] if stufe == "monat" else (t - datetime.timedelta(days=t.weekday())).isoformat(), []).append(w)
                g["werte"] = [{"ab": a, "median": round(statistics.median(x), 2), "min": round(min(x), 2), "max": round(max(x), 2), "n": len(x)} for a, x in je.items()][-hoechstens:]
            aus["geraete"].append(g)
    if not aus["befunde"] and not aus["geraete"]:
        aus["hinweis"] = "Nichts gefunden. Alle Messgrössen nennt datenmodell(); Diagnosen, Medikamente und Untersuchungen stehen unter eintraege()."
    elif gekuerzt:
        aus["hinweis"] = f"Einzelwerte auf die letzten {hoechstens} je Messgrösse gekürzt; Zeitraum eingrenzen oder bündeln."
    return aus


def eintraege(suche="", art=""):
    if art and art not in ARTEN:
        raise H.Datenfehler(f"art: {', '.join(ARTEN)}")
    with H._lesen() as db:
        quellen = {r["id"]: _quelltext(r) for r in db.execute("SELECT * FROM quellen")}
        zeilen = db.execute("SELECT * FROM eintraege ORDER BY COALESCE(von,bis,'') DESC, id").fetchall()
    aus, heute = [], H._heute().isoformat()
    for r in zeilen:
        if art and r["art"] != art or not _passt(suche, r["art"], r["titel"], r["details"], r["status"], r["bereich"]):
            continue
        e = {k: r[k] for k in ("id", *EINTRAG_FELDER) if r[k] not in (None, "", 0)}
        if r["gueltig_bis"] and r["gueltig_bis"] < heute:
            e["abgelaufen"] = True
        if r["daten"]:
            e["hat_zeichnung"] = json.loads(r["daten"]).get("art")
        aus.append({**e, "quelle": quellen[r["quelle_id"]]})
    return aus


def ueberblick():
    """Kompakter Stand: jüngste Werte, Auffälliges, Medikamente, Offenes, Plan, Alter der Daten."""
    u = H.uebersicht()
    if not u["verfuegbar"]:
        raise H.Datenfehler("Keine Gesundheitsdatenbank auf diesem Mac")
    heute = datetime.date.fromisoformat(u["heute"])
    with H._lesen() as db:
        apple = db.execute("SELECT datum FROM quellen WHERE schluessel=?", (APPLE,)).fetchone()
    alter = (heute - datetime.date.fromisoformat(apple[0][:10])).days if apple else None
    jung = lambda w: f"{w['operator']}{w['wert']:g} {w['einheit'] or ''}".strip() if w["wert"] is not None else f"{w['original']} (Einheit unklar)"
    punkte = [p for p in P.plan()["punkte"] if p["stand"] in ("ueberfaellig", "jetzt", "bald")]
    return {"heute": u["heute"], "datenstand": {"apple_health_export": apple[0] if apple else None, "apple_health_alter_tage": alter, "letztes_labor": u["letztes_labor"], **u["anzahl"]},
            "hinweise": [{k: h.get(k) for k in ("titel", "text", "seit", "erklaert_durch") if h.get(k)} for h in u["hinweise"]],
            "geraete": [{"name": g["name"], "letzte_90_tage_median": round(g["letzte_90"]["median"], 2) if g["letzte_90"] else None, "letzter_wert": round(g["letzter_wert"], 2), "einheit": g["einheit"], "letzte": g["letzte"],
                         **({"richtwert_unter": g["grenze"]} if g["grenze"] else {})} for g in u["geraete"]],
            "befunde_zuletzt": {gr: [f"{m['name']}: {jung(m['letzter'])} ({m['letzter']['zeit'][:10]}{', zu ' + m['letzter']['markierung'] if m['letzter']['markierung'] else ''})" for m in u["messgroessen"] if m["gruppe"] == gr] for gr in u["gruppen"]},
            "eintraege": {a: [f"[{a_id}] {t}" for a_id, t in ((e["id"], " · ".join(x for x in (e["titel"], e.get("von"), e.get("status")) if x)) for e in eintraege(art=a))] for a in ("diagnose", "medikament", "eingriff", "offen")},
            "plan": [{k: p[k] for k in ("schluessel", "titel", "stand", "faellig")} for p in punkte]}


def datenmodell():
    with H._lesen() as db:
        kat = H.katalog(db)
        tabellen = {r[0]: r[1] for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")}
    gruppen = {}
    for k, (name, gruppe, einheit, weitere) in kat.items():
        gruppen.setdefault(gruppe, {})[k] = f"{name} [{', '.join([einheit or 'ohne Einheit', *weitere])}]"
    return {"messgroessen": gruppen, "geraetewerte": {k: f"{n} [{e}]" for k, (n, e) in H.GERAETE.items()}, "arten_der_eintraege": ARTEN, "koerperbereiche": H.BEREICHE,
            "felder_eintrag": EINTRAG_FELDER, "plan": {"arten": P.ARTEN, "felder": P.FELDER, "intervall": "3m = Monate, 7t = Tage"}, "tabellen": tabellen}


def sql(abfrage, hoechstens=500):
    """Eine SELECT-Abfrage auf die Datenbank, streng nur lesend (kein ATTACH, kein PRAGMA) und höchstens 10 Sekunden."""
    erlaubt = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
    hoechstens, ende = max(1, min(hoechstens, 5000)), time.monotonic() + 10
    with H._lesen() as db:
        db.set_authorizer(lambda was, *_: sqlite3.SQLITE_OK if was in erlaubt else sqlite3.SQLITE_DENY)
        db.set_progress_handler(lambda: time.monotonic() > ende, 10000)
        try:
            c = db.execute(abfrage)
            zeilen = c.fetchmany(hoechstens + 1)
        except (sqlite3.Error, sqlite3.Warning) as e:
            raise H.Datenfehler(f"SQL: {e}") from None
        return {"spalten": [s[0] for s in c.description or []], "zeilen": [list(z) for z in zeilen[:hoechstens]], "gekuerzt": len(zeilen) > hoechstens}
