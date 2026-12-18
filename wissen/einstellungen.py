"""Einstellungen dieser Installation: wer DoppelOS benutzt, wo die Ablage liegt und welche Ordner abgeholt werden.

Datei: ~/.local/share/doppelos/einstellungen.json (lokal, nicht im Repository; überschreibbar mit DOPPELOS_EINSTELLUNGEN, z.B. für Tests),
daneben das Profilbild. Gepflegt wird sie im Leitstand unter #/einstellungen. Im Code stehen nur neutrale Vorgaben; alles, was einen
Menschen oder seine Ordner betrifft, gehört hierher. Nur Standardbibliothek: Auch die Shell-Starter lesen die Datei (pfade.py).

Module, die Werte beim Import übernehmen (Pfade, Name, Regeln), gelten bis zum Neustart. stand() ändert sich genau dann, wenn so ein
Neustart nötig ist; der Dienst ablageupdate (menueleiste/dienste.py) achtet darauf.
"""
import copy, hashlib, json, os, re, sys, threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import module as M  # noqa: E402  (Modulverzeichnis, ebenfalls nur Standardbibliothek)

DATEI = os.path.expanduser(os.environ.get("DOPPELOS_EINSTELLUNGEN") or "~/.local/share/doppelos/einstellungen.json")
BILD = os.path.join(os.path.dirname(DATEI), "profilbild.jpg")

STANDARD = {
    "version": 1,
    "app": {
        "name": "DoppelOS",                    # so heisst die App in Menüleiste und Website, z.B. «NoraOS»
        "kennung": "local.doppelos",           # Vorsatz der Dienste und der App bei macOS. Ändern heisst: alte Dienste abmelden, Rechte neu erteilen
    },
    "module": M.standard(),                    # {id: an} aus module/*/modul.json; aus: Seite, Knopf, Dienst und MCP-Server fehlen, Daten bleiben
    "modul": {m.id: copy.deepcopy(m.einstellungen) for m in M.alle() if m.einstellungen},   # eigene Einstellungen der Module
    "eingerichtet": False,                     # False: Leitstand und Menüleiste führen zur Einrichtung
    "sprache": "",                             # "de" oder "en"; leer: noch nicht gewählt, es gilt die Wahl im Browser, sonst Deutsch
    "region": {                                # Land aus pakete/laender/; leere Felder nimmt das Länderpaket
        "land": "",                            # z.B. "ch"; leer: aus dem Wohnort (profil.ort), sonst keins
        "weitere": [],                         # weitere Länder, aus denen Dokumente kommen (ihre Begriffe nutzt der Graph mit)
        "waehrung": "",                        # Basiswährung der Finanzen, z.B. CHF
        "zeitzone": "",                        # z.B. Europe/Zurich (Kalender, Gerätedaten)
        "zahlenformat": "",                    # z.B. de-CH: 10'000.50
    },
    "profil": {
        "name": "",                            # voller Name, so heisst die Hauptperson im Graph
        "rufname": "",
        "ort": "",                             # z.B. «Bern, Schweiz», hilft den Modellen beim Einordnen
        "adresse": [],                         # Strasse und PLZ Ort: steht auf jedem Brief und hilft beim Einsortieren nicht
        "haushalt": [],                        # volle Namen der engsten Familie, deren Fristen mitzählen
    },
    "ablage": {
        "ordner": "~/DoppelOS-Ablage",           # Wurzel der Dokumente, gern in einem Cloud-Ordner
        "bereiche": ["personal", "career"],    # oberste Ordner, in die einsortiert wird; der erste nimmt auf, was sonst nirgends passt
        "eingang": "Input",                    # beliebige Dateien in beliebigen Unterordnern
        "eingaenge": ["ScannerPro", "scanned"],   # weitere Eingänge, nur oberste Ebene
        "mails": "scanned",                    # hierhin legt der Mail-Abruf ab (einer der Eingänge)
        "kein_ziel": [],                       # Pfadteile von Ordnern, die nie Ziel sind
        "regale": [],                          # Bibliothek: [{"titel", "ordner": […]}]; leer = ein Regal je Bereich
    },
    "abholen": [{"ordner": "~/Downloads", "an": True}],   # Ordner ausserhalb der Ablage, die jeder Lauf leert (nach eingang)
    "schritte": {"mails": False, "finanzen": False},       # beides braucht zuerst einen Zugang
    "mails": {
        "tage": 30,
        "nachholen_ab": "2019-01-01",
        "nie_von": [],                         # Absender: Domain, oder Name ohne Endung (gilt für .ch, .de, .com, .net)
        "immer": [],                           # Wörter in Betreff, Absender oder Text: ohne Prüfung behalten
        "regeln": "",                          # eigene Anweisungen für die Relevanzprüfung
        "regeln_nachholen": "",                # dasselbe für den strengen Rückstand
    },
    "modelle": {"mails": "codex", "ablage": "haiku"},
    "daten": {"wissen": "~/.local/share/wissen"},          # Ordner von index.sqlite, immer lokal
    "regeln": {
        "nur_anfang": [],                      # Ordner, von denen der Graph nur den Anfang liest (Fachbücher, Studium)
        "projektarbeit": [],                   # Ordner mit Arbeit für den Arbeitgeber: ergibt keine eigenen Fristen
        "fristen_ausblenden": [],              # Wörter oder Pfadteile, deren Fristen nicht interessieren
        "gruppen_stopp": [],                   # Wörter, die keine Firmengruppe begründen (gruppen.py), nur in der Datei
    },
}
WAHL = {("sprache",): ("", "de", "en"), ("modelle", "mails"): ("codex", "claude"), ("modelle", "ablage"): ("haiku", "sonnet")}
NEUSTART = ("app", "module", "modul", "profil", "ablage", "daten", "regeln")         # werden beim Import übernommen
CLOUD = re.compile(r"/Library/(CloudStorage|Mobile Documents)/|/(Dropbox|OneDrive|Google Drive|iCloud Drive)(/|$)", re.I)
_sperre = threading.Lock()


