"""Ablagelauf für die Website: Stand mit Fortschritt und Restzeit, und Start, wenn neue Dateien warten.

Beim Öffnen einer Seite fragt der Leitstand pruefen(): Liegt in den Abholordnern oder Eingängen etwas Neues, legt es die Datei
ablage_anfrage neben die Statusdatei. Die Menüleisten-App (menueleiste/DoppelOS.swift) sieht sie innert einer Sekunde und startet den
Lauf; nur sie startet, damit nie zwei Läufe zugleich laufen und macOS die Ordnerrechte nur einer App geben muss.
Was ein so gestarteter Lauf liegen lässt (z.B. unlesbar), löst keinen weiteren aus: ablage_gesehen.json merkt sich Name und Grösse.
"""
import json, os, re, statistics, sys, threading, time

from pfade import DRIVE, E, EINGAENGE, EINGANG, EINSTELLUNGEN, REPO, SYSTEM

sys.path.insert(0, os.path.join(REPO, "scan_sortierer"))
import ordner_holen as O  # noqa: E402

STATUS = os.environ.get("ABLAGE_STATUS") or os.path.expanduser("~/.local/share/wissen/ablage_status.json")
ANFRAGE = os.path.join(os.path.dirname(STATUS), "ablage_anfrage")
GESEHEN = os.path.join(os.path.dirname(STATUS), "ablage_gesehen.json")
PROTOKOLL = os.path.join(SYSTEM, "Scan-Sortierer", "laufprotokoll.log")
SCHRITTE = ("Mails & Finanzen abrufen", "Dateien einsortieren", "Wissensdatenbank", "Graph & Analyse")
UEBLICH = (15, 30, 30, 150)      # Sekunden je Schritt, solange es noch kein Protokoll gibt
WARTEN = 20                      # so lange darf die Menüleisten-App bis zum Start brauchen
NOCHMAL = 1800                   # nach einem abgebrochenen Lauf (z.B. Claude-Limit) frühestens dann wieder
_sperre = threading.Lock()


def _json(pfad):
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _schreiben(pfad, d):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(pfad + ".tmp", pfad)


def _lebt(pid):
    try:
        os.kill(int(pid), 0)
        return int(pid) > 0
    except PermissionError:
        return True
    except (OSError, TypeError, ValueError):
        return False


def sekunden(text):
    """«42 s», «4 min 12 s», «1 h 03 min» → Sekunden."""
    return sum(int(n) * {"h": 3600, "min": 60, "s": 1}[e] for n, e in re.findall(r"(\d+) (h|min|s)\b", text))


