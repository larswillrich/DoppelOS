"""Wissensdatenbank über die Ablage: Textextraktion, Chunking, Embeddings (Ollama bge-m3), SQLite (sqlite-vec + FTS5), hybride Suche.

Wird genutzt von:
  - wissen_aktualisieren.py (Repo-Root)    Index aufbauen/aktualisieren
  - mcp_server.py                          Suche als Tool für Claude Code
Index-Datei liegt lokal (nicht im Drive): Einstellung daten.wissen, üblich ~/.local/share/wissen/index.sqlite
"""
import csv, hashlib, json, os, re, sqlite3, subprocess, shutil, time, unicodedata, urllib.request, zipfile
from html import unescape

import sqlite_vec

import lesen
from pfade import ARCHIV, DATEN as DATA, DRIVE, EINGAENGE, EINGANG, OCR   # Ablage (Daten); OCR-Programm liegt im Repository
DB_PATH = os.path.join(DATA, "index.sqlite")
PDFTOTEXT = shutil.which("pdftotext") or "/opt/homebrew/bin/pdftotext"
OLLAMA_URL = "http://127.0.0.1:11434"
import mailtext  # noqa: E402  (liegt im selben Ordner)

OLLAMA_BIN = shutil.which("ollama") or "/opt/homebrew/bin/ollama"
EMBED_MODEL = "bge-m3"
DIM = 1024

# Was indexiert wird
SKIP_TOP = {"_System", EINGANG, *EINGAENGE}   # Eingangsordner werden erst nach dem Einsortieren indexiert
ABLAGE_LOG = os.path.join(DRIVE, "_System", "Scan-Sortierer", "log.csv")   # Protokoll des Sortierers: was aus Input/ abgelegt wurde
SKIP_DIRS = {".git", ".svn", "node_modules", "target", "bin", "build", ".claude", "__pycache__", ".texpadtmp"}
TEXT_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff", ".gif", ".bmp",
            ".docx", ".xlsx", ".pptx", ".doc", ".rtf", ".odt", ".htm", ".html",
            ".txt", ".md", ".csv", ".ics", ".tex", ".eml",
            ".xps", ".note", ".ods", ".xls", ".ppt", ".drawio", ".zip", ".rar"}
# Audio (z.B. MP3s eines Sprachkurses) bleibt bewusst draussen: weder Text noch aussagekräftige Namen
NAME_ONLY_EXT = {".gdoc", ".gsheet", ".gslides", ".mp4", ".vsd"}          # nur über Dateiname/Ordner auffindbar (.gdoc & Co. sind
                                                                          # reine Google-Verknüpfungen ohne Inhalt)
# Formate, die --ohne-text-neu bei leerem Text noch einmal liest (Texterkennung/Extraktoren können dazugekommen sein)
NEU_LESEN_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff", ".gif", ".bmp", ".webp",
                 ".xps", ".note", ".ods", ".xls", ".ppt", ".drawio", ".zip", ".rar", ".7z"}
MAX_TEXT = 120_000          # Zeichen pro Dokument
MAX_OCR_PAGES = 10
CHUNK = 1800
OVERLAP = 300

N = lambda s: unicodedata.normalize("NFC", s)


# ---------------------------------------------------------------- Datenbank
BACKUP_PATH = os.path.join(DRIVE, "_System", "Wissen", "index-backup.sqlite")   # Sicherung im Drive (eine Datei)


def backup_veraltet():
    """True, wenn der lokale Index (inkl. -wal) neuer ist als die Sicherung im Drive – z.B. nach Entscheidungen über
    MCP (Frist erledigt, Dubletten) oder im Leitstand, die selbst keine Sicherung auslösen."""
    if not os.path.exists(BACKUP_PATH):
        return True
    teile = [DB_PATH] + ([DB_PATH + "-wal"] if os.path.exists(DB_PATH + "-wal") and os.path.getsize(DB_PATH + "-wal") else [])
    lokal = max(os.path.getmtime(p) for p in teile)   # eine leere -wal wird schon beim Lesen angefasst
    return lokal > os.path.getmtime(BACKUP_PATH) + 1


def backup(db):
    """Konsistente Kopie des lokalen Index ins Drive (SQLite-Backup-API, dann atomar ersetzen)."""
    tmp = os.path.join(DATA, "index-backup.tmp")
    if os.path.exists(tmp):
        os.remove(tmp)
    dst = sqlite3.connect(tmp)
    db.backup(dst)
    dst.execute("PRAGMA journal_mode=DELETE")       # Einzeldatei ohne -wal/-shm
    dst.close()
    drive_tmp = BACKUP_PATH + ".tmp"
    shutil.copyfile(tmp, drive_tmp)
    os.replace(drive_tmp, BACKUP_PATH)
    os.remove(tmp)
    return BACKUP_PATH


def restore():
    """Lokalen Index aus der Drive-Sicherung wiederherstellen."""
    if not os.path.exists(BACKUP_PATH):
        raise FileNotFoundError(f"Keine Sicherung gefunden: {BACKUP_PATH}")
    os.makedirs(DATA, exist_ok=True)
    for suffix in ("-wal", "-shm"):
        if os.path.exists(DB_PATH + suffix):
            os.remove(DB_PATH + suffix)
    tmp = DB_PATH + ".restore"
    shutil.copyfile(BACKUP_PATH, tmp)
    os.replace(tmp, DB_PATH)
    return DB_PATH