class Datenfehler(ValueError):
    pass


def _mischen(basis, neu):
    """Werte aus neu in basis übernehmen; Unbekanntes und Werte vom falschen Typ fallen weg (z.B. nach einem Versionswechsel)."""
    for k, v in (neu or {}).items():
        if k not in basis:
            continue
        if isinstance(basis[k], dict):
            if isinstance(v, dict):
                _mischen(basis[k], v)
        elif type(v) is type(basis[k]):
            basis[k] = copy.deepcopy(v)
    return basis


def laden():
    """Vorgaben, ergänzt um die gespeicherten Werte. Eine fehlende Datei ist der Normalfall auf einem neuen Computer; eine
    unlesbare dagegen ein Fehler: Mit den Vorgaben weiterzulaufen hiesse, in fremde Ordner zu schreiben."""
    e = copy.deepcopy(STANDARD)
    try:
        with open(DATEI, encoding="utf-8") as f:
            gespeichert = json.load(f)
    except FileNotFoundError:
        return e
    except ValueError as x:
        raise Datenfehler(f"Einstellungen unlesbar ({DATEI}): {x}") from None
    return _mischen(e, _alt_uebernehmen(gespeichert))


def _alt_uebernehmen(g):
    """Einstellungen aus der Zeit vor den Modulordnern: Schalter «tesla» heisst jetzt «mobilitaet», tesla_domain gehört zum Modul."""
    if not isinstance(g, dict):
        return g
    m = g.get("module")
    if isinstance(m, dict) and "tesla" in m and "mobilitaet" not in m:
        m["mobilitaet"] = m.pop("tesla")
    if isinstance(g.get("tesla_domain"), str):
        ziel, alt = g.setdefault("modul", {}).setdefault("mobilitaet", {}), g.pop("tesla_domain")
        if not ziel.get("tesla_domain"):
            ziel["tesla_domain"] = alt
    return g


def voll(pfad):
    return os.path.abspath(os.path.expanduser(pfad))


def kurz(pfad):
    """Pfad mit ~ statt des Benutzerordners, so bleibt die Datei auf einen anderen Mac übertragbar."""
    heim = os.path.expanduser("~")
    return "~" + pfad[len(heim):] if pfad == heim or pfad.startswith(heim + os.sep) else pfad