def uebliche_dauer(protokoll=None):
    """Median der letzten acht gelungenen Läufe je Schritt, in denen es etwas zu tun gab."""
    je = {n: [] for n in range(1, 5)}
    try:
        with open(protokoll or PROTOKOLL, "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 60000))
            for z in f.read().decode("utf-8", "ignore").splitlines():
                m = re.search(r"✔ Schritt ([1-4])/4 .* · ([^·]+)$", z)
                if m and sekunden(m.group(2)) > 5:          # darunter gab es nichts zu tun
                    je[int(m.group(1))].append(sekunden(m.group(2)))
    except OSError:
        pass
    return [max(3, statistics.median(je[n][-8:])) if je[n] else UEBLICH[n - 1] for n in range(1, 5)]


def fortschritt(schritte, dauer, jetzt):
    """(Anteil 0–1, geschätzte Restsekunden). Im laufenden Schritt zählt die Zeit; wird er länger als üblich, kriecht der Balken weiter."""
    fertig = rest = 0.0
    for s, d in zip(schritte, dauer):
        if s["status"] == "laeuft":
            x = max(0.0, jetzt - s["t0"]) / d
            s["anteil"] = x * 0.8 if x < 1 else 1 - 0.2 / (1 + (x - 1) * 1.5)
            fertig += d * s["anteil"]
            rest += max(d * (1 - x), d * 0.15)
        elif s["status"] == "offen":
            rest += d
        else:
            s["anteil"] = 1.0
            fertig += d
    return min(0.99, fertig / sum(dauer)), round(rest)


def stand():
    d, jetzt, merker = _json(STATUS), time.time(), _json(GESEHEN)
    laeuft = bool(d) and not d.get("ende") and _lebt(d.get("pid"))
    wartet = fehlt = False
    if not laeuft:
        try:
            alter = jetzt - os.stat(ANFRAGE).st_mtime
            wartet, fehlt = alter < WARTEN, alter >= WARTEN
        except OSError:
            pass
    if fehlt:                    # Menüleisten-App läuft nicht: Anfrage zurücknehmen, beim nächsten Öffnen neu versuchen
        for p in (ANFRAGE, GESEHEN):
            try:
                os.remove(p)
            except OSError:
                pass
    dauer = uebliche_dauer()
    schritte = []
    for n, titel in enumerate(SCHRITTE, 1):
        s = {} if wartet else (d.get("schritte") or {}).get(str(n), {})
        status = s.get("status", "offen")
        if status == "laeuft" and not laeuft:
            status = "abbruch"
        schritte.append({"titel": titel, "status": status, "text": "" if s.get("text") == "fertig" else s.get("text", ""),
                         "dauer": s.get("dauer", ""), "t0": s.get("t0", jetzt), "anteil": 0.0, "gewicht": dauer[n - 1]})
    anteil, rest = fortschritt(schritte, dauer, jetzt)
    for s in schritte:
        s["seit"] = round(jetzt - s.pop("t0")) if s["status"] == "laeuft" else 0
    b = d.get("balken") if laeuft else None
    start = d.get("start") or 0
    return {"laeuft": laeuft, "wartet": wartet, "app_fehlt": fehlt, "start": start, "ende": d.get("ende") or 0,
            "schritte": schritte, "anteil": anteil if laeuft else 0, "rest": rest,
            "balken": {"done": b.get("done", 0), "gesamt": b.get("gesamt", 0), "info": b.get("info", "")} if b else None,
            "meldung": "" if laeuft or wartet else d.get("meldung", ""), "offen": [] if laeuft or wartet else d.get("offen", []),
            "dateien": merker.get("dateien", []) if wartet or abs(start - merker.get("am", 0)) < 60 else []}


def neue():
    """(wartende Dateien {Schlüssel: Name}, Zahl der eben erst angekommenen). Schlüssel = Name und Grösse: bleibt gleich, wenn der Lauf verschiebt."""
    da, jung = {}, 0

    def dazu(p):
        nonlocal jung
        try:
            st = os.stat(p)
        except OSError:
            return
        if time.time() - st.st_mtime < O.MIN_ALTER:
            jung += 1
        else:
            da[f"{os.path.basename(p)}|{st.st_size}"] = os.path.basename(p)

    for q in (E.voll(x["ordner"]) for x in EINSTELLUNGEN["abholen"] if x["an"]):
        for p, grund in O.kandidaten(q):
            if grund in (None, O.HEALTH_GRUND, O.ZU_JUNG):
                dazu(p)
    for ordner, tief in [(EINGANG, True), *((o, False) for o in EINGAENGE)]:
        for dp, dn, fn in os.walk(os.path.join(DRIVE, ordner)):
            dn[:] = [x for x in dn if not x.startswith(".")] if tief else []
            for f in fn:
                if f not in O.SYSTEM_DATEIEN and not f.startswith((".", "~$")):
                    dazu(os.path.join(dp, f))
    return da, jung


def pruefen():
    """Lauf anfordern, wenn etwas Neues wartet. Antwort: Stand, dazu «jung» = Zahl der Dateien, die noch keine Minute da sind."""
    with _sperre:
        s = stand()
        if s["laeuft"] or s["wartet"] or s["app_fehlt"] or not EINSTELLUNGEN["eingerichtet"]:
            return {**s, "jung": 0}
        da, jung = neue()
        gesehen = set(_json(GESEHEN).get("schluessel", [])) & set(da)
        if s["meldung"].startswith("Abgebrochen:") and time.time() - s["ende"] > NOCHMAL:
            gesehen = set()
        frisch = [n for k, n in da.items() if k not in gesehen]
        if not frisch:
            return {**s, "jung": jung}
        _schreiben(GESEHEN, {"am": time.time(), "schluessel": sorted(da), "dateien": sorted(frisch)[:50]})
        with open(ANFRAGE, "w", encoding="utf-8") as f:
            f.write("leitstand")
        return {**stand(), "jung": jung}
