"""Noras eigene To-do-Liste, getrennt von den To-dos, die der Graph aus Dokumenten erkennt (g_fristen).

Jeder Punkt gehört „ich“ (Nora) oder „claude“. Claude-Punkte arbeitet eine Claude-Sitzung über den MCP „wissen“ ab
(Todos-Abarbeiten.command) und schreibt Ergebnis oder Rückfrage zurück. Bedient wird die Liste im Leitstand unter #/todos.
Die Datenbank liegt lokal; nach jeder Änderung geht eine lesbare Sicherung nach _System/Todos/todos.json.
Fehlt die Datenbank, wird sie daraus wiederhergestellt.
Aus Dokumenten übernommene Punkte merken sich Text und Datum der Frist (Spalte frist, JSON), nicht ihre id: Die ändert sich, wenn der Graph
ein Dokument neu liest. Wird einer der beiden Einträge abgeschlossen oder wieder geöffnet, zieht der andere nach.
"""
import contextlib, datetime, json, os, re, sqlite3, sys, tempfile

from pfade import E, RUFNAME, SYSTEM

DB = os.path.expanduser("~/.local/share/todos/todos.sqlite")
SICHERUNG = os.path.join(SYSTEM, "Todos", "todos.json")
WER = ("ich", "claude")
STATUS = ("offen", "rueckfrage", "erledigt", "verworfen")      # rueckfrage: Claude braucht eine Antwort von Nora
FELDER = ("id", "titel", "notiz", "wer", "faellig", "status", "ergebnis", "erstellt", "geaendert", "erledigt_am", "frist")
SCHEMA = """CREATE TABLE IF NOT EXISTS todos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, titel TEXT NOT NULL, notiz TEXT, wer TEXT NOT NULL DEFAULT 'ich', faellig TEXT,
  status TEXT NOT NULL DEFAULT 'offen', ergebnis TEXT, erstellt TEXT NOT NULL, geaendert TEXT NOT NULL, erledigt_am TEXT,
  frist TEXT)"""


class Datenfehler(ValueError):
    pass


def _jetzt():
    return datetime.datetime.now().isoformat(timespec="seconds")


@contextlib.contextmanager
def _db():
    neu = not os.path.exists(DB)
    os.makedirs(os.path.dirname(DB), mode=0o700, exist_ok=True)
    db = sqlite3.connect(DB, timeout=30)
    try:
        db.row_factory = sqlite3.Row
        with db:
            db.execute(SCHEMA)
            if neu and os.path.exists(SICHERUNG):
                with open(SICHERUNG, encoding="utf-8") as f:
                    db.executemany(f"INSERT OR IGNORE INTO todos({','.join(FELDER)}) VALUES({','.join(':' + k for k in FELDER)})",
                                   [{k: t.get(k) for k in FELDER} for t in json.load(f)])
        with db:
            yield db
    finally:
        db.close()


def _sichern():
    """Liste ins Drive schreiben. Ist das Drive nicht da, bleibt die Änderung trotzdem gespeichert."""
    tmp = None
    try:
        if not os.path.isdir(SYSTEM):
            raise OSError("Drive nicht verfügbar")
        ordner = os.path.dirname(SICHERUNG)
        os.makedirs(ordner, exist_ok=True)
        with _db() as db:
            db.execute("BEGIN IMMEDIATE")      # Leitstand und Claude schreiben nacheinander, der neueste Stand bleibt stehen
            zeilen = [dict(r) for r in db.execute("SELECT * FROM todos ORDER BY id")]
            fd, tmp = tempfile.mkstemp(dir=ordner, prefix=".todos-")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(zeilen, f, ensure_ascii=False, indent=1)
            os.replace(tmp, SICHERUNG)
    except OSError as e:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
        print(f"To-dos: Sicherung ins Drive fehlgeschlagen: {e}", file=sys.stderr)


def _pruefen(d):
    """Nur bekannte Felder, bereinigt. Leerer Text oder leeres Datum löscht das Feld."""
    aus = {}
    for k, v in d.items():
        if k not in ("titel", "notiz", "wer", "faellig", "status", "ergebnis"):
            raise Datenfehler(f"Unbekanntes Feld: {k}")
        if v is not None and not isinstance(v, str):
            raise Datenfehler(f"Kein Text: {k}")
        aus[k] = (v or "").strip() or None
    if "titel" in aus and not aus["titel"]:
        raise Datenfehler("Titel fehlt")
    if "wer" in aus and aus["wer"] not in WER:
        raise Datenfehler("wer muss ich oder claude sein")
    if "status" in aus and aus["status"] not in STATUS:
        raise Datenfehler("status muss offen, rueckfrage, erledigt oder verworfen sein")
    if aus.get("faellig"):
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", aus["faellig"]):
                raise ValueError
            datetime.date.fromisoformat(aus["faellig"])
        except ValueError:
            raise Datenfehler("faellig muss ein Datum JJJJ-MM-TT sein") from None
    return aus


def _holen(db, id):
    r = db.execute("SELECT * FROM todos WHERE id=?", (id,)).fetchone()
    if not r:
        raise Datenfehler(f"Kein To-do {id}")
    return dict(r)


def anlegen(titel, notiz=None, wer="ich", faellig=None, frist=None):
    w = _pruefen({"titel": titel, "notiz": notiz, "wer": wer, "faellig": faellig})
    with _db() as db:
        id = db.execute("INSERT INTO todos(titel, notiz, wer, faellig, erstellt, geaendert, frist) VALUES(:titel,:notiz,:wer,:faellig,:am,:am,:frist)",
                        {**w, "am": _jetzt(), "frist": frist}).lastrowid
        neu = _holen(db, id)
    _sichern()
    return neu