def _liegt_in(pfad, ordner):
    a, b = os.path.realpath(voll(pfad)), os.path.realpath(voll(ordner))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def _zeilen(werte, feld):
    if not all(isinstance(x, str) for x in werte):
        raise Datenfehler(f"{feld}: nur Text erlaubt")
    return list(dict.fromkeys(x.strip() for x in werte if x.strip()))


def _ordnername(x, feld):
    """Ein Ordner direkt in der Ablage."""
    if not x or "/" in x or x.startswith((".", "~")) or x == "_System":
        raise Datenfehler(f"{feld}: «{x}» ist kein gültiger Ordnername (nur oberste Ebene der Ablage)")
    return x


def pruefen(e):
    """Bereinigte Einstellungen oder Datenfehler mit einem Satz, den die Oberfläche zeigt."""
    e = _mischen(copy.deepcopy(STANDARD), _alt_uebernehmen(copy.deepcopy(e)))
    for weg, erlaubt in WAHL.items():
        wert = e
        for k in weg:
            wert = wert[k]
        if wert not in erlaubt:
            raise Datenfehler(f"{'.'.join(weg)}: erlaubt sind {', '.join(erlaubt)}")
    e["app"]["name"] = re.sub(r"\s+", " ", e["app"]["name"]).strip() or STANDARD["app"]["name"]
    if not re.fullmatch(r"[^\W_][\w -]{0,23}", e["app"]["name"]):       # wird Dateiname und steht in HTML, JavaScript und plist
        raise Datenfehler("Name der App: höchstens 24 Buchstaben, Ziffern, Leerzeichen oder Bindestriche")
    if not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", e["app"]["kennung"]):
        raise Datenfehler("app.kennung: zwei oder mehr Teile aus Buchstaben und Ziffern, mit Punkten getrennt")
    p, a, m = e["profil"], e["ablage"], e["mails"]
    for k in ("name", "rufname", "ort"):
        p[k] = re.sub(r"\s+", " ", p[k]).strip()[:120]
    if e["eingerichtet"] and not p["name"]:
        raise Datenfehler("Bitte deinen Namen angeben")
    p["rufname"] = p["rufname"] or re.split(r"[\s-]", p["name"])[0]
    for k in ("adresse", "haushalt"):
        p[k] = _zeilen(p[k], k)

    if not a["ordner"].strip().startswith(("/", "~")):
        raise Datenfehler("Ablageordner: bitte den ganzen Pfad angeben")
    a["ordner"] = kurz(voll(a["ordner"].strip()))
    if voll(a["ordner"]) in ("/", os.path.expanduser("~")):
        raise Datenfehler("Ablageordner: Benutzerordner und Systemwurzel gehen nicht, bitte einen eigenen Ordner wählen")
    a["bereiche"] = [_ordnername(x, "Bereiche") for x in _zeilen(a["bereiche"], "Bereiche")]
    if not a["bereiche"]:
        raise Datenfehler("Bitte mindestens einen Bereich angeben, in den einsortiert wird")
    a["eingang"] = _ordnername(a["eingang"].strip(), "Eingang")
    a["mails"] = _ordnername(a["mails"].strip(), "Ordner für Mails")
    a["eingaenge"] = [_ordnername(x, "Eingänge") for x in _zeilen(a["eingaenge"] + [a["mails"]], "Eingänge") if x != a["eingang"]]
    doppelt = {x.lower() for x in a["bereiche"]} & {x.lower() for x in a["eingaenge"] + [a["eingang"]]}
    if doppelt:
        raise Datenfehler(f"«{', '.join(sorted(doppelt))}» kann nicht zugleich Eingang und Bereich sein")
    a["kein_ziel"] = _zeilen(a["kein_ziel"], "Nie als Ziel")
    a["regale"] = [{"titel": str(r["titel"]).strip(), "ordner": _zeilen(r["ordner"], "Regale")} for r in a["regale"]
                   if isinstance(r, dict) and str(r.get("titel") or "").strip() and isinstance(r.get("ordner"), list)]

    geholt = {}
    for x in e["abholen"]:
        if not isinstance(x, dict) or not isinstance(x.get("ordner"), str) or not x["ordner"].strip():
            continue
        o = x["ordner"].strip()
        if not o.startswith(("/", "~")):
            raise Datenfehler(f"Abholen: bitte den ganzen Pfad angeben («{o}»)")
        o = kurz(voll(o))
        # Der Lauf verschiebt alles aus diesen Ordnern. Breite Ordner wie ~ oder ~/Library würden das System zerlegen.
        if voll(o) in ("/", os.path.expanduser("~")) or not _liegt_in(o, "~") and not voll(o).startswith("/Volumes/") \
                or _liegt_in(o, "~/Library") and not CLOUD.search(voll(o) + "/") or os.path.basename(voll(o)).startswith("."):
            raise Datenfehler(f"Abholen: «{o}» geht nicht. Der Lauf verschiebt alles aus diesem Ordner, wähle einen eigenen Unterordner")
        if _liegt_in(o, a["ordner"]) or _liegt_in(a["ordner"], o):
            raise Datenfehler(f"Abholen: «{o}» überschneidet sich mit der Ablage")
        if _liegt_in(e["daten"]["wissen"], o) or _liegt_in(DATEI, o) or _liegt_in(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), o):
            raise Datenfehler(f"Abholen: In «{o}» liegen Daten oder Programme von {e['app']['name']}")
        geholt[o] = {"ordner": o, "an": x.get("an") is not False}
    e["abholen"] = list(geholt.values())

    if not 1 <= m["tage"] <= 365:
        raise Datenfehler("Mails: Zeitraum zwischen 1 und 365 Tagen")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", m["nachholen_ab"]):
        raise Datenfehler("Mails nachholen ab: Datum als JJJJ-MM-TT")
    m["nie_von"] = [x.lower().lstrip("@") for x in _zeilen(m["nie_von"], "Absender")]
    m["immer"] = _zeilen(m["immer"], "Immer behalten")
    for k in ("regeln", "regeln_nachholen"):
        m[k] = m[k].strip()[:4000]

    r = e["region"]                              # gespeichert wird nur, was gewählt ist; leere Felder füllt region() aus dem Länderpaket
    e["region"] = {"land": str(r["land"] or "").strip().lower(), "weitere": _zeilen(r["weitere"], "Weitere Länder"),
                   **{k: str(r[k] or "").strip() for k in ("waehrung", "zeitzone", "zahlenformat")}}
    e["region"]["waehrung"] = e["region"]["waehrung"].upper()
    region(e)                                    # prüft Land, Währung, Zeitzone und Zahlenformat

    w = e["daten"]["wissen"].strip()
    if not w.startswith(("/", "~")):
        raise Datenfehler("Wissensdatenbank: bitte den ganzen Pfad angeben")
    e["daten"]["wissen"] = kurz(voll(w))
    if _liegt_in(w, a["ordner"]) or CLOUD.search(os.path.realpath(voll(w)) + "/"):
        raise Datenfehler("Wissensdatenbank: nicht in die Ablage oder einen Cloud-Ordner legen, die Synchronisierung kann sie beschädigen")
    for k in e["regeln"]:
        e["regeln"][k] = _zeilen(e["regeln"][k], k)
    for mod in M.alle():                        # Felder der Module: Text bereinigen, Domains ohne https:// und Pfad
        werte = e["modul"].get(mod.id) or {}
        for f in mod.felder:
            k = f["schluessel"]
            if isinstance(werte.get(k), str):
                werte[k] = werte[k].strip()[:400]
                if f.get("art") == "domain":
                    werte[k] = re.sub(r"^https?://|/.*$", "", werte[k].lower())
    return e


