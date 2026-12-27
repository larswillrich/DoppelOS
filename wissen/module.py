"""Modulverzeichnis: welche Module es gibt, welche eingeschaltet sind und was sie zum Kern beitragen.

Ein Modul ist ein Ordner module/<id>/ mit einer Beschreibung modul.json. Der Kern (Ablage, Suche, Graph, Fristen, Ziele, To-dos,
Leitstand, Menüleiste, Sicherung) fragt nur dieses Verzeichnis, nie ein bestimmtes Modul. Module kennen nur den Kern, nie einander;
was ein Modul einem anderen anbietet (z.B. Finanzen den Lohnverlauf für Karriere), geht über angebot().

modul.json (Pfade relativ zum Modulordner, alles ausser id und name freiwillig):
    id, name, name_en, beschreibung        Kennung = Ordnername; Anzeige in Einstellungen und Menüleiste
    standard                               an oder aus auf einer neuen Installation
    reihenfolge                            Position in Navigation und Listen (klein zuerst)
    braucht, optional                      andere Module: ohne «braucht» bleibt es aus, «optional» nutzt es, wenn vorhanden
    python                                 Ordner für den Python-Pfad (Standard: der Modulordner und anschluesse/)
    haken                                  Python-Datei mit Beiträgen zum Kern (siehe HAKEN)
    einstellungen                          eigene Vorgaben, gespeichert unter einstellungen["modul"][id]
    felder                                 Felder dafür auf #/einstellungen: [{schluessel, titel, hilfe, platzhalter, art}]
    mcp                                    [{name, skript, python ("kern" oder Pfad), zweck}]
    dienste                                [{name, ordner, befehl, pruefen (URL), venv (Ordner mit pyproject.toml),
                                           nur_eigene (Neustart nur, wenn sich Dateien dieses Moduls ändern)}]
    leitstand                              {seiten: [{route, titel, ikon, beschreibung, skript}], css: […], sprache_en: Datei}
    menueleiste                            {titel, titel_en, symbol (SF Symbol), ziel ("#/…"), hilfe, hilfe_en}
    ablauf                                 {abruf: Skript}: läuft im ersten Schritt des Ablagelaufs neben dem Mail-Abruf;
                                           {nachlauf: Befehl}: läuft im letzten Schritt nach der Analyse (neu Abgelegtes übernehmen)
    sicherung                              {name, wenn (Datei), befehl}: nächtliche Sicherung, nur wenn «wenn» existiert
    eigene_dateien                         kleine lokale Regeln, die die Sicherung nach _System/Einstellungen/ kopiert
    tests                                  Ordner mit unittest-Tests (laufen mit tests/ zusammen)

Nur Standardbibliothek, läuft auch mit dem Python 3.9 von macOS (die Shell-Starter lesen es über pfade.py).
    python3 wissen/module.py                  eingeschaltete Module
    python3 wissen/module.py abruf|nachlauf|sicherung  Befehle für Ablage-Komplett.command bzw. sicherung.sh (eine Zeile je Befehl, JSON)
"""
import importlib.util, json, os, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDNER = os.environ.get("DOPPELOS_MODULE") or os.path.join(REPO, "module")
KERN_PYTHON = os.path.expanduser("~/.local/share/wissen/venv/bin/python")
KERN_VERSION = 1
# Funktionen, die eine haken-Datei anbieten kann (alle freiwillig):
HAKEN = {
    "wissen_tools": "wissen_tools(mcp, db): Tools im MCP-Server «wissen» anmelden",
    "einstieg": "einstieg(): {Fragetyp: Tool} für datenmodell()",
    "datenmodell": "datenmodell(db): Zusatz für datenmodell()",
    "anreichern": "anreichern(db, detail): Graph-Eintrag ergänzen (entitaet, entitaet_id)",
    "status_text": "status_text(db): Abschnitt für ziele_und_status()",
    "api": "api(was, q, db): Antwort auf GET /api/<id>/<was> im Leitstand (db nur lesend; None = unbekannt)",
    "api_post": "api_post(was, daten): Antwort auf POST /api/<id>/<was>",
    "datei": "datei(q): Pfad einer lokalen Datei für GET /modul-datei/<id>",
    "programme": "programme(e): [(name, zweck, ok, hilfe)] für «Dieser Computer»",
    "anlegen": "anlegen(e): bei «Fehlendes anlegen» – Liste neuer Dateien",
    "angebote": "ANGEBOTE = {name: funktion}: Leistungen für andere Module, siehe angebot()",
}
_cache = {}


