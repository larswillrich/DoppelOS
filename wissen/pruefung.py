"""Extraktion prüfen, bevor sie in den Graph kommt – allgemeine Regeln aus ontologie.yaml, ohne Modell und ohne Datenbank.

Nummern: Welche darf einen Eintrag wiederfinden? `schluessel` sagt
  'stark'    – identifiziert genau diesen Eintrag (Police am Vertrag, IBAN am Konto, Fahrgestellnummer am Fahrzeug)
  'schwach'  – gilt für mehrere (Kundennummer) oder ist kurz (Endziffern): nur zusammen mit einem ähnlichen Namen
  None       – taugt nicht (Datum, Betrag, maskiert) oder gehört zu einer anderen Klasse (Policennummer an einer Person)
Steht eine Nummer nicht im Dokument, hat das Modell sie aus der Liste bekannter Einträge abgeschrieben: Sie darf den Eintrag finden,
ist aber kein Beleg (`belegt` = False).
Beziehungen: `beziehung` prüft die Typen, dreht um oder nimmt die passende andere Beziehung.
"""
import copy, functools, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ontologie

SACHE = {"Vertrag", "Konto", "Verfahren", "Projekt"}          # die Abgrenzung schwankt (Kredit: Vertrag oder Konto?)
PARTEI = {"Person", "Organisation"}
KURZ = 6
_MASKIERT = re.compile(r"[*•…]|x{4,}|\.{3}", re.I)
_DATUM = re.compile(r"^\s*(\d{1,2}[./]\s?\d{1,2}[./]\s?\d{2,4}|(19|20)\d\d-\d\d(-\d\d)?|\d{1,2}[./](19|20)\d\d)\s*$")
_BETRAG = re.compile(r"\b(chf|eur|usd|fr|km|kwh|m2)\b|[€$%²]|^\s*\d{1,3}(['’ ]?\d{3})*[.,]\d\d\s*$|^\s*\d{1,3}(\.\d{3})+,\d\d\s*$", re.I)
_WORT = re.compile(r"[A-ZÄÖÜ]?[a-zäöüß]{3,}")           # «WVWZZZ1JZXW…» ist kein Text
_NUMMER = re.compile(r"nummer|-nr|\bnr\b|nr\.|number|kennung|\bid\b|iban|aktenzeichen|matrikel|\bpid\b|ahv|\bvin\b|police", re.I)
_VERSICHERUNGSNR = re.compile(r"^versicherungs-?\s?n", re.I)
_FRUEHER = re.compile(r"vorherig|bisherig|früher|frueher|ehemalig|vormalig|vorversicher|alte[rsn]?\b", re.I)
_VERTRAG_KONTO = {"vertragsnummer", "policennummer", "kontonummer", "antragsnummer"}


@functools.lru_cache(maxsize=1)
def onto():
    return ontologie.laden()


def merkmal(art, typ=None):
    """Kern-Eigenschaft (Schlüssel) zu einer Nummernbezeichnung, bevorzugt eine, die zur Klasse passt; sonst None."""
    if typ == "Vertrag" and _VERSICHERUNGSNR.search(art or ""):
        return "policennummer"
    e = onto()["eigenschaften"]
    passend = [s for s, p in e.items() if p.get("art") == "kennung" and p["_re"].search(art or "")]
    return next((s for s in passend if e[s].get("klassen") == "alle" or typ in (e[s].get("klassen") or ())), passend[0] if passend else None)


def ist_nummer(art, typ=None):
    """Bezeichnet der Feldname eine Nummer (und nicht Preis, Adresse, Ausstattung)?"""
    return bool(_NUMMER.search(art or "") or merkmal(art, typ))


