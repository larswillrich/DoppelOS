"""Wissenspakete (pakete/): Fachwissen als Daten statt im Code. Nur Standardbibliothek.

    pakete/themen/<id>.json   ein Lebensbereich: {bereich, reihenfolge, unter: [...], vertraege?: {dauer: [unter | "*"], einmalig: [...]},
                              nie_ehemalig?: true}. Die Reihenfolge ist die der Kategorien im Graph und im Leitstand.
    pakete/ablage/vorlage.json  vorgeschlagene Unterordner je Bereich der Ablage (Einrichtung).
    pakete/laender/<land>.json  ein Land: {land, name: {de, en}, erkennen: [Wörter im Wohnort], waehrung, zeitzone, zahlenformat,
                              begriffe: {je_person, dauer, dauer_stark: [Regex-Teile]}}. Das eingestellte Land (Einstellung region)
                              gibt Währung, Zeitzone und Zahlenformat vor; seine Begriffe und die der weiteren Länder nutzt der Graph.

Ein weiterer Ordner (Einstellung DOPPELOS_PAKETE, z.B. eigene Themen) wird nach pakete/ gelesen; ein Thema mit gleichem «bereich»
ersetzt das mitgelieferte. Die Pakete gelten unabhängig davon, welche Module an sind: Der Graph ordnet alles in dieselben Bereiche.
"""
import functools, json, os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDNER = [os.path.join(REPO, "pakete")] + [p for p in os.environ.get("DOPPELOS_PAKETE", "").split(os.pathsep) if p]


def _json(pfad):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


@functools.lru_cache(maxsize=None)
def themen():
    """[{bereich, reihenfolge, unter, vertraege, nie_ehemalig}], sortiert nach reihenfolge."""
    nach = {}
    for o in ORDNER:
        t = os.path.join(o, "themen")
        for n in sorted(os.listdir(t)) if os.path.isdir(t) else []:
            if n.endswith(".json"):
                p = _json(os.path.join(t, n))
                nach[p["bereich"]] = p
    return sorted(nach.values(), key=lambda p: (p.get("reihenfolge", 500), p["bereich"]))


def ordnung():
    """{bereich: [unter, …]} in der festen Reihenfolge (kategorien.ORDNUNG)."""
    return {p["bereich"]: list(p["unter"]) for p in themen()}


def vertragsbereiche(art):
    """art «dauer» oder «einmalig»: {(bereich, unter)}; «*» steht für alle Unterkategorien des Bereichs."""
    aus = set()
    for p in themen():
        for u in p.get("vertraege", {}).get(art, []):
            aus |= {(p["bereich"], x) for x in p["unter"]} if u == "*" else {(p["bereich"], u)}
    return aus


def ganze_bereiche(art):
    """Bereiche, die für art («dauer», «einmalig») ganz gelten («*»)."""
    return {p["bereich"] for p in themen() if "*" in p.get("vertraege", {}).get(art, [])}


def nie_ehemalig():
    """Bereiche, in denen «lange nichts gehört» nicht «ehemalig» heisst (Behörden, Steuern)."""
    return {p["bereich"] for p in themen() if p.get("nie_ehemalig")}


@functools.lru_cache(maxsize=None)
def ablage_vorlage():
    """{bereich der Ablage: [Unterordner, …]} für die Einrichtung."""
    for o in reversed(ORDNER):
        p = os.path.join(o, "ablage", "vorlage.json")
        if os.path.isfile(p):
            return _json(p)["bereiche"]
    return {}


if __name__ == "__main__":
    for p in themen():
        print(f"{p['reihenfolge']:>4}  {p['bereich']}: {', '.join(p['unter'])}")


@functools.lru_cache(maxsize=None)
def laender():
    """{land: paket} aus pakete/laender/, z.B. {"ch": {...}, "de": {...}}."""
    aus = {}
    for o in ORDNER:
        t = os.path.join(o, "laender")
        for n in sorted(os.listdir(t)) if os.path.isdir(t) else []:
            if n.endswith(".json"):
                p = _json(os.path.join(t, n))
                aus[p["land"]] = p
    return aus


def land_aus_ort(ort):
    """Land, dessen Name im Wohnort steht («Bern, Schweiz» → «ch»), sonst ""."""
    o = (ort or "").lower()
    return next((k for k, p in laender().items() if any(w in o for w in p.get("erkennen", []))), "")


def begriffe(art, laender_ids=None):
    """Regex-Teile der Länder für art («je_person», «dauer», «dauer_stark»), als «a|b|…» (leer: "").
    Ohne laender_ids gelten das eingestellte Land und die weiteren (Einstellung region)."""
    if laender_ids is None:
        import einstellungen as E
        r = E.region()
        laender_ids = [r["land"]] + r["weitere"]
    teile = []
    for k in laender_ids:
        for t in laender().get(k, {}).get("begriffe", {}).get(art, []):
            if t not in teile:
                teile.append(t)
    return "|".join(teile)