def region(e=None):
    """Land, weitere Länder, Währung, Zeitzone und Zahlenformat; was leer ist, kommt aus dem Länderpaket."""
    import pakete
    e = e or laden()
    r = {**STANDARD["region"], **(e.get("region") or {})}
    laender = pakete.laender()
    land = str(r["land"] or "").strip().lower() or pakete.land_aus_ort((e.get("profil") or {}).get("ort"))
    if land and land not in laender:
        raise Datenfehler(f"Land: «{land}» gibt es nicht, vorhanden sind {', '.join(sorted(laender))}")
    p = laender.get(land, {})
    weitere = [x for x in (str(w).strip().lower() for w in r["weitere"] or []) if x in laender and x != land]
    aus = {"land": land, "weitere": weitere,
           "waehrung": (str(r["waehrung"] or "").strip().upper() or p.get("waehrung") or "EUR"),
           "zeitzone": str(r["zeitzone"] or "").strip() or p.get("zeitzone") or "Europe/Berlin",
           "zahlenformat": str(r["zahlenformat"] or "").strip() or p.get("zahlenformat") or "de-DE"}
    if not re.fullmatch(r"[A-Z]{3}", aus["waehrung"]):
        raise Datenfehler("Währung: drei Buchstaben wie CHF oder EUR")
    if not re.fullmatch(r"[a-z]{2,3}(-[A-Z]{2})?", aus["zahlenformat"]):
        raise Datenfehler("Zahlenformat: Sprache und Land wie de-CH oder en-GB")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(aus["zeitzone"])
    except Exception:
        raise Datenfehler(f"Zeitzone «{aus['zeitzone']}» ist unbekannt, z.B. Europe/Zurich")
    return aus