class Fehler(ValueError):
    pass


class Modul:
    def __init__(self, ordner, m):
        self.ordner, self.m, self.id = ordner, m, m["id"]

    def __repr__(self):
        return f"<Modul {self.id}>"

    def pfad(self, rel):
        return os.path.join(self.ordner, rel)

    def __getattr__(self, k):
        if k.startswith("_"):
            raise AttributeError(k)
        return self.m.get(k, {"standard": False, "reihenfolge": 50, "braucht": [], "optional": [], "einstellungen": {}, "felder": [],
                              "mcp": [], "dienste": [], "leitstand": {}, "menueleiste": None, "ablauf": {}, "sicherung": None,
                              "eigene_dateien": [], "beschreibung": "", "haken": None, "tests": None}.get(k))

    @property
    def python(self):
        rel = self.m.get("python") or [".", "anschluesse"]
        return [p for p in (os.path.normpath(self.pfad(r)) for r in rel) if os.path.isdir(p)]

    def befehl(self, teile):
        """Platzhalter: {kern_python}, {modul}, {repo}, {venv} (Python der eigenen Umgebung, siehe dienste.venv)."""
        venv = next((self.pfad(d["venv"]) for d in self.dienste if d.get("venv")), self.ordner)
        werte = {"kern_python": KERN_PYTHON, "modul": self.ordner, "repo": REPO, "venv": os.path.join(venv, ".venv/bin/python")}
        return [t.format(**werte) for t in teile]

    def mcp_python(self, eintrag):
        p = eintrag.get("python") or "kern"
        return KERN_PYTHON if p == "kern" else self.pfad(p)


def _lesen(ordner):
    datei = os.path.join(ordner, "modul.json")
    try:
        with open(datei, encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError) as x:
        raise Fehler(f"Modul nicht lesbar: {datei} ({x})") from None
    if not isinstance(m, dict) or m.get("id") != os.path.basename(ordner) or not m.get("name"):
        raise Fehler(f"{datei}: id muss dem Ordnernamen entsprechen, name fehlt")
    return Modul(ordner, m)


def alle():
    """Alle Module im Repository, nach reihenfolge."""
    if ORDNER not in _cache:
        try:
            namen = sorted(os.listdir(ORDNER))
        except FileNotFoundError:
            namen = []
        liste = [_lesen(os.path.join(ORDNER, n)) for n in namen if os.path.isfile(os.path.join(ORDNER, n, "modul.json"))]
        _cache[ORDNER] = sorted(liste, key=lambda x: (x.reihenfolge, x.id))
    return _cache[ORDNER]


def nach_id():
    return {m.id: m for m in alle()}


def standard():
    """Schalter auf einer neuen Installation: {id: an}."""
    return {m.id: bool(m.standard) for m in alle()}


def _einstellungen(e):
    if e is None:
        import einstellungen as E
        e = E.laden()
    return e


def aktiv(e=None):
    """Eingeschaltete Module, deren «braucht» erfüllt ist."""
    schalter = _einstellungen(e).get("module") or {}
    an = {m.id for m in alle() if schalter.get(m.id, m.standard)}
    while True:         # ein Modul ohne seine Voraussetzung fällt weg, auch über mehrere Stufen
        weg = {m.id for m in alle() if m.id in an and not set(m.braucht) <= an}
        if not weg:
            return [m for m in alle() if m.id in an]
        an -= weg


def ist_an(modul_id, e=None):
    return any(m.id == modul_id for m in aktiv(e))


def einhaengen(e=None, alle_module=False):
    """Python-Ordner der Module hinter den Kern in sys.path; so finden Kern und Module ihre Dateien mit einem einfachen import."""
    for m in alle() if alle_module else aktiv(e):
        for p in m.python:
            if p not in sys.path:
                sys.path.append(p)


def _laden(m):
    schluessel = ("haken", m.id)
    if schluessel not in _cache:
        if not m.haken:
            _cache[schluessel] = None
        else:
            einhaengen(alle_module=True)
            spec = importlib.util.spec_from_file_location(f"doppelos_modul_{m.id}", m.pfad(m.haken))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _cache[schluessel] = mod
    return _cache[schluessel]