def _kompakt(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


def brauchbar(wert):
    """Sieht der Wert wie eine Nummer aus (kein Datum, Betrag, Satz, nichts Maskiertes)?"""
    w = str(wert or "").strip()
    return bool(len(_kompakt(w)) >= 4 and re.search(r"\d", w) and len(w) <= 40 and not _MASKIERT.search(w) and not _DATUM.match(w)
                and not _BETRAG.search(w) and len(_WORT.findall(w)) < 2)


def rang(art, typ):
    """Wie gut die Nummernart zur Klasse passt: 0 = dafür gemacht, größer = nachrangig, None = gehört nicht dorthin."""
    m = merkmal(art, typ)
    if m is None:
        return 5
    k = onto()["eigenschaften"][m].get("klassen")
    if k == "alle":
        return 1 if typ in SACHE else None
    if typ in k:
        return None if m == "iban" and typ == "Person" else k.index(typ)      # die IBAN gehört zum Konto, nicht zur Person
    return 3 if (m in _VERTRAG_KONTO and typ in ("Vertrag", "Konto")) or (m in ("aktenzeichen", "antragsnummer") and typ in SACHE) else None


def schluessel(art, wert, typ):
    if not brauchbar(wert) or rang(art, typ) is None:
        return None
    m = merkmal(art, typ)
    p = onto()["eigenschaften"].get(m) or {}
    if p.get("stelle") or len(_kompakt(wert)) < KURZ or m == "bic" or (m is None and typ == "Person"):
        return "schwach"
    return "stark"


def im_text(wert, text):
    """Kommt die Nummer im (schon kompakten) Text vor? Trennzeichen egal; bei zusammengesetzten Angaben reichen die Ziffern."""
    w, ziffern = _kompakt(wert), re.sub(r"\D", "", str(wert))
    return w in text or (len(ziffern) >= KURZ and ziffern in text) or w.lstrip("0") in text


def vorbereiten(res, text=None, pfad=""):
    """Kopie des Extraktionsergebnisses: Nummern bewertet und belegt, Nummern am falschen Eintrag zum einzigen passenden verschoben."""
    res = copy.deepcopy(res)
    ents = [e for e in res.get("entitaeten") or [] if e.get("typ") and e.get("name")]
    kompakt = _kompakt(text) + _kompakt(pfad) if text else None
    for e in ents:
        for k in e.get("kennungen") or []:
            k["belegt"] = kompakt is None or im_text(k.get("wert"), kompakt)
        if kompakt is not None:       # abgeschriebene Nummern auch nicht als Eigenschaft übernehmen
            e["attribute"] = [a for a in e.get("attribute") or [] if not (_NUMMER.search(a.get("name") or "") and brauchbar(a.get("wert"))
                              and len(re.sub(r"\D", "", a["wert"])) >= KURZ and not _WORT.search(a["wert"]) and not im_text(a["wert"], kompakt))]
    for e in ents:
        bleibt = []
        for k in e.get("kennungen") or []:
            ziel = _richtiger_eintrag(e, k, ents)
            if ziel is None:
                bleibt.append(k)
            elif _kompakt(k["wert"]) not in {_kompakt(x.get("wert")) for x in ziel.get("kennungen") or []}:
                ziel.setdefault("kennungen", []).append(k)
        e["kennungen"] = bleibt
    return res


def _richtiger_eintrag(e, k, ents):
    """Policen-, Vertrags-, Konto- oder Fahrzeugnummer an Person/Organisation: der einzige passende Eintrag im Dokument ohne solche Nummer."""
    art = k.get("art") or ""
    if e["typ"] not in PARTEI or not brauchbar(k.get("wert")) or rang(art, e["typ"]) is not None or _FRUEHER.search(f"{art} {e.get('rolle')}"):
        return None
    m = merkmal(art, e["typ"])
    p = onto()["eigenschaften"].get(m) or {}
    if p.get("stelle") or p.get("klassen") in (None, "alle"):
        return None
    namen = {}
    for x in ents:
        if x["typ"] == p["klassen"][0]:
            namen.setdefault(x["name"].strip().lower(), x)
    if len(namen) != 1:
        return None
    x = next(iter(namen.values()))
    andere = {_kompakt(y.get("wert")).lstrip("0") for y in x.get("kennungen") or [] if merkmal(y.get("art"), x["typ"]) == m}
    return x if not andere or _kompakt(k["wert"]).lstrip("0") in andere else None


def beziehung(typ, von, nach):
    """(Typ, umdrehen) nach der Ontologie; «bezug», wenn die Beziehung diese Klassen in keiner Richtung verbindet."""
    o = onto()
    b = o["beziehungen"].get(typ)
    if not b:
        return "bezug", False
    ok = lambda feld, t: feld == "alle" or t in (feld or ())
    if b.get("gleiche_klasse") and von != nach:
        return "bezug", False
    if ok(b["von"], von) and ok(b["nach"], nach):
        return typ, False
    if ok(b["von"], nach) and ok(b["nach"], von):
        return typ, True
    return next(((neu, um) for t, v, n, neu, um in o.get("ersatz") or () if (t, v, n) == (typ, von, nach)), ("bezug", False))


def _feld(name):
    s = (name or "").lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    return re.sub(r"[^a-z0-9]", "", re.sub(r"nummer|number|\bnr\b|\bno\.", "nr", s))


def _einwertig(name, typ):
    """Eigenschaft mit nur einem gültigen Wert (Geburtsdatum, Zivilstand …), wenn der Name sonst nichts Weiteres sagt."""
    for s, p in onto()["eigenschaften"].items():
        if p.get("funktional") and typ in (p.get("klassen") or ()) and p["_re"].search(name) and \
                len(re.sub(r"[^a-zäöü0-9]", "", p["_re"].sub("", name.lower()))) <= 3:
            return s
    return None


def feldname(vorhanden, name, wert, typ):
    """Name, unter dem eine Eigenschaft gespeichert wird: der schon benutzte, wenn dasselbe gemeint ist («Police-Nr.» = «Policen-Nummer»,
    gleiche Nummer unter anderem Namen, Geburtsdatum/geboren am). Sonst blieben alte Werte neben den neuen stehen."""
    if name in vorhanden:
        return name
    f = _feld(name)
    for k in vorhanden:
        if _feld(k) == f:
            return k
    if brauchbar(wert) and len(_kompakt(wert)) >= KURZ and _NUMMER.search(name):
        w = _kompakt(wert).lstrip("0")
        for k, v in vorhanden.items():
            if _NUMMER.search(k) and _kompakt((v or {}).get("wert")).lstrip("0") == w:
                return k
    s = _einwertig(name, typ)
    return next((k for k in vorhanden if s and _einwertig(k, typ) == s), name)


_MONATE = {m: i + 1 for i, g in enumerate(("jan", "feb", "mär maer mar", "apr", "mai may", "jun", "jul", "aug", "sep", "okt oct", "nov", "dez dec"))
           for m in g.split()}
_SPANNE = re.compile(r"\b(\d{1,2})\.\s?(?:(\d{1,2})\.)?(?:\d{4})?\s?(?:[–-]|bis)\s?(\d{1,2})\.\s?(\d{1,2})\.\s?((?:19|20)\d\d)\b")
_TAG = re.compile(r"\b(\d{1,2})[./]\s?(\d{1,2})[./]\s?((?:19|20)\d\d)\b|(?<!\d)((?:19|20)\d\d)-(\d\d)-(\d\d)(?!\d)|"
                  r"\b(\d{1,2})\.?\s([A-Za-zä]{3})[a-zä]*\.?,?\s((?:19|20)\d\d)\b")
_TAG_EN = re.compile(r"\b([A-Z][a-z]{2})[a-z]*\.?\s(\d{1,2}),?\s((?:19|20)\d\d)\b")
_JAHR = re.compile(r"(?<![\d.])((?:19|20)\d\d)(?!\d|\.\d)")


_ICAL = re.compile(r"(?<!\d)((?:19|20)\d\d)(0[1-9]|1[0-2])([0-3]\d)T\d{4}")
_OHNE_JAHR = re.compile(r"\b(\d{1,2})\.\s?(?:(\d{1,2})\.(?!\s?\d)|([A-Za-zä]{3})[a-zä]*\b\.?(?!,?\s?(?:19|20)\d\d))")


def daten(text, ab=None):
    """({Tage YYYY-MM-DD}, {Jahre}) in einem Text; bei «23.–28.12.2026» Anfang und Ende. Mit `ab` (Dokumentdatum) auch Tage ohne Jahr
    («Mi., 23. Dez.»): der nächste solche Tag ab diesem Datum."""
    tage = set()
    for d1, m1, d2, m2, j in _SPANNE.findall(text or ""):
        tage |= {f"{j}-{int(m1 or m2):02d}-{int(d1):02d}", f"{j}-{int(m2):02d}-{int(d2):02d}"}
    for a in _TAG.findall(text or ""):
        m = a[1] or a[4] or _MONATE.get(a[7].lower())
        if m:
            tage.add(f"{a[2] or a[3] or a[8]}-{int(m):02d}-{int(a[0] or a[5] or a[6]):02d}")
    tage |= {f"{j}-{m}-{d}" for j, m, d in _ICAL.findall(text or "")}
    if re.match(r"\d{4}-\d\d-\d\d$", ab or ""):
        for d, m, wort in _OHNE_JAHR.findall(text or ""):
            m = int(m) if m else _MONATE.get(wort.lower())
            if m and m <= 12 and 1 <= int(d) <= 31:
                t = f"{m:02d}-{int(d):02d}"
                tage.add(f"{int(ab[:4]) + (t < ab[5:])}-{t}")
    tage |= {f"{j}-{_MONATE[m.lower()]:02d}-{int(d):02d}" for m, d, j in _TAG_EN.findall(text or "") if m.lower() in _MONATE}
    return tage, {t[:4] for t in tage} | set(_JAHR.findall(text or ""))


def andere_zeit(name_a, name_b):
    """Nennen zwei Namen verschiedene Tage bzw. Jahre? (Flug im Juli ≠ Flug im August, Steuern 2024 ≠ 2025)"""
    (ta, ja), (tb, jb) = daten(name_a), daten(name_b)
    return bool((ta and tb and not ta & tb) or (ja and jb and not ja & jb))


def termin_belegt(name, text):
    """Steht mindestens ein Tag aus dem Namen im Text (auch ohne Jahr, «28.08.»)? Ohne Tag im Namen: ja."""
    tage = daten(name)[0]
    return not tage or bool(tage & daten(text)[0]) or any(re.search(rf"\b0?{int(t[8:])}\.\s?0?{int(t[5:7])}\.", text) for t in tage)