def speichern(e):
    e = pruefen(e)
    with _sperre:
        os.makedirs(os.path.dirname(DATEI), exist_ok=True)
        tmp = DATEI + ".tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(e, f, ensure_ascii=False, indent=1)
        os.replace(tmp, DATEI)
    return e


def stand(e=None):
    """Kennung der Werte, die erst nach einem Neustart der Dienste gelten."""
    e = e or laden()
    return hashlib.sha256(json.dumps({k: e[k] for k in NEUSTART}, sort_keys=True).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- Abgeleitetes für die Module
def namensformen(name):
    """Schreibweisen eines Namens, klein und ohne Bindestriche: «anna-lea muster», «anna muster», «anna l muster», «muster anna» …"""
    teile = [t for t in re.split(r"[\s-]+", name.lower()) if t]
    if len(teile) < 2:
        return teile
    vor, nach = teile[:-1], teile[-1]
    formen = [" ".join(teile), f"{vor[0]} {nach}"]
    if len(vor) > 1:
        formen.append(f"{vor[0]} {vor[1][0]} {nach}")
    return list(dict.fromkeys(formen + [f"{nach} {' '.join(vor)}", f"{nach} {vor[0]}"]))


def muster(begriffe):
    """Regex, der einen der Begriffe findet. Kurze (bis 5 Zeichen) zählen nur als ganzes Wort. Ohne Begriffe trifft er nie."""
    teile = [rf"(?<![^\W\d_]){re.escape(b)}(?![^\W\d_])" if len(b) <= 5 else re.escape(b) for b in begriffe]
    return re.compile("|".join(teile) or r"(?!)", re.I)


def person(e=None):
    """(voller Name, Rufname, Genitiv) der Hauptperson, mit Ersatz, solange nichts eingerichtet ist."""
    p = (e or laden())["profil"]
    ruf = p["rufname"] or p["name"] or "die Hauptperson"
    return p["name"] or "Hauptperson", ruf, ruf + ("’" if ruf[-1] in "sßxz" else "s")


def persoenlich(text, e=None):
    """Feste Texte für Modelle (Tool-Beschreibungen) sind für die erfundene Person «Nora» geschrieben; hier steht der Name aus dem Profil."""
    _, ruf, genitiv = person(e)
    if ruf == "Nora" or not text:
        return text
    return re.sub(r"\bNora\b", lambda _: ruf, re.sub(r"\bNoras\b", lambda _: genitiv, text))


def fuer_profil(mcp):
    """mcp.tool() so ergänzen, dass die Beschreibungen den Namen aus dem Profil tragen."""
    urspruenglich = mcp.tool

    def tool(*a, **k):
        def mit_namen(f):
            f.__doc__ = persoenlich(f.__doc__)
            return urspruenglich(*a, **k)(f)
        return mit_namen
    mcp.tool = tool
    return mcp