def connect():
    os.makedirs(DATA, exist_ok=True)
    if not os.path.exists(DB_PATH) and os.path.exists(BACKUP_PATH):
        restore()                                    # z.B. neuer Mac: Index aus dem Drive übernehmen
    db = sqlite3.connect(DB_PATH)
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=30000")         # Graph-Lauf und MCP-Server greifen parallel zu
    db.executescript(f"""
    CREATE TABLE IF NOT EXISTS docs(
        id INTEGER PRIMARY KEY, path TEXT UNIQUE, hash TEXT, size INTEGER, mtime REAL, ext TEXT,
        area TEXT, date TEXT, title TEXT, n_chunks INTEGER, text_len INTEGER, indexed_at TEXT);
    CREATE INDEX IF NOT EXISTS docs_hash ON docs(hash);
    CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, doc_id INTEGER, seq INTEGER, text TEXT);
    CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
    CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(embedding float[{DIM}] distance_metric=cosine);
    CREATE VIRTUAL TABLE IF NOT EXISTS fts_chunks USING fts5(text, content='chunks', content_rowid='id',
        tokenize='unicode61 remove_diacritics 2');

    -- Knowledge Graph (befüllt von graph.py)
    CREATE TABLE IF NOT EXISTS g_entities(id INTEGER PRIMARY KEY, typ TEXT, name TEXT, attrs TEXT DEFAULT '{{}}', erstellt TEXT);
    CREATE TABLE IF NOT EXISTS g_aliases(alias TEXT PRIMARY KEY, entity_id INTEGER);
    CREATE INDEX IF NOT EXISTS g_aliases_e ON g_aliases(entity_id);
    CREATE TABLE IF NOT EXISTS g_mentions(entity_id INTEGER, doc_id INTEGER, rolle TEXT, PRIMARY KEY(entity_id, doc_id));
    CREATE INDEX IF NOT EXISTS g_mentions_doc ON g_mentions(doc_id);
    CREATE TABLE IF NOT EXISTS g_relations(id INTEGER PRIMARY KEY, src INTEGER, typ TEXT, dst INTEGER, doc_id INTEGER,
        von TEXT, bis TEXT, details TEXT, UNIQUE(src, typ, dst, doc_id));
    CREATE INDEX IF NOT EXISTS g_rel_src ON g_relations(src);
    CREATE INDEX IF NOT EXISTS g_rel_dst ON g_relations(dst);
    CREATE INDEX IF NOT EXISTS g_rel_doc ON g_relations(doc_id);
    CREATE TABLE IF NOT EXISTS g_fristen(id INTEGER PRIMARY KEY, doc_id INTEGER, entity_id INTEGER, art TEXT, beschreibung TEXT,
        datum TEXT, betrag TEXT, status TEXT DEFAULT 'offen', erledigt_am TEXT, notiz TEXT);
    CREATE INDEX IF NOT EXISTS g_fristen_doc ON g_fristen(doc_id);
    CREATE TABLE IF NOT EXISTS g_docs(doc_id INTEGER PRIMARY KEY, hash TEXT, doc_typ TEXT, datum TEXT, zusammenfassung TEXT,
        extrahiert_am TEXT);
    -- Attribute, die ein neueres Dokument überholt oder widerlegt (graph.korrigieren, art "attribut"). Eigene Tabelle, damit der
    -- Status eine erneute Extraktion des Quelldokuments übersteht.
    CREATE TABLE IF NOT EXISTS g_attr_status(entity_id INTEGER, name TEXT, wert TEXT, status TEXT, am TEXT, notiz TEXT, status_doc INTEGER,
        PRIMARY KEY(entity_id, name, wert));
    -- Mögliche Doppeleinträge (graph.dubletten_bereinigen): vorschlag | zusammengefuehrt | verschieden
    CREATE TABLE IF NOT EXISTS g_dubletten(a INTEGER, b INTEGER, grund TEXT, status TEXT DEFAULT 'vorschlag', am TEXT, notiz TEXT,
        name_a TEXT, name_b TEXT, PRIMARY KEY(a, b));
    -- Automatische Änderungen am Graph mit den Daten fürs Zurücknehmen (graph.umhaengen, graph.angebote_abschliessen).
    -- art: umgehaengt (Dokument gehört zu `nach` statt `von`) | abgeschlossen (Angebot `von` wurde Vertrag). Über den Hash gilt eine
    -- Umhängung auch, wenn dieselbe Datei neu extrahiert wird. status: aktiv | zurueckgenommen
    CREATE TABLE IF NOT EXISTS g_aenderungen(id INTEGER PRIMARY KEY, art TEXT, doc_id INTEGER, hash TEXT, von INTEGER, nach INTEGER,
        am TEXT, notiz TEXT, daten TEXT, status TEXT DEFAULT 'aktiv');
    -- Lebensbereich und Unterkategorie je Entität (kategorien.py), daraus baut der Leitstand die Hierarchie
    CREATE TABLE IF NOT EXISTS g_kategorien(entity_id INTEGER PRIMARY KEY, bereich TEXT, unter TEXT, quelle TEXT, am TEXT);
    """)
    if "gelesen" not in {r[1] for r in db.execute("PRAGMA table_info(g_docs)")}:     # Zeichen, die die Extraktion gesehen hat
        db.execute("ALTER TABLE g_docs ADD COLUMN gelesen INTEGER")
    # Beziehungen, die ein neueres Dokument widerlegt oder überholt: Sie bleiben samt Beleg erhalten, zählen aber nicht mehr (graph.korrigieren).
    spalten = {r[1] for r in db.execute("PRAGMA table_info(g_relations)")}
    for spalte, typ in (("status", "TEXT DEFAULT 'aktiv'"), ("status_am", "TEXT"), ("status_notiz", "TEXT"), ("status_doc", "INTEGER")):
        if spalte not in spalten:
            db.execute(f"ALTER TABLE g_relations ADD COLUMN {spalte} {typ}")
    return db