def haken(name, e=None):
    """[(Modul, Funktion)] aller eingeschalteten Module, die diesen Haken anbieten."""
    aus = []
    for m in aktiv(e):
        mod = _laden(m)
        f = getattr(mod, name, None) if mod else None
        if f is not None:
            aus.append((m, f))
    return aus


def angebot(name, e=None):
    """Eine Leistung, die ein eingeschaltetes Modul anbietet (ANGEBOTE in seiner haken-Datei), sonst None."""
    for _, a in haken("ANGEBOTE", e):
        if name in a:
            return a[name]
    return None


# ---------------------------------------------------------------- Abgeleitetes für Dienste, Website und Menüleiste
def mcp_server(e=None, alle_module=False):
    """{name: (python, skript, zweck, modul)} der Module."""
    return {s["name"]: (m.mcp_python(s), m.pfad(s["skript"]), s.get("zweck", ""), m.id)
            for m in (alle() if alle_module else aktiv(e)) for s in m.mcp}


def dienste(e=None):
    """[{name, modul, ordner, befehl, pruefen, nur_eigene, venv}] der eingeschalteten Module."""
    return [{"name": d["name"], "modul": m.id, "ordner": m.pfad(d.get("ordner", ".")), "befehl": m.befehl(d["befehl"]),
             "pruefen": d.get("pruefen"), "nur_eigene": bool(d.get("nur_eigene")), "venv": m.pfad(d["venv"]) if d.get("venv") else None}
            for m in aktiv(e) for d in m.dienste]


def leitstand(e=None):
    """Für die Website: Seiten, Stylesheets und Unternavigation der eingeschalteten Module."""
    aus = []
    for m in aktiv(e):
        l = m.leitstand or {}
        aus.append({"id": m.id, "name": m.name, "seiten": [{**s, "skript": f"/modul/{m.id}/{s['skript']}"} for s in l.get("seiten", [])],
                    "css": [f"/modul/{m.id}/{c}" for c in l.get("css", [])], "felder": m.felder, "beschreibung": m.beschreibung})
    return aus


def menueleiste(e=None):
    """Knöpfe der Menüleisten-App ({titel, titel_en, symbol, ziel, hilfe, hilfe_en})."""
    return [{**m.menueleiste, "id": m.id} for m in aktiv(e) if m.menueleiste]


def befehle(art, e=None):
    """Befehle für die Shell: abruf (Ablagelauf, Schritt 1), nachlauf (Ablagelauf, Schritt 4) oder sicherung (nächtlich)."""
    aus = []
    for m in aktiv(e):
        if art == "abruf" and m.ablauf.get("abruf"):
            aus.append({"modul": m.id, "name": m.name, "ordner": m.ordner, "befehl": [m.pfad(m.ablauf["abruf"])]})
        if art == "nachlauf" and m.ablauf.get("nachlauf"):
            b = m.ablauf["nachlauf"]
            aus.append({"modul": m.id, "name": m.name, "ordner": m.ordner, "befehl": m.befehl(b) if isinstance(b, list) else [m.pfad(b)]})
        if art == "sicherung" and m.sicherung:
            s = m.sicherung
            aus.append({"modul": m.id, "name": s.get("name", m.name), "ordner": m.ordner, "befehl": m.befehl(s["befehl"]),
                        "wenn": os.path.expanduser(s.get("wenn", ""))})
    return aus


def eigene_dateien(e=None):
    return [os.path.expanduser(p) for m in aktiv(e) for p in m.eigene_dateien]


def tests():
    """Test-Ordner aller Module (auch ausgeschalteter: getestet wird der ganze Code)."""
    return [m.pfad(m.tests) for m in alle() if m.tests and os.path.isdir(m.pfad(m.tests))]


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    art = sys.argv[1] if len(sys.argv) > 1 else "liste"
    if art in ("abruf", "nachlauf", "sicherung"):
        for b in befehle(art):
            print(json.dumps(b, ensure_ascii=False))
    elif art == "eigene_dateien":
        print("\n".join(eigene_dateien()))
    else:
        print(" ".join(m.id for m in aktiv()))