def aendern(id, **felder):
    w = _pruefen(felder)
    with _db() as db:
        db.execute("BEGIN IMMEDIATE")
        alt = _holen(db, id)
        if w.get("status") and w["status"] != alt["status"]:
            w["erledigt_am"] = _jetzt() if w["status"] in ("erledigt", "verworfen") else None
        if w:
            w["geaendert"] = _jetzt()
            db.execute(f"UPDATE todos SET {', '.join(f'{k}=:{k}' for k in w)} WHERE id=:id", {**w, "id": id})
        neu = _holen(db, id)
    _sichern()
    return neu


def antworten(id, text):
    """Nora beantwortet eine Rückfrage: Frage und Antwort wandern in die Notiz, der Punkt geht zurück an Claude."""
    text = (text or "").strip() if isinstance(text, str) else ""
    if not text:
        raise Datenfehler("Antwort fehlt")
    with _db() as db:
        db.execute("BEGIN IMMEDIATE")
        t = _holen(db, id)
        if t["status"] != "rueckfrage":
            raise Datenfehler("Keine offene Rückfrage")
        notiz = "\n".join(x for x in (t["notiz"], f"Rückfrage: {t['ergebnis']}" if t["ergebnis"] else None, f"Antwort von {RUFNAME}: {text}") if x)
        db.execute("UPDATE todos SET notiz=?, ergebnis=NULL, status='offen', wer='claude', geaendert=? WHERE id=?", (notiz, _jetzt(), id))
        neu = _holen(db, id)
    _sichern()
    return neu


def liste(wer=None, mit_erledigten=False, heute=None):
    """Rückfragen zuerst, dann nach Fälligkeit (ohne Datum am Schluss); Abgeschlossenes zuletzt, Neuestes oben."""
    heute = heute or datetime.date.today()
    if wer is not None and wer not in WER:
        raise Datenfehler("wer muss ich oder claude sein")
    if not os.path.exists(DB) and not os.path.exists(SICHERUNG):
        return []
    with _db() as db:
        zeilen = [dict(r) for r in db.execute("SELECT * FROM todos ORDER BY id")]
    zu = lambda t: t["status"] in ("erledigt", "verworfen")
    offen = [t for t in zeilen if not zu(t) and wer in (None, t["wer"])]
    for t in offen:
        t["tage"] = (datetime.date.fromisoformat(t["faellig"]) - heute).days if t["faellig"] else None
    offen.sort(key=lambda t: (t["status"] != "rueckfrage", t["faellig"] or "9999", t["id"]))
    if not mit_erledigten:
        return offen
    return offen + sorted((t for t in zeilen if zu(t) and wer in (None, t["wer"])), key=lambda t: t["erledigt_am"] or "", reverse=True)


# ---------------------------------------------------------------- Verbindung zu den Fristen aus Dokumenten (db = Wissensdatenbank)
def _schluessel(text, datum):
    return json.dumps([text, datum], ensure_ascii=False)


def uebernommen():
    """Schlüssel der Fristen, die offen in Noras Liste stehen."""
    return {t["frist"] for t in liste() if t["frist"]}


def steht_drin(text, datum, schluessel):
    return _schluessel(text, datum) in schluessel


def uebernehmen(db, fid):
    """Frist oder To-do aus einem Dokument in Noras eigene Liste holen."""
    r = db.execute("SELECT f.beschreibung, f.datum, f.betrag, d.path FROM g_fristen f JOIN docs d ON d.id=f.doc_id WHERE f.id=?", (fid,)).fetchone()
    if not r:
        raise Datenfehler("Keine Frist")
    text, datum, betrag, pfad = r
    if steht_drin(text, datum, uebernommen()):
        raise Datenfehler("Steht schon in deiner Liste")
    notiz = "\n".join(x for x in (f"Betrag: {betrag}" if betrag else None, f"Quelle: {pfad}") if x)
    tag = datum if datum and re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum) else None
    return anlegen(text, notiz, faellig=tag, frist=_schluessel(text, datum))


def frist_nachziehen(db, t):
    """Nach einer Statusänderung in der Liste: die zugehörige Frist ebenso abschliessen oder wieder öffnen. True = etwas geändert."""
    if not t["frist"]:
        return False
    import graph as G
    text, datum = json.loads(t["frist"])
    zu = t["status"] in ("erledigt", "verworfen")
    betroffen = ("offen", "ruhend") if zu else ("erledigt", "verworfen")
    geaendert = False
    for fid, in db.execute("SELECT id FROM g_fristen WHERE beschreibung=? AND datum IS ? AND status IN (?,?)", (text, datum, *betroffen)).fetchall():
        geaendert |= G.set_frist_status(db, fid, t["status"] if zu else "offen", E.persoenlich("über Noras To-do-Liste"))
    return geaendert


def von_frist(db, fid, status):
    """Nach einer Statusänderung der Frist: den übernommenen Punkt in der Liste nachziehen (der neueste, falls mehrfach übernommen)."""
    r = db.execute("SELECT beschreibung, datum FROM g_fristen WHERE id=?", (fid,)).fetchone()
    if not r or status not in ("offen", "erledigt", "verworfen"):
        return
    passend = [t for t in liste(mit_erledigten=True) if t["frist"] == _schluessel(*r)]
    if passend:
        t = max(passend, key=lambda t: t["id"])
        if (t["status"] in ("erledigt", "verworfen")) != (status != "offen"):
            aendern(t["id"], status=status)