def delete_doc(db, doc_id):
    ids = [r[0] for r in db.execute("SELECT id FROM chunks WHERE doc_id=?", (doc_id,))]
    for cid, text in db.execute("SELECT id, text FROM chunks WHERE doc_id=?", (doc_id,)).fetchall():
        db.execute("INSERT INTO fts_chunks(fts_chunks, rowid, text) VALUES('delete', ?, ?)", (cid, text))
    if ids:
        db.execute(f"DELETE FROM vec_chunks WHERE rowid IN ({','.join('?' * len(ids))})", ids)
    db.execute("DELETE FROM chunks WHERE doc_id=?", (doc_id,))
    for t in ("g_mentions", "g_relations", "g_fristen", "g_docs"):      # Graph-Einträge aus diesem Dokument
        db.execute(f"DELETE FROM {t} WHERE doc_id=?", (doc_id,))
    db.execute("DELETE FROM docs WHERE id=?", (doc_id,))


# ---------------------------------------------------------------- Ollama
def ensure_ollama():
    try:
        urllib.request.urlopen(OLLAMA_URL + "/api/version", timeout=2)
        return
    except Exception:
        pass
    subprocess.Popen([OLLAMA_BIN, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(30):
        time.sleep(1)
        try:
            urllib.request.urlopen(OLLAMA_URL + "/api/version", timeout=2)
            return
        except Exception:
            pass
    raise RuntimeError("Ollama läuft nicht und konnte nicht gestartet werden (ollama serve).")


def embed(texts):
    req = urllib.request.Request(OLLAMA_URL + "/api/embed",
                                 data=json.dumps({"model": EMBED_MODEL, "input": texts, "truncate": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["embeddings"]


# ---------------------------------------------------------------- Extraktion
def _run(cmd, timeout=300):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace").stdout
    except Exception:
        return ""


def _office_xml(path, ext):
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if ext == ".docx":
                parts = [n for n in names if n.startswith("word/") and n.endswith(".xml") and ("document" in n or "header" in n or "footer" in n)]
            elif ext == ".ods":
                parts = ["content.xml"]
            elif ext == ".pptx":
                parts = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[-1]))
            else:  # xlsx
                parts = [n for n in names if n == "xl/sharedStrings.xml" or re.match(r"xl/worksheets/sheet\d+\.xml", n)]
            out = []
            for n in parts:
                xml = z.read(n).decode("utf-8", "replace")
                xml = re.sub(r"</(w:p|a:p|row|table:table-row)>", "\n", xml)
                out.append(unescape(re.sub(r"<[^>]+>", " ", xml)))
            return "\n".join(out)
    except Exception:
        return ""


# Passwortgeschützte PDFs (z.B. Banken, Lohnabrechnungen): Kandidaten-Passwörter liegen nur im
# macOS-Schlüsselbund (Dienst "wissen-pdf", ein Eintrag, Passwörter durch Zeilenumbruch getrennt), nie im Drive oder im Code.
_PDF_PW = None


def _pdf_passwoerter():
    global _PDF_PW
    if _PDF_PW is None:
        roh = _run(["security", "find-generic-password", "-s", "wissen-pdf", "-w"], 20)
        _PDF_PW = [x for x in roh.replace("\\n", "\n").splitlines() if x.strip()]
    return _PDF_PW


def _pdf_text(path):
    t = _run([PDFTOTEXT, "-layout", path, "-"], 600)
    if t.strip() or not _pdf_passwoerter():
        return t
    try:
        geschuetzt = "Incorrect password" in subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60,
                                                            errors="replace").stderr
    except Exception:
        geschuetzt = False
    if geschuetzt:
        for pw in _pdf_passwoerter():
            if subprocess.run(["pdfinfo", "-upw", pw, path], capture_output=True, timeout=60).returncode != 0:
                continue
            t = _run([PDFTOTEXT, "-layout", "-upw", pw, path, "-"], 600)
            if len(re.sub(r"\s", "", t)) < 80 and os.path.exists(OCR):     # geschützter Scan: Seiten als Bild rendern, dann OCR
                import tempfile
                with tempfile.TemporaryDirectory() as tmp:
                    _run([shutil.which("pdftoppm") or "/opt/homebrew/bin/pdftoppm", "-upw", pw, "-r", "200", "-l", str(MAX_OCR_PAGES),
                          "-png", path, os.path.join(tmp, "s")], 600)
                    t = "\n\n".join(lesen.ocr(OCR, os.path.join(tmp, b)) for b in sorted(os.listdir(tmp)))
            return t
    return t


# ---- weitere Formate: XPS, Notability-Notizen, alte Excel-/PowerPoint-Dateien, draw.io, Archive
def _ocr_bytes(data, suffix=".png"):
    """Bild aus dem Speicher durch das OCR-Programm schicken (temporäre Datei, nicht im Drive)."""
    if not os.path.exists(OCR):
        return ""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        f = os.path.join(tmp, "bild" + suffix)
        with open(f, "wb") as fh:
            fh.write(data)
        return lesen.ocr(OCR, f)


def _xps_text(path):
    """XPS (Zip mit .fpage-XML): Text steht in den Glyphs-Elementen; Seiten ohne Text (Scans) laufen durch OCR."""
    try:
        with zipfile.ZipFile(path) as z:
            seiten = sorted((n for n in z.namelist() if n.lower().endswith(".fpage")),
                            key=lambda n: [int(x) for x in re.findall(r"\d+", n)])
            out = []
            for n in seiten:
                xml = z.read(n).decode("utf-8", "replace")
                zeilen = {}
                for tag in re.findall(r"<Glyphs\b[^>]*>", xml):
                    u = re.search(r'UnicodeString="([^"]*)"', tag)
                    y = re.search(r'OriginY="([-\d.]+)"', tag)
                    x = re.search(r'OriginX="([-\d.]+)"', tag)
                    if u and y:
                        zeilen.setdefault(round(float(y.group(1)) / 4), []).append((float(x.group(1)) if x else 0, unescape(u.group(1))))
                out.append("\n".join(" ".join(t for _, t in sorted(zeilen[k])) for k in sorted(zeilen)))
            t = "\n\n".join(out)
            if len(re.sub(r"\s", "", t)) < 80:        # gescannt: eingebettete Seitenbilder lesen
                bilder = [n for n in z.namelist() if re.search(r"Resources/Images/[^/]+\.(jpe?g|png)$", n, re.I)][:MAX_OCR_PAGES]
                t += "\n\n".join(_ocr_bytes(z.read(n), os.path.splitext(n)[1]) for n in bilder)
            return t
    except Exception:
        return ""


def _xls_text(path):
    """Excel 97-2003 (BIFF8/BIFF5) ohne Zusatzpaket: Zellen als Tabellenzeilen, Blattnamen als Überschrift."""
    import struct
    try:
        import olefile
        ole = olefile.OleFileIO(path)
        name = "Workbook" if ole.exists("Workbook") else "Book"
        data = ole.openstream(name).read()
    except Exception:
        return ""
    recs, i = [], 0
    while i + 4 <= len(data):
        rid, ln = struct.unpack_from("<HH", data, i)
        recs.append((rid, data[i + 4:i + 4 + ln])); i += 4 + ln
    sst, sheets, blaetter, cur = [], [], [], None

    def rk(v):
        if v & 2:
            x = float(v >> 2 if not v & 0x80000000 else (v >> 2) - (1 << 30))
        else:
            x = struct.unpack("<d", struct.pack("<Q", (v & 0xFFFFFFFC) << 32))[0]
        return x / 100 if v & 1 else x

    def num(x):
        return f"{x:.10g}"

    k = 0
    while k < len(recs):
        rid, d = recs[k]
        if rid == 0xFC:                                           # SST + CONTINUE
            chunks = [d[8:]]
            while k + 1 < len(recs) and recs[k + 1][0] == 0x3C:
                k += 1; chunks.append(recs[k][1])
            ci, pos = 0, 0

            def lies(n):
                nonlocal ci, pos
                b = b""
                while n > 0 and ci < len(chunks):
                    if pos >= len(chunks[ci]):
                        ci += 1; pos = 0; continue
                    t = chunks[ci][pos:pos + n]; b += t; pos += len(t); n -= len(t)
                return b
            try:
                for _ in range(struct.unpack_from("<I", d, 4)[0]):
                    cch, fl = struct.unpack("<HB", lies(3))
                    runs = struct.unpack("<H", lies(2))[0] if fl & 8 else 0
                    ext = struct.unpack("<I", lies(4))[0] if fl & 4 else 0
                    u16, rest, s = fl & 1, cch, ""
                    while rest > 0:
                        if pos >= len(chunks[ci]):
                            ci += 1; pos = 0
                            if ci >= len(chunks):
                                break
                            u16 = chunks[ci][0] & 1; pos = 1
                        n = min(rest, (len(chunks[ci]) - pos) // (2 if u16 else 1))
                        if n <= 0:
                            ci += 1; pos = 0; continue
                        b = chunks[ci][pos:pos + n * (2 if u16 else 1)]; pos += len(b)
                        s += b.decode("utf-16-le" if u16 else "cp1252", "replace"); rest -= n
                    lies(runs * 4 + ext); sst.append(s)
            except Exception:
                pass
        elif rid == 0x85 and len(d) > 8:
            n = d[6]; sheets.append(d[8:8 + n * (2 if d[7] & 1 else 1)].decode("utf-16-le" if d[7] & 1 else "cp1252", "replace"))
        elif rid == 0x809:                                        # BOF: erstes = Workbook-Globals, danach je ein Blatt
            cur = {}; blaetter.append(cur)
        elif cur is not None:
            try:
                if rid == 0xFD:
                    r, c, _, ix = struct.unpack_from("<HHHI", d); cur[(r, c)] = sst[ix]
                elif rid == 0x204:
                    r, c, _, n = struct.unpack_from("<HHHH", d); cur[(r, c)] = d[8:8 + n].decode("cp1252", "replace")
                elif rid == 0x203:
                    r, c = struct.unpack_from("<HH", d); cur[(r, c)] = num(struct.unpack_from("<d", d, 6)[0])
                elif rid == 0x27E:
                    r, c = struct.unpack_from("<HH", d); cur[(r, c)] = num(rk(struct.unpack_from("<I", d, 6)[0]))
                elif rid == 0xBD:
                    r, c0 = struct.unpack_from("<HH", d)
                    for j in range((len(d) - 6) // 6):
                        cur[(r, c0 + j)] = num(rk(struct.unpack_from("<I", d, 4 + j * 6 + 2)[0]))
            except Exception:
                pass
        k += 1
    out = []
    for n, bl in enumerate(blaetter[1:]):
        if not bl:
            continue
        out.append(f"## {sheets[n] if n < len(sheets) else 'Blatt ' + str(n + 1)}")
        for r in sorted({r for r, _ in bl}):
            out.append("\t".join(bl.get((r, c), "") for c in range(max(c for rr, c in bl if rr == r) + 1)).rstrip())
    if not out and sst:
        out = sst
    return "\n".join(out)


def _ppt_text(path):
    """PowerPoint 97-2003: Text aus TextChars-/TextBytesAtom des Streams 'PowerPoint Document'."""
    import struct
    try:
        import olefile
        data = olefile.OleFileIO(path).openstream("PowerPoint Document").read()
    except Exception:
        return ""
    out = []

    def scan(a, b):
        while a + 8 <= b:
            vi, typ, ln = struct.unpack_from("<HHI", data, a)
            e = a + 8 + ln
            if e > b:
                break
            if vi & 0xF == 0xF:
                scan(a + 8, e)
            elif typ == 0x0FA0:
                out.append(data[a + 8:e].decode("utf-16-le", "replace"))
            elif typ == 0x0FA8:
                out.append(data[a + 8:e].decode("cp1252", "replace"))
            a = e
    scan(0, len(data))
    return "\n".join(x.replace("\r", "\n").replace("\x0b", "\n") for x in out)


def _drawio_text(path):
    """draw.io: Beschriftungen der Formen (Diagramme sind meist deflate+base64 gepackt)."""
    import base64, zlib, urllib.parse
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            raw = f.read(30_000_000)
    except OSError:
        return ""
    xmls = []
    for body in re.findall(r"<diagram\b[^>]*>(.*?)</diagram>", raw, re.S) or [raw]:
        body = body.strip()
        if body and not body.startswith("<"):
            try:
                body = urllib.parse.unquote(zlib.decompress(base64.b64decode(body), -15).decode("utf-8", "replace"))
            except Exception:
                continue
        xmls.append(body)
    out, seen = [], set()
    for x in xmls:
        for v in re.findall(r'\b(?:value|label)="([^"]*)"', x):
            v = unescape(re.sub(r"<[^>]+>", " ", unescape(v))).strip()
            if len(v) > 1 and v not in seen:
                seen.add(v); out.append(v)
    return "\n".join(out)


_NOTE_RAUSCHEN = re.compile(r"^(?:[A-Za-z]+Key|NS\w+|\{[-\d., {}]*\}|[-\d., ]+|[0-9A-Fa-f-]{36}|[A-Za-z0-9+/=]{25,}|\w+-\w+(?:-\w+)*"
                            r"|en_US|iPad|HelveticaNeue\S*|Legacy:\d+|No Lines|\w+Color|\$\w+|[\w ./-]+\.(?:pdf|jpe?g|png)|https?://\S+)$")


def _note_text(path):
    """Notability-.note (Zip): getippter Text aus Session.plist, Text eingebetteter PDFs/Bilder und OCR der Vorschau
    der ersten Seite (Handschrift, unsicher). Handschrift selbst liegt nur als Striche vor."""
    import plistlib
    try:
        with zipfile.ZipFile(path) as z:
            namen = z.namelist()
            teile, tipp = [], []
            for n in namen:
                if n.endswith("/Session.plist") or n == "Session.plist":
                    try:
                        for o in plistlib.loads(z.read(n)).get("$objects", []):
                            if isinstance(o, str) and re.search(r"[A-Za-zÄÖÜäöüß]{3}", o) and not _NOTE_RAUSCHEN.match(o.strip()):
                                tipp.append(o.strip())
                    except Exception:
                        pass
            if tipp:
                teile.append("Getippter Text:\n" + "\n".join(tipp))
            import tempfile
            for n in namen:
                if re.search(r"/PDFs/[^/]+\.pdf$", n, re.I) and z.getinfo(n).file_size < 100_000_000:
                    with tempfile.TemporaryDirectory() as tmp:
                        f = os.path.join(tmp, "e.pdf")
                        with open(f, "wb") as fh:
                            fh.write(z.read(n))
                        t = _pdf_text(f)
                        if len(re.sub(r"\s", "", t)) < 80:
                            t = lesen.ocr(OCR, f, MAX_OCR_PAGES)
                        if t.strip():
                            teile.append("Eingebettetes PDF:\n" + t)
                elif re.search(r"/Images/[^/]+\.(jpe?g|png)$", n, re.I):
                    t = _ocr_bytes(z.read(n), os.path.splitext(n)[1])
                    if t.strip():
                        teile.append("Eingebettetes Bild:\n" + t)
            vorschau = next((n for n in namen if n.endswith("/thumb6x.png")), None) or next((n for n in namen if n.endswith("/thumb3x.png")), None)
            if vorschau:
                t = _ocr_bytes(z.read(vorschau)).strip()
                if len(t) > 20:
                    teile.append("Vorschau der ersten Seite (Handschrift per OCR, unsicher):\n" + t)
            return "\n\n".join(teile)
    except Exception:
        return ""


ARCHIV_MAX_DATEIEN = 40     # bis zu dieser Zahl Dateien wird auch der Inhalt gelesen, grössere Archive nur aufgelistet
ARCHIV_LISTE = 150


def _archiv_text(path, ext):
    """Archive: Dateiliste; kleine ZIPs zusätzlich der Text der Dokumente darin (entpackt nur in ein Temp-Verzeichnis)."""
    namen, teile = [], []
    if ext == ".zip":
        try:
            with zipfile.ZipFile(path) as z:
                infos = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/")]
                namen = [i.filename for i in infos]
                if len(infos) <= ARCHIV_MAX_DATEIEN and not any(i.flag_bits & 1 for i in infos):
                    import tempfile
                    with tempfile.TemporaryDirectory() as tmp:
                        for k, i in enumerate(infos):
                            e = os.path.splitext(i.filename)[1].lower()
                            if e in TEXT_EXT and e not in {".zip", ".rar", ".jpg", ".jpeg", ".png", ".gif"} and i.file_size < 50_000_000:
                                f = os.path.join(tmp, f"m{k}{e}")
                                with open(f, "wb") as fh:
                                    fh.write(z.read(i))
                                t = extract_text(f)
                                if t:
                                    teile.append(f"=== {i.filename} ===\n{t[:20000]}")
        except Exception:
            return ""
    else:      # .rar/.7z: nur auflisten (7z kann beide lesen)
        sz = shutil.which("7z") or "/opt/homebrew/bin/7z"
        if os.path.exists(sz):
            roh = _run([sz, "l", "-ba", "-slt", path], 120)
            namen = re.findall(r"^Path = (.+)$", roh, re.M)
    if not namen:
        return ""
    typen = {}
    for n in namen:
        e = os.path.splitext(n)[1].lower() or "(ohne Endung)"
        typen[e] = typen.get(e, 0) + 1
    kopf = (f"Archiv {ext} mit {len(namen)} Dateien. Typen: " +
            ", ".join(f"{e} {c}" for e, c in sorted(typen.items(), key=lambda x: -x[1])[:8]) +
            "\nDateien:\n" + "\n".join(namen[:ARCHIV_LISTE]) + ("\n…" if len(namen) > ARCHIV_LISTE else ""))
    return "\n\n".join([kopf] + teile)


def extract_text(path):
    ext = os.path.splitext(path)[1].lower()
    t = ""
    if ext == ".pdf":
        t = _pdf_text(path)
        if len(re.sub(r"\s", "", t)) < 200:      # Scan ohne oder mit unbrauchbarer Textebene: der längere Text gilt
            t = max(t, lesen.ocr(OCR, path, MAX_OCR_PAGES), key=lambda x: len(re.sub(r"\s", "", x)))
    elif ext in {".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff", ".gif", ".bmp"}:
        t = lesen.ocr(OCR, path)
    elif ext in {".docx", ".xlsx", ".pptx", ".ods"}:
        t = _office_xml(path, ext)
    elif ext == ".xps":
        t = _xps_text(path)
    elif ext == ".xls":
        t = _xls_text(path)
    elif ext == ".ppt":
        t = _ppt_text(path)
    elif ext == ".drawio":
        t = _drawio_text(path)
    elif ext == ".note":
        t = _note_text(path)
    elif ext in {".zip", ".rar", ".7z"}:
        t = _archiv_text(path, ext)
    elif ext in {".doc", ".rtf", ".odt", ".htm", ".html", ".webarchive"}:
        t = _run(["textutil", "-convert", "txt", "-stdout", path])
    elif ext == ".eml":
        try:
            t = mailtext.eml_text(path, MAX_TEXT)
        except Exception:      # defekte Mail: lieber Rohtext als gar nichts
            with open(path, errors="replace") as f:
                t = f.read(MAX_TEXT)
    elif ext not in TEXT_EXT:   # andere Endung aus Input/: lesen, wenn es Text ist; Binärdateien bleiben nur über den Namen auffindbar
        try:
            with open(path, "rb") as f:
                if b"\0" not in f.read(8192):
                    f.seek(0)
                    t = f.read(MAX_TEXT * 4).decode("utf-8", "replace")
        except OSError:
            t = ""
    elif ext in {".txt", ".md", ".csv", ".ics", ".tex"}:
        try:
            with open(path, errors="replace") as f:
                t = f.read(MAX_TEXT)
        except OSError:
            t = ""
    t = re.sub(r"[ \t ]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t).strip()
    return t[:MAX_TEXT]


# ---------------------------------------------------------------- Metadaten & Chunking
def meta_for(rel):
    parts = rel.split("/")
    area = "/".join(parts[:3]) if len(parts) > 3 else "/".join(parts[:-1])
    m = re.match(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?_", parts[-1])
    date = "-".join(x for x in m.groups() if x) if m else ""
    title = os.path.splitext(parts[-1])[0]
    return area, date, title


def header_for(rel):
    folder, name = os.path.split(rel)
    return f"Datei: {name}\nOrdner: {folder}\n"


def chunk_text(rel, text):
    head = header_for(rel)
    if not text:
        return [head + "(kein Textinhalt – nur über Name und Ordner auffindbar)"]
    paras = re.split(r"\n\n+", text)
    chunks, cur = [], ""
    for p in paras:
        while len(p) > CHUNK:                     # sehr lange Absätze hart teilen
            if cur:
                chunks.append(cur); cur = ""
            chunks.append(p[:CHUNK]); p = p[CHUNK - OVERLAP:]
        if len(cur) + len(p) + 2 > CHUNK and cur:
            chunks.append(cur)
            cur = cur[-OVERLAP:] + "\n\n" + p
        else:
            cur = (cur + "\n\n" + p) if cur else p
    if cur.strip():
        chunks.append(cur)
    return [head + c for c in chunks]


def file_hash(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def aus_input_abgelegt():
    """Aus Input/ einsortierte Dateien laut Protokoll: Sie kommen in den Index, egal welche Endung sie haben und wo sie liegen."""
    try:
        with open(ABLAGE_LOG, encoding="utf-8", newline="") as f:
            ziele = [r["ziel"] for r in csv.DictReader(f) if N(r["quelle"]).startswith("Input/")]
    except (OSError, KeyError):
        return
    for rel in ziele:
        p = os.path.join(DRIVE, rel)
        if f"/{ARCHIV}/Duplikate/" not in N(rel) and os.path.isfile(p):
            yield N(rel), p


def iter_files():
    gesehen = set()
    for rel, p in _iter_ablage():
        gesehen.add(rel)
        yield rel, p
    for rel, p in aus_input_abgelegt():
        if rel not in gesehen:
            gesehen.add(rel)
            yield rel, p


def _iter_ablage():
    for top in sorted(os.listdir(DRIVE)):
        if top in SKIP_TOP or top.startswith("."):
            continue
        full = os.path.join(DRIVE, top)
        if os.path.isfile(full):
            ext = os.path.splitext(top)[1].lower()
            if ext in TEXT_EXT or ext in NAME_ONLY_EXT:
                yield N(top), full
            continue
        for dp, dn, fn in os.walk(full):
            # .pages/.numbers/.key sind Pakete: darin nur Vorschaubilder ohne Text
            dn[:] = [d for d in dn if d not in SKIP_DIRS and not d.startswith(".") and not d.endswith((".app", ".pages", ".numbers", ".key"))]
            for f in fn:
                ext = os.path.splitext(f)[1].lower()
                if f.startswith((".", "~$")) or (ext not in TEXT_EXT and ext not in NAME_ONLY_EXT):
                    continue
                p = os.path.join(dp, f)
                yield N(os.path.relpath(p, DRIVE)), p


# ---------------------------------------------------------------- Indexieren
def index_document(db, rel, full, st, digest):
    ext = os.path.splitext(rel)[1].lower()
    text = extract_text(full) if ext not in NAME_ONLY_EXT else ""
    chunks = chunk_text(rel, text)
    vecs = []
    for i in range(0, len(chunks), 16):
        vecs += embed(chunks[i:i + 16])
    area, date, title = meta_for(rel)
    cur = db.execute("INSERT INTO docs(path,hash,size,mtime,ext,area,date,title,n_chunks,text_len,indexed_at) "
                     "VALUES(?,?,?,?,?,?,?,?,?,?,datetime('now'))",
                     (rel, digest, st.st_size, st.st_mtime, ext, area, date, title, len(chunks), len(text)))
    doc_id = cur.lastrowid
    for seq, (c, v) in enumerate(zip(chunks, vecs)):
        cid = db.execute("INSERT INTO chunks(doc_id,seq,text) VALUES(?,?,?)", (doc_id, seq, c)).lastrowid
        db.execute("INSERT INTO vec_chunks(rowid, embedding) VALUES(?, ?)", (cid, sqlite_vec.serialize_float32(v)))
        db.execute("INSERT INTO fts_chunks(rowid, text) VALUES(?, ?)", (cid, c))
    return len(chunks)


def retitle_doc(db, doc_id, rel):
    """Datei wurde verschoben/umbenannt: Pfad, Metadaten und Kopfzeile der Chunks anpassen (ohne neu zu embedden)."""
    area, date, title = meta_for(rel)
    db.execute("UPDATE docs SET path=?, area=?, date=?, title=? WHERE id=?", (rel, area, date, title, doc_id))
    for cid, text in db.execute("SELECT id, text FROM chunks WHERE doc_id=?", (doc_id,)).fetchall():
        body = text.split("\n", 2)[2] if text.startswith("Datei: ") and text.count("\n") >= 2 else text
        new = header_for(rel) + body
        db.execute("INSERT INTO fts_chunks(fts_chunks, rowid, text) VALUES('delete', ?, ?)", (cid, text))
        db.execute("UPDATE chunks SET text=? WHERE id=?", (new, cid))
        db.execute("INSERT INTO fts_chunks(rowid, text) VALUES(?, ?)", (cid, new))


# ---------------------------------------------------------------- Suche
def _fts_query(q):
    words = [w for w in re.findall(r"[\w\-\.\/]+", q, re.UNICODE) if len(w) > 1]
    stop = {"der", "die", "das", "und", "oder", "mit", "von", "für", "ich", "wann", "wie", "was", "wo", "welche", "welcher",
            "habe", "hat", "ist", "ein", "eine", "einen", "mir", "mein", "meine", "the", "and", "an", "am", "im", "in", "zu", "auf"}
    toks = ['"' + w.replace('"', "") + '"' for w in words if w.lower() not in stop]
    return " OR ".join(toks)


def _fts_exakt(q):
    """Wörtliche Suche: alle Wörter als zusammenhängende Phrase. Trennzeichen zählen nicht («756.1234.56» = «756 1234 56»);
    Nummern zusätzlich zusammengeschrieben («CH93 0076» findet auch «CH930076»)."""
    toks = re.findall(r"[^\W_]+", q, re.UNICODE)
    if not toks:
        return ""
    teile = ['"' + " ".join(toks) + '"']
    if len(toks) > 1 and any(c.isdigit() for c in "".join(toks)):
        teile.append('"' + "".join(toks) + '"')
    return " OR ".join(teile)


def _kompakt(q):
    return re.sub(r"[\W_]+", "", q, flags=re.UNICODE).lower()


def _kompakt_treffer(db, q, k):
    """Rückfall der wörtlichen Suche für Nummern, die im Dokument anders getrennt stehen als in der Frage (Frage «CH930076»,
    Dokument «CH93 0076»): Abschnitte ohne Trennzeichen vergleichen. Liest alle Abschnitte, daher nur für Nummern ab 5 Zeichen
    und nur, wenn die Phrase nichts gefunden hat."""
    kompakt = _kompakt(q)
    if len(kompakt) < 5 or not any(c.isdigit() for c in kompakt):
        return []
    ausdruck = "text"
    for zeichen in ("' '", "'.'", "'-'", "'/'", "char(39)", "char(10)", "char(13)", "char(9)"):
        ausdruck = f"replace({ausdruck}, {zeichen}, '')"
    return [(r[0], 0) for r in db.execute(f"SELECT id FROM chunks WHERE {ausdruck} LIKE ? LIMIT ?", (f"%{kompakt}%", k))]


def _fenster(text, q, breite=900):
    """Ausschnitt um die erste wörtliche Fundstelle; Trennzeichen zwischen den Zeichen der Nummer sind erlaubt."""
    kompakt = _kompakt(q)[:24]
    m = re.search(r"[\W_]*".join(map(re.escape, kompakt)), text, re.I) if kompakt else None
    if not m or m.start() < breite - 300:
        return text[:breite]
    start = m.start() - 250
    return "…" + text[start:start + breite]


def search(db, query, bereich=None, von=None, bis=None, anzahl=8, pro_dokument=2, exakt=False, info=None):
    """Hybride Suche (Vektor + Stichwort, Reciprocal Rank Fusion). Gibt Dokumente mit passenden Abschnitten zurück.
    exakt=True: nur wörtliche Treffer (Volltext als Phrase, Nummern auch ohne Trennzeichen), ohne Bedeutungssuche und ohne Ollama.
    info (dict, optional) bekommt Zählungen für Hinweise: ohne_datum = passende Dokumente, die von/bis mangels Datum ausschloss."""
    K = 200
    if info is not None:
        info["ohne_datum"] = 0
    vec_rows, fts_rows = [], []
    if not exakt:
        ensure_ollama()
        qv = embed([query])[0]
        vec_rows = db.execute("SELECT rowid, distance FROM vec_chunks WHERE embedding MATCH ? AND k = ? ORDER BY distance",
                              (sqlite_vec.serialize_float32(qv), K)).fetchall()
    fq = _fts_exakt(query) if exakt else _fts_query(query)
    if fq:
        try:
            fts_rows = db.execute("SELECT rowid, bm25(fts_chunks) FROM fts_chunks WHERE fts_chunks MATCH ? ORDER BY bm25(fts_chunks) LIMIT ?",
                                  (fq, K)).fetchall()
        except sqlite3.OperationalError:
            fts_rows = []
    if exakt and not fts_rows:
        fts_rows = _kompakt_treffer(db, query, K)
    score = {}
    for rank, (cid, _) in enumerate(vec_rows):
        score[cid] = score.get(cid, 0) + 1 / (60 + rank)
    for rank, (cid, _) in enumerate(fts_rows):
        score[cid] = score.get(cid, 0) + 1 / (60 + rank)
    if not score:
        return []
    ids = list(score)
    rows = {}
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        # Datum: aus dem Dateinamen, sonst das vom Graph aus dem Inhalt erkannte
        for cid, doc_id, text, path, date, area, digest in db.execute(
                f"SELECT c.id, c.doc_id, c.text, d.path, COALESCE(NULLIF(d.date, ''), (SELECT NULLIF(g.datum, '') FROM g_docs g "
                f"WHERE g.doc_id=d.id), ''), d.area, d.hash FROM chunks c JOIN docs d ON d.id=c.doc_id "
                f"WHERE c.id IN ({','.join('?' * len(part))})", part):
            rows[cid] = (doc_id, text, path, date, area, digest)
    bereich_n = N(bereich).strip("/") if bereich else None
    docs, ohne_datum = {}, set()
    for cid in sorted(score, key=score.get, reverse=True):
        if cid not in rows:
            continue
        doc_id, text, path, date, area, digest = rows[cid]
        if bereich_n and bereich_n.lower() not in path.lower():
            continue
        if (von or bis) and not date:
            ohne_datum.add(digest or doc_id)
            continue
        if (von and date < von) or (bis and date[:len(bis)] > bis):
            continue
        # Identische Dateien (gleicher Hash, z.B. Lohnabrechnung in Employment und Steuern) sind ein Treffer mit allen Pfaden
        d = docs.setdefault(digest or doc_id, {"pfad": path, "datum": date, "score": 0.0, "abschnitte": [], "weitere_pfade": [],
                                               "doc_id": doc_id, "_doc": doc_id})
        if path != d["pfad"]:
            if path not in d["weitere_pfade"]:
                d["weitere_pfade"].append(path)
            if f"/{ARCHIV}/" in d["pfad"] and f"/{ARCHIV}/" not in path:      # Archivkopie nicht als Hauptpfad zeigen
                d["weitere_pfade"].remove(path); d["weitere_pfade"].append(d["pfad"]); d["pfad"] = path; d["doc_id"] = doc_id
            if doc_id != d["_doc"]:
                continue                    # gleiche Abschnitte der Kopie nicht doppelt zeigen
        if len(d["abschnitte"]) < pro_dokument:
            body = text.split("\n", 2)[2] if text.count("\n") >= 2 else text
            d["abschnitte"].append(_fenster(body.strip(), query) if exakt else body.strip()[:900])
            # bester Abschnitt zählt voll, weitere nur als kleiner Bonus (sonst gewinnen lange Dokumente)
            d["score"] += score[cid] if len(d["abschnitte"]) == 1 else 0.1 * score[cid]
    res = sorted(docs.values(), key=lambda d: d["score"], reverse=True)[:anzahl]
    for d in res:
        d["score"] = round(d["score"], 4)
        d.pop("_doc", None)
        if not d["weitere_pfade"]:
            d.pop("weitere_pfade")
    if info is not None:
        info["ohne_datum"] = len(ohne_datum)
    return res


def document_text(db, path, max_chars=20000):
    row = db.execute("SELECT id FROM docs WHERE path=?", (N(path),)).fetchone()
    if not row:
        row = db.execute("SELECT id FROM docs WHERE path LIKE ?", ("%" + N(path),)).fetchone()
    if not row:
        return None
    parts = []
    for (text,) in db.execute("SELECT text FROM chunks WHERE doc_id=? ORDER BY seq", (row[0],)):
        body = text.split("\n", 2)[2] if text.count("\n") >= 2 else text
        parts.append(body)
    # Überlappung nur entfernen, wo sie wirklich da ist (nicht jeder Abschnitt beginnt mit dem Ende des vorigen)
    out = parts[0] if parts else ""
    for prev, p in zip(parts, parts[1:]):
        tail = prev[-OVERLAP:]
        out += p[len(tail):] if p.startswith(tail) else "\n" + p
    return out[:max_chars]


def status(db):
    d = db.execute("SELECT COUNT(*), COALESCE(SUM(n_chunks),0), COALESCE(SUM(text_len=0),0), MAX(indexed_at) FROM docs").fetchone()
    return {"dokumente": d[0], "abschnitte": d[1], "ohne_text": d[2], "zuletzt_indexiert": d[3], "index_datei": DB_PATH}
