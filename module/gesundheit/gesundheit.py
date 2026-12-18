"""Gesundheitszwilling: Messwerte, Diagnosen, Medikamente, Eingriffe und Untersuchungen einer Person, je Eintrag mit Quelle.

Die Daten liegen nur lokal in ~/.local/share/gesundheit/gesundheit.sqlite (Rechte 0600), nie im Repository und nie
unverschlüsselt im Drive. Pfad überschreibbar mit der Umgebungsvariable GESUNDHEIT_DB. Befunde kommen als JSON hinein
(Aufbau: befund_einlesen), Originalwert und Originaleinheit bleiben stehen; für den Verlauf wird in eine feste Einheit
je Messgrösse umgerechnet. Der Leitstand zeigt alles unter #/gesundheit (nur lesend).

  gesundheit.py --einlesen befunde.json   Befunde einlesen (je Quelle ersetzend, also beliebig wiederholbar)
  gesundheit.py --apple-health export.zip Export der Apple-Health-App einlesen (ersetzt den vorigen; Auswertung in apple_health.py)
  gesundheit.py --ausschliessen ZEIT GRUND  eine Gerätemessung dauerhaft entfernen, z.B. 2026-01-31T08:00 "andere Person"
  gesundheit.py --zeigen [suchwort]       Überblick als JSON, optional nur passende Messgrössen und Einträge
  gesundheit.py --sichern                 verschlüsselte Sicherung nach _System/Gesundheit/ (nur wenn geändert)
  gesundheit.py --wiederherstellen        Sicherung zurückholen, wenn die lokale Datenbank fehlt
"""
import argparse, contextlib, datetime, json, os, re, sqlite3, statistics, sys, tempfile

sys.path.insert(0, os.path.join(os.path.abspath(__file__).rsplit(os.sep + "module" + os.sep, 1)[0], "wissen"))   # Kern
import module as _module  # noqa: E402
_module.einhaengen(alle_module=True)   # Ordner der Module, z.B. anschluesse/

import schluesselbund as SB  # noqa: E402  (Kern: gemeinsamer Zugriff auf den macOS-Schlüsselbund)
from pfade import SYSTEM

DB = os.path.expanduser(os.environ.get("GESUNDHEIT_DB", "~/.local/share/gesundheit/gesundheit.sqlite"))
DATEIEN = "dateien"     # Ordner neben der Datenbank: Aufnahmen und Dateien, die nur lokal liegen dürfen (Quelle mit «lokal»)
SICHERUNG = os.path.join(SYSTEM, "Gesundheit", "gesundheit-backup.sqlite.verschluesselt")
SCHLUESSEL_DIENST, SCHLUESSEL_NAME = "wissen-gesundheit", "sicherung"

SCHEMA = """
CREATE TABLE IF NOT EXISTS quellen(
  id INTEGER PRIMARY KEY, schluessel TEXT UNIQUE NOT NULL,   -- Pfad relativ zur Ablage oder URL
  pfad TEXT, url TEXT, titel TEXT NOT NULL, herkunft TEXT, datum TEXT,
  geprueft TEXT NOT NULL CHECK(geprueft IN ('original','text','selbstangabe','geraet')), notiz TEXT);
CREATE TABLE IF NOT EXISTS messwerte(
  id INTEGER PRIMARY KEY, quelle_id INTEGER NOT NULL REFERENCES quellen(id) ON DELETE CASCADE,
  zeit TEXT NOT NULL, groesse TEXT NOT NULL,
  wert REAL, einheit TEXT, operator TEXT NOT NULL DEFAULT '',  -- wert = NULL: Einheit im Befund unklar, nicht vergleichbar
  ref_min REAL, ref_max REAL, markierung TEXT NOT NULL DEFAULT '' CHECK(markierung IN ('','hoch','tief')),
  original TEXT NOT NULL, original_einheit TEXT, original_ref TEXT, notiz TEXT);
CREATE INDEX IF NOT EXISTS messwerte_zeit ON messwerte(groesse, zeit);
CREATE TABLE IF NOT EXISTS geraetewerte(      -- Waage, Blutdruckmesser, Uhr, Ring: Einzelmessung oder ein Wert je Tag
  groesse TEXT NOT NULL, zeit TEXT NOT NULL, wert REAL NOT NULL, geraet TEXT,
  quelle_id INTEGER NOT NULL REFERENCES quellen(id) ON DELETE CASCADE, PRIMARY KEY(groesse, zeit)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ausschluss(        -- Gerätemessungen, die nicht von Nora stammen; gilt auch für spätere Exporte
  zeit TEXT PRIMARY KEY, grund TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS eintraege(
  id INTEGER PRIMARY KEY, quelle_id INTEGER NOT NULL REFERENCES quellen(id) ON DELETE CASCADE,
  art TEXT NOT NULL CHECK(art IN ('diagnose','medikament','eingriff','untersuchung','impfung','tracker','offen')),
  titel TEXT NOT NULL, von TEXT, bis TEXT, status TEXT, details TEXT, gueltig_bis TEXT, vertraulich INTEGER NOT NULL DEFAULT 0,
  erklaert TEXT,    -- Messgrössen (mit Komma), deren Abweichung diese Diagnose erklärt
  bereich TEXT,     -- Körperbereich für die Figur der Website (BEREICHE)
  auffaellig INTEGER NOT NULL DEFAULT 0, daten TEXT);   -- daten: JSON zum Zeichnen (EKG-Kurve, Hörkurve)
CREATE TABLE IF NOT EXISTS eigene_groessen(   -- Messgrössen, die nicht im KATALOG stehen (über den MCP-Server angelegt)
  schluessel TEXT PRIMARY KEY, name TEXT NOT NULL, gruppe TEXT NOT NULL, einheit TEXT NOT NULL);
"""

# schlüssel: (Name, Gruppe, feste Einheit, {andere Einheit: Faktor})
_Z = {"/nl": 1, "10^3/µl": 1, "G/l": 1, "/µl": 0.001}
KATALOG = {
    "rr_sys": ("Blutdruck systolisch", "Kreislauf & Körper", "mmHg", {}),
    "rr_dia": ("Blutdruck diastolisch", "Kreislauf & Körper", "mmHg", {}),
    "puls": ("Puls in Ruhe", "Kreislauf & Körper", "/min", {}),
    "gewicht": ("Gewicht", "Kreislauf & Körper", "kg", {}),
    "groesse": ("Grösse", "Kreislauf & Körper", "cm", {}),
    "milz": ("Milz, Länge", "Kreislauf & Körper", "mm", {"cm": 10}),
    **{k: (n, "Körpermasse", "cm", {"mm": 0.1}) for k, n in (
        ("umfang_kopf", "Kopfumfang"), ("umfang_hals", "Halsumfang"), ("umfang_brust", "Brustumfang"), ("umfang_taille", "Taillenumfang"),
        ("umfang_huefte", "Hüftumfang"), ("umfang_oberarm", "Oberarmumfang"), ("umfang_unterarm", "Unterarmumfang"),
        ("umfang_handgelenk", "Handgelenkumfang"), ("umfang_oberschenkel", "Oberschenkelumfang"), ("umfang_wade", "Wadenumfang"),
        ("umfang_knoechel", "Knöchelumfang"), ("schulterbreite", "Schulterbreite"), ("armlaenge", "Armlänge"), ("rumpflaenge", "Rumpflänge"),
        ("ruecken_schulter", "Rücken bis Schulter"), ("schrittlaenge", "Schrittlänge"), ("fusslaenge", "Fusslänge"), ("fussbreite", "Fussbreite"))},
    "chol": ("Cholesterin gesamt", "Stoffwechsel", "mg/dl", {"mmol/l": 38.67}),
    "ldl": ("LDL-Cholesterin", "Stoffwechsel", "mg/dl", {"mmol/l": 38.67}),
    "hdl": ("HDL-Cholesterin", "Stoffwechsel", "mg/dl", {"mmol/l": 38.67}),
    "ldl_hdl": ("LDL/HDL-Quotient", "Stoffwechsel", "", {}),
    "trig": ("Triglyceride", "Stoffwechsel", "mg/dl", {"mmol/l": 88.57}),
    "non_hdl": ("Non-HDL-Cholesterin", "Stoffwechsel", "mg/dl", {"mmol/l": 38.67}),
    "apob": ("Apolipoprotein B", "Stoffwechsel", "g/l", {"mg/dl": 0.01}),
    "lpa": ("Lipoprotein(a)", "Stoffwechsel", "nmol/l", {}),        # mg/l lässt sich nicht verlässlich umrechnen
    "glukose": ("Glukose", "Stoffwechsel", "mg/dl", {"mmol/l": 18.016}),
    "hba1c": ("HbA1c", "Stoffwechsel", "%", {}),
    "harnsaeure": ("Harnsäure", "Stoffwechsel", "mg/dl", {}),
    "bili": ("Bilirubin gesamt", "Leber & Bauchspeicheldrüse", "mg/dl", {"µmol/l": 1 / 17.1}),
    "bili_dir": ("Bilirubin direkt", "Leber & Bauchspeicheldrüse", "mg/dl", {"µmol/l": 1 / 17.1}),
    "bili_ind": ("Bilirubin indirekt", "Leber & Bauchspeicheldrüse", "mg/dl", {"µmol/l": 1 / 17.1}),
    "gpt": ("GPT (ALAT)", "Leber & Bauchspeicheldrüse", "U/l", {}),
    "got": ("GOT (ASAT)", "Leber & Bauchspeicheldrüse", "U/l", {}),
    "ggt": ("Gamma-GT", "Leber & Bauchspeicheldrüse", "U/l", {}),
    "ap": ("Alkalische Phosphatase", "Leber & Bauchspeicheldrüse", "U/l", {}),
    "lipase": ("Lipase", "Leber & Bauchspeicheldrüse", "U/l", {}),
    "amylase": ("Amylase", "Leber & Bauchspeicheldrüse", "U/l", {}),
    "pankreas_amylase": ("Pankreas-Amylase", "Leber & Bauchspeicheldrüse", "U/l", {}),
    "ldh": ("LDH", "Leber & Bauchspeicheldrüse", "U/l", {}),
    "albumin": ("Albumin", "Leber & Bauchspeicheldrüse", "g/l", {}),
    "krea": ("Kreatinin", "Niere & Elektrolyte", "µmol/l", {"mg/dl": 88.42}),
    "egfr": ("eGFR", "Niere & Elektrolyte", "ml/min", {}),
    "uacr": ("Albumin/Kreatinin im Urin", "Niere & Elektrolyte", "mg/mmol", {"mg/g": 0.113}),
    "cystatin": ("Cystatin C", "Niere & Elektrolyte", "mg/l", {}),
    "harnstoff": ("Harnstoff", "Niere & Elektrolyte", "mg/dl", {}),
    "natrium": ("Natrium", "Niere & Elektrolyte", "mmol/l", {}),
    "kalium": ("Kalium", "Niere & Elektrolyte", "mmol/l", {}),
    "calcium": ("Calcium", "Niere & Elektrolyte", "mmol/l", {}),
    "calcium_korr": ("Calcium, albuminkorrigiert", "Niere & Elektrolyte", "mmol/l", {}),
    "magnesium": ("Magnesium", "Niere & Elektrolyte", "mmol/l", {}),
    "phosphat": ("Phosphat", "Niere & Elektrolyte", "mmol/l", {}),
    "chlorid": ("Chlorid", "Niere & Elektrolyte", "mmol/l", {}),
    "hb": ("Hämoglobin", "Blutbild", "g/dl", {"g/l": 0.1}),
    "hk": ("Hämatokrit", "Blutbild", "%", {"l/l": 100}),
    "ery": ("Erythrozyten", "Blutbild", "/pl", {"10^6/µl": 1, "T/l": 1}),
    "mcv": ("MCV", "Blutbild", "fl", {"µm³": 1}),
    "mch": ("MCH", "Blutbild", "pg", {}),
    "mchc": ("MCHC", "Blutbild", "g/dl", {}),
    "rdw": ("RDW", "Blutbild", "%", {}),
    "reti": ("Retikulozyten", "Blutbild", "%", {}),
    "thro": ("Thrombozyten", "Blutbild", "/nl", _Z),
    "mpv": ("MPV", "Blutbild", "fl", {"µm³": 1}),
    "pct": ("Thrombokrit", "Blutbild", "%", {}),
    "pdw": ("PDW", "Blutbild", "%", {}),
    "leuk": ("Leukozyten", "Blutbild", "/nl", _Z),
    "neutro_p": ("Neutrophile", "Blutbild", "%", {}), "neutro": ("Neutrophile absolut", "Blutbild", "/nl", _Z),
    "granulo_p": ("Granulozyten", "Blutbild", "%", {}), "granulo": ("Granulozyten absolut", "Blutbild", "/nl", _Z),
    "lympho_p": ("Lymphozyten", "Blutbild", "%", {}), "lympho": ("Lymphozyten absolut", "Blutbild", "/nl", _Z),
    "mono_p": ("Monozyten", "Blutbild", "%", {}), "mono": ("Monozyten absolut", "Blutbild", "/nl", _Z),
    "eos_p": ("Eosinophile", "Blutbild", "%", {}), "eos": ("Eosinophile absolut", "Blutbild", "/nl", _Z),
    "baso_p": ("Basophile", "Blutbild", "%", {}), "baso": ("Basophile absolut", "Blutbild", "/nl", _Z),
    "unreif_p": ("Unreife Granulozyten", "Blutbild", "%", {}), "unreif": ("Unreife Granulozyten absolut", "Blutbild", "/nl", _Z),
    "quick": ("Quick", "Blutbild", "%", {}), "inr": ("INR", "Blutbild", "", {}),
    "ferritin": ("Ferritin", "Eisen & Vitamine", "µg/l", {"ng/ml": 1}),
    "eisen": ("Eisen", "Eisen & Vitamine", "µmol/l", {}),
    "transferrin": ("Transferrin", "Eisen & Vitamine", "mg/dl", {}),
    "tsat": ("Transferrin-Sättigung", "Eisen & Vitamine", "%", {}),
    "tfr": ("Transferrin-Rezeptor", "Eisen & Vitamine", "mg/l", {}),
    "b12": ("Vitamin B12", "Eisen & Vitamine", "pmol/l", {"pg/ml": 0.738}),
    "holotc": ("Aktives Vitamin B12", "Eisen & Vitamine", "pmol/l", {}),
    "folat": ("Folsäure", "Eisen & Vitamine", "ng/ml", {}),
    "vitd": ("Vitamin D (25-OH)", "Eisen & Vitamine", "ng/ml", {"nmol/l": 0.4}),
    "aldosteron": ("Aldosteron", "Hormone & Schilddrüse", "pmol/l", {"ng/l": 2.774, "pg/ml": 2.774, "ng/dl": 27.74}),
    "renin": ("Renin", "Hormone & Schilddrüse", "mU/l", {"mIU/l": 1, "µU/ml": 1}),
    "tsh": ("TSH", "Hormone & Schilddrüse", "mU/l", {"µU/ml": 1}),
    "ft3": ("Freies T3", "Hormone & Schilddrüse", "pmol/l", {}),
    "ft4": ("Freies T4", "Hormone & Schilddrüse", "pmol/l", {}),
    "crp": ("CRP", "Entzündung & Immunsystem", "mg/l", {}),
    "bsg": ("Blutsenkung", "Entzündung & Immunsystem", "mm/h", {}),
    "haptoglobin": ("Haptoglobin", "Entzündung & Immunsystem", "mg/dl", {}),
    "iga": ("IgA", "Entzündung & Immunsystem", "mg/dl", {}),
    "ttg_iga": ("Transglutaminase-IgA", "Entzündung & Immunsystem", "U/ml", {}),
    "ttg_igg": ("Transglutaminase-IgG", "Entzündung & Immunsystem", "U/ml", {}),
    "dao": ("Diaminooxidase", "Entzündung & Immunsystem", "IU/ml", {}),
    "histamin": ("Histamin", "Entzündung & Immunsystem", "ng/ml", {}),
    "ck": ("CK", "Weitere", "U/l", {}), "ckmb": ("CK-MB", "Weitere", "U/l", {}),
    "apoa1": ("Apolipoprotein A1", "Stoffwechsel", "g/l", {}), "homocystein": ("Homocystein", "Stoffwechsel", "µmol/l", {}),
    "fruktosamin": ("Fruktosamin", "Stoffwechsel", "µmol/l", {}), "cpeptid": ("C-Peptid", "Stoffwechsel", "nmol/l", {}),
    "elastase": ("Pankreas-Elastase im Stuhl", "Leber & Bauchspeicheldrüse", "µg/g", {}), "ammoniak": ("Ammoniak", "Leber & Bauchspeicheldrüse", "µmol/l", {}),
    "cystatinc": ("Cystatin C", "Niere & Elektrolyte", "mg/l", {}), "uosm": ("Osmolalität im Urin", "Niere & Elektrolyte", "mosm/kg", {}),
    "zink": ("Zink", "Eisen & Vitamine", "µmol/l", {}), "selen": ("Selen", "Eisen & Vitamine", "µmol/l", {}), "kupfer": ("Kupfer", "Eisen & Vitamine", "µmol/l", {}),
    "vitb6": ("Vitamin B6", "Eisen & Vitamine", "nmol/l", {}), "vitb1": ("Vitamin B1", "Eisen & Vitamine", "nmol/l", {}), "vita": ("Vitamin A", "Eisen & Vitamine", "µmol/l", {}),
    "cortisol": ("Cortisol", "Hormone & Schilddrüse", "nmol/l", {}), "prolaktin": ("Prolaktin", "Hormone & Schilddrüse", "µg/l", {}),
    "fsh": ("FSH", "Hormone & Schilddrüse", "U/l", {}), "lh": ("LH", "Hormone & Schilddrüse", "U/l", {}), "shbg": ("SHBG", "Hormone & Schilddrüse", "nmol/l", {}),
    "estradiol": ("Estradiol", "Hormone & Schilddrüse", "pmol/l", {}), "progesteron": ("Progesteron", "Hormone & Schilddrüse", "nmol/l", {}),
    "tpo": ("TPO-Antikörper", "Hormone & Schilddrüse", "U/ml", {}), "pth": ("Parathormon", "Hormone & Schilddrüse", "pmol/l", {}),
    "igg": ("IgG", "Entzündung & Immunsystem", "g/l", {}), "igm": ("IgM", "Entzündung & Immunsystem", "g/l", {}), "ige": ("IgE gesamt", "Entzündung & Immunsystem", "kU/l", {}),
    "calprotectin": ("Calprotectin im Stuhl", "Entzündung & Immunsystem", "µg/g", {}), "rf": ("Rheumafaktor", "Entzündung & Immunsystem", "U/ml", {}),
    "ddimer": ("D-Dimer", "Blutbild", "mg/l", {}), "aptt": ("aPTT", "Blutbild", "s", {}), "fibrinogen": ("Fibrinogen", "Blutbild", "g/l", {}),
    "troponin": ("Troponin T", "Weitere", "ng/l", {}), "ntprobnp": ("NT-proBNP", "Weitere", "ng/l", {}), "afp": ("AFP", "Weitere", "µg/l", {}),
    "ca125": ("CA 125", "Weitere", "U/ml", {}), "ca153": ("CA 15-3", "Weitere", "U/ml", {}),
    "psa": ("PSA", "Weitere", "µg/l", {"ng/ml": 1}),
    "cea": ("CEA", "Weitere", "ng/ml", {}), "ca199": ("CA 19-9", "Weitere", "U/ml", {}),
}
BEREICHE = ("schlaf", "ohren", "kiefer", "herz", "haut", "bauch", "niere", "stoffwechsel", "blut", "bewegung")
GRUPPEN = list(dict.fromkeys(k[1] for k in KATALOG.values()))
OHNE_LABOR = ("Kreislauf & Körper", "Körpermasse")      # keine Laborwerte: zählen nicht als Labor und stehen nicht im Zeitstrahl
# Allgemeine Richtwerte für Grössen, zu denen Befunde keinen Referenzbereich nennen (Praxismessung, Bluthochdruck ab 140/90).
# Taille: ab 94 cm gilt bei Männern das Risiko für Herz und Stoffwechsel als erhöht.
RICHTWERT = {"rr_sys": (None, 139), "rr_dia": (None, 89), "umfang_taille": (None, 94)}


# Werte von Geräten: (Name, Einheit, Anzeige der Seite). Blutdruck zu Hause gilt ab 135/85 als erhöht (Praxis: 140/90).
GERAETE = {
    "rr_sys": ("Blutdruck systolisch", "mmHg"), "rr_dia": ("Blutdruck diastolisch", "mmHg"), "puls": ("Puls bei der Blutdruckmessung", "/min"),
    "schlaf": ("Schlafdauer", "h"), "schlaf_tief": ("Tiefschlaf", "h"), "schlaf_rem": ("REM-Schlaf", "h"), "schlafpuls": ("Puls im Schlaf", "/min"),
    "ruhepuls": ("Ruhepuls", "/min"), "hrv": ("Herzfrequenz-Variabilität (SDNN)", "ms"), "vo2max": ("VO₂max, geschätzt", "ml/min/kg"),
    "spo2": ("Sauerstoffsättigung", "%"), "atem": ("Atemfrequenz", "/min"),
    "schritte": ("Schritte pro Tag", ""), "gewicht": ("Gewicht", "kg"), "koerperfett": ("Körperfett", "%"), "magermasse": ("Fettfreie Masse", "kg"),
    "sport": ("Training pro Tag", "min"), "temp": ("Hauttemperatur nachts", "°C"), "atemstoerung": ("Atemstörungen nachts", "/h"),
    "laerm": ("Umgebungslärm", "dB"), "kopfhoerer": ("Lautstärke der Kopfhörer", "dB"),
}
ZUHAUSE = {"rr_sys": 135, "rr_dia": 85}


class Datenfehler(ValueError):
    pass


def verfuegbar():
    return os.path.exists(DB)


@contextlib.contextmanager
def _lesen():
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        yield db
    finally:
        db.close()


def _schreiben():
    os.makedirs(os.path.dirname(DB), mode=0o700, exist_ok=True)
    if not os.path.exists(DB):
        os.close(os.open(DB, os.O_CREAT | os.O_WRONLY, 0o600))
    db = sqlite3.connect(DB)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    return db


# ---------------------------------------------------------------- Einlesen
def _zahl(s):
    return float(str(s).strip().replace(",", "."))


def _wert(s):
    m = re.fullmatch(r"\s*([<>]?)\s*(\d+(?:[.,]\d+)?)\s*", str(s))
    if not m:
        raise Datenfehler(f"Kein Messwert: {s!r}")
    return m[1], _zahl(m[2])


def _referenz(s):
    """'3.6-5.5', '<5.0', '≤50', '>90' → (min, max); None, wenn keine Angabe."""
    if not s:
        return None, None
    s = s.replace("–", "-").strip()
    if m := re.fullmatch(r"([\d.,]+)\s*-\s*([\d.,]+)", s):
        return _zahl(m[1]), _zahl(m[2])
    if m := re.fullmatch(r"([<≤>≥])\s*([\d.,]+)", s):
        return (None, _zahl(m[2])) if m[1] in "<≤" else (_zahl(m[2]), None)
    raise Datenfehler(f"Referenzbereich nicht lesbar: {s!r}")


def katalog(db):
    """KATALOG samt eigenen Messgrössen aus der Datenbank."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='eigene_groessen'").fetchone():
        return KATALOG
    return {**{r[0]: (r[1], r[2], r[3], {}) for r in db.execute("SELECT schluessel,name,gruppe,einheit FROM eigene_groessen")}, **KATALOG}


def messwert(groesse, roh, einheit=None, ref=None, markierung=None, notiz=None, kat=KATALOG):
    """Ein Laborwert → Zeile in fester Einheit. markierung: Kennzeichen des Befunds; fehlt es, entscheidet der Referenzbereich."""
    if groesse not in kat:
        raise Datenfehler(f"Unbekannte Messgrösse: {groesse}")
    fest, faktoren = kat[groesse][2:]
    operator, wert = _wert(roh)
    lo, hi = _referenz(ref)
    if einheit is None:
        f = 1 if fest == "" else None       # dimensionslos, sonst: Einheit unbekannt
    elif einheit == fest:
        f = 1
    elif einheit in faktoren:
        f = faktoren[einheit]
    else:
        raise Datenfehler(f"{groesse}: Einheit {einheit!r} nicht bekannt (fest: {fest!r})")
    if markierung is None:
        markierung = "hoch" if hi is not None and operator != "<" and wert > hi else \
                     "tief" if lo is not None and operator != ">" and wert < lo else ""
    um = lambda x: None if x is None or f is None else round(x * f, 4)
    return {"groesse": groesse, "wert": um(wert), "einheit": fest if f is not None else None, "operator": operator,
            "ref_min": um(lo), "ref_max": um(hi), "markierung": markierung, "original": str(roh).strip(),
            "original_einheit": einheit, "original_ref": ref, "notiz": notiz}


def befund_einlesen(db, b):
    """b = {quelle: {pfad|url|lokal, titel, herkunft, datum, geprueft, notiz}, messungen: [{zeit, werte: [[groesse, wert, einheit,
    referenz, markierung, notiz], …]}], eintraege: [{art, titel, von, bis, status, details, gueltig_bis, vertraulich, erklaert, bereich, auffaellig}]}.
    Ersetzt alles, was bisher aus dieser Quelle stammt."""
    q = b["quelle"]
    schluessel = q.get("pfad") or q.get("url") or (q.get("lokal") and "lokal:" + q["lokal"])    # lokal: Datei oder Ordner unter DATEIEN
    if not schluessel:
        raise Datenfehler(f"Quelle ohne Pfad oder URL: {q.get('titel')}")
    if q.get("lokal") and not lokale_datei(q["lokal"], auch_ordner=True):
        raise Datenfehler(f"Lokale Datei fehlt: {q['lokal']}")
    if q.get("url") and not q["url"].startswith("https://mail.google.com/"):
        raise Datenfehler("Als URL sind nur Gmail-Links vorgesehen")
    db.execute("DELETE FROM quellen WHERE schluessel=?", (schluessel,))
    qid = db.execute("INSERT INTO quellen(schluessel,pfad,url,titel,herkunft,datum,geprueft,notiz) VALUES(?,?,?,?,?,?,?,?)",
                     (schluessel, *(q.get(k) for k in ("pfad", "url", "titel", "herkunft", "datum", "geprueft", "notiz")))).lastrowid
    n, kat = 0, katalog(db)
    for m in b.get("messungen", []):
        datetime.date.fromisoformat(m["zeit"][:10])
        for w in m["werte"]:
            z = messwert(*w, kat=kat)
            db.execute(f"INSERT INTO messwerte(quelle_id,zeit,{','.join(z)}) VALUES(?,?,{','.join('?' * len(z))})",
                       (qid, m["zeit"], *z.values()))
            n += 1
    for e in b.get("eintraege", []):
        _eintrag(db, qid, e)
        n += 1
    return n


def lokale_datei(name, auch_ordner=False):
    """Voller Pfad einer Datei unter DATEIEN neben der Datenbank, sonst None (nichts ausserhalb, keine versteckten Dateien)."""
    wurzel = os.path.realpath(os.path.join(os.path.dirname(DB), DATEIEN))
    voll = os.path.realpath(os.path.join(wurzel, name or ""))
    if not voll.startswith(wurzel + os.sep) or any(t.startswith(".") for t in voll[len(wurzel):].split(os.sep)):
        return None
    return voll if os.path.isfile(voll) or auch_ordner and os.path.isdir(voll) else None


def lokale_dateien(ordner):
    """Dateinamen eines Ordners unter DATEIEN, relativ zu DATEIEN."""
    voll = lokale_datei(ordner, auch_ordner=True)
    if not voll or not os.path.isdir(voll):
        return []
    return [f"{ordner.strip('/')}/{n}" for n in sorted(os.listdir(voll)) if not n.startswith(".") and os.path.isfile(os.path.join(voll, n))]


def _eintrag(db, qid, e):
    if e.get("bereich") and e["bereich"] not in BEREICHE:
        raise Datenfehler(f"Unbekannter Körperbereich: {e['bereich']}")
    werte = {k: e.get(k) for k in ("art", "titel", "von", "bis", "status", "details", "gueltig_bis", "erklaert", "bereich")}
    werte.update(vertraulich=int(bool(e.get("vertraulich"))), auffaellig=int(bool(e.get("auffaellig"))),
                 daten=json.dumps(e["daten"], separators=(",", ":")) if e.get("daten") else None)
    db.execute(f"INSERT INTO eintraege(quelle_id,{','.join(werte)}) VALUES(?,{','.join('?' * len(werte))})", (qid, *werte.values()))


def einlesen(datei):
    with open(datei, encoding="utf-8") as f:
        befunde = json.load(f)
    db = _schreiben()
    try:
        with db:        # ganz oder gar nicht
            n = sum(befund_einlesen(db, b) for b in befunde)
        return len(befunde), n
    finally:
        db.close()


def apple_health(datei, trotzdem=False):
    """Liest einen Apple-Health-Export ein und ersetzt den vorigen ganz (jeder Export enthält die volle Geschichte).
    Enthält der neue deutlich weniger Werte als der alte, ist er wohl unvollständig: nur mit trotzdem=True."""
    import apple_health as A
    d = A.auswerten(datei)
    db = _schreiben()
    try:
        with db:
            alt = db.execute("SELECT datum FROM quellen WHERE schluessel='apple-health'").fetchone()
            if alt and alt[0] > d["stand"]:
                raise Datenfehler(f"Der Export ({d['stand']}) ist älter als der eingelesene ({alt[0]})")
            bisher = db.execute("SELECT count(*) FROM geraetewerte g JOIN quellen q ON q.id=g.quelle_id WHERE q.schluessel='apple-health'").fetchone()[0]
            if len(d["werte"]) < 0.9 * bisher and not trotzdem:
                raise Datenfehler(f"Der Export enthält nur {len(d['werte'])} Werte, eingelesen sind {bisher}. Nichts geändert.")
            db.execute("DELETE FROM quellen WHERE schluessel='apple-health'")
            qid = db.execute("INSERT INTO quellen(schluessel,titel,herkunft,datum,geprueft) VALUES('apple-health','Apple Health','Geräte',?,'geraet')",
                             (d["stand"],)).lastrowid
            db.executemany("INSERT INTO geraetewerte(groesse,zeit,wert,geraet,quelle_id) VALUES(?,?,?,?,?)", [(*w, qid) for w in d["werte"]])
            db.execute("DELETE FROM geraetewerte WHERE zeit IN (SELECT zeit FROM ausschluss)")
            for e in d["eintraege"]:
                _eintrag(db, qid, e)
            return db.execute("SELECT count(*) FROM geraetewerte WHERE quelle_id=?", (qid,)).fetchone()[0], len(d["eintraege"])
    finally:
        db.close()


def ausschliessen(zeit, grund):
    """Entfernt alle Gerätewerte einer Messung (Zeitpunkt JJJJ-MM-TTThh:mm) dauerhaft, auch aus späteren Exporten."""
    db = _schreiben()
    try:
        with db:
            n = db.execute("DELETE FROM geraetewerte WHERE zeit=?", (zeit,)).rowcount
            if not n:
                raise Datenfehler(f"Keine Gerätemessung um {zeit}")
            db.execute("INSERT OR REPLACE INTO ausschluss(zeit,grund) VALUES(?,?)", (zeit, grund))
        return n
    finally:
        db.close()


# ---------------------------------------------------------------- Überblick
def _heute():
    return datetime.date.today()


def _jahre(zeit, heute):
    return (heute - datetime.date.fromisoformat(zeit[:10])).days / 365.25


def _geraete(zeilen, heute):
    """Je Grösse: Median je Monat, dazu die letzten 90 Tage und das Datum der letzten Messung."""
    je = {}
    for g, zeit, wert, geraet in zeilen:
        je.setdefault(g, []).append((zeit, wert, geraet))
    grenze, aus = (heute - datetime.timedelta(days=90)).isoformat(), []
    for k, (name, einheit) in GERAETE.items():
        if k not in je:
            continue
        monate = {}
        for zeit, wert, geraet in je[k]:
            monate.setdefault(zeit[:7], []).append((wert, geraet))
        neu = [w for z, w, _ in je[k] if z >= grenze]
        aus.append({"key": k, "name": name, "einheit": einheit, "grenze": ZUHAUSE.get(k), "anzahl": len(je[k]), "erste": je[k][0][0], "letzte": je[k][-1][0],
                    "letzter_wert": je[k][-1][1], "letzte_90": {"median": statistics.median(neu), "min": min(neu), "max": max(neu), "n": len(neu)} if neu else None,
                    "monate": [{"monat": m, "wert": statistics.median(x for x, _ in v), "min": min(x for x, _ in v), "max": max(x for x, _ in v),
                                "n": len(v), "geraet": ", ".join(sorted({g for _, g in v if g}))} for m, v in monate.items()]})
    return aus


def uebersicht(heute=None):
    """Alles für die Seite: Messgrössen mit Verlauf, Einträge je Art, Hinweise (auffällig ohne Kontrolle, lange nicht gemessen …)."""
    if not verfuegbar():
        return {"verfuegbar": False}
    heute = heute or _heute()
    with _lesen() as db:
        kat = katalog(db)
        quellen = {r["id"]: {**{k: r[k] for k in ("pfad", "url", "titel", "herkunft", "datum", "geprueft", "notiz")},
                             "lokal": r["schluessel"][6:] if r["schluessel"].startswith("lokal:") else None}
                   for r in db.execute("SELECT * FROM quellen")}
        zeilen = db.execute("SELECT * FROM messwerte ORDER BY zeit, id").fetchall()
        eintraege = db.execute("SELECT * FROM eintraege ORDER BY COALESCE(von,'') DESC, id").fetchall()
        geraete = _geraete(db.execute("SELECT groesse,zeit,wert,geraet FROM geraetewerte ORDER BY groesse,zeit"), heute)
    je = {}
    for r in zeilen:
        w = {k: r[k] for k in ("zeit", "wert", "einheit", "operator", "ref_min", "ref_max", "markierung", "original", "original_einheit", "original_ref", "notiz")}
        w["quelle"] = r["quelle_id"]
        lo, hi = RICHTWERT.get(r["groesse"], (None, None))
        if (lo, hi) != (None, None) and w["wert"] is not None and w["ref_min"] is None and w["ref_max"] is None:
            w.update(ref_min=lo, ref_max=hi, richtwert=True)
            w["markierung"] = w["markierung"] or ("hoch" if hi is not None and w["wert"] > hi else "tief" if lo is not None and w["wert"] < lo else "")
        je.setdefault(r["groesse"], []).append(w)
    groessen = []
    for k, (name, gruppe, einheit, _) in kat.items():
        if k in je:
            verlauf = [w for w in je[k] if w["wert"] is not None]
            groessen.append({"key": k, "name": name, "gruppe": gruppe, "einheit": einheit, "werte": je[k],
                             "letzter": (verlauf or je[k])[-1], "war_auffaellig": any(w["markierung"] for w in je[k])})
    arten = {}
    for r in eintraege:
        e = {k: r[k] for k in ("titel", "von", "bis", "status", "details", "gueltig_bis", "erklaert", "bereich")}
        e.update(quelle=r["quelle_id"], vertraulich=bool(r["vertraulich"]), auffaellig=bool(r["auffaellig"]), daten=json.loads(r["daten"]) if r["daten"] else None)
        e["abgelaufen"] = bool(e["gueltig_bis"] and e["gueltig_bis"] < heute.isoformat())
        arten.setdefault(r["art"], []).append(e)
    labor = [w["zeit"][:10] for g in groessen if g["gruppe"] not in OHNE_LABOR for w in g["werte"]]
    return {"verfuegbar": True, "heute": heute.isoformat(), "letztes_labor": max(labor, default=None),
            "anzahl": {"messwerte": len(zeilen), "geraetewerte": sum(g["anzahl"] for g in geraete), "messgroessen": len(groessen), "quellen": len(quellen)},
            "gruppen": [g for g in dict.fromkeys([*GRUPPEN, *(x["gruppe"] for x in groessen)]) if any(x["gruppe"] == g for x in groessen)], "ohne_labor": list(OHNE_LABOR),
            "dateien": {e["daten"]["ordner"]: lokale_dateien(e["daten"]["ordner"]) for es in arten.values() for e in es if e["daten"] and e["daten"].get("ordner")},
            "messgroessen": groessen, "eintraege": arten, "quellen": quellen, "hinweise": hinweise(groessen, arten, heute, geraete), "geraete": geraete}


def reihen():
    """Alle Gerätewerte für die Website: {groesse: [[zeit, wert, gerät], …]}, zeitlich sortiert."""
    if not verfuegbar():
        return {}
    aus = {}
    with _lesen() as db:
        for g, *rest in db.execute("SELECT groesse,zeit,wert,geraet FROM geraetewerte ORDER BY groesse,zeit"):
            aus.setdefault(g, []).append(rest)
    return aus


def hinweise(groessen, arten, heute, geraete=()):
    """Nur Feststellungen aus den Daten, keine Diagnosen: zuletzt auffällig und seither nicht kontrolliert, abgelaufene Rezepte, offene Punkte."""
    aus = []
    for e in arten.get("medikament", []):
        if e["abgelaufen"] and e["status"] == "aktuell":
            aus.append({"art": "rezept", "titel": f"Rezept abgelaufen: {e['titel']}", "seit": e["gueltig_bis"], "quelle": e["quelle"], "bereich": e["bereich"]})
    for e in arten.get("offen", []):
        aus.append({"art": "offen", "titel": e["titel"], "text": e["details"], "seit": e["von"], "quelle": e["quelle"], "bereich": e["bereich"]})
    neuer = {g["key"]: g for g in geraete}
    hoch = [g for g in geraete if g["grenze"] and g["letzte_90"] and g["letzte_90"]["median"] >= g["grenze"]]
    if hoch:
        aus.append({"art": "geraet", "titel": "Blutdruck zu Hause im Median über dem Richtwert", "bereich": "herz", "seit": hoch[0]["letzte"][:10], "quelle": None,
                    "text": ", ".join(f"{g['name']} {g['letzte_90']['median']:.0f} {g['einheit']} (Richtwert unter {g['grenze']})" for g in hoch) + ", letzte 90 Tage."})
    erklaert = {k.strip(): e["titel"] for e in arten.get("diagnose", []) for k in (e["erklaert"] or "").split(",")}
    for g in groessen:
        w = g["letzter"]
        if g["key"] in neuer and neuer[g["key"]]["letzte"] > w["zeit"]:
            continue        # zu Hause weiter gemessen: steht bei den Geräten
        if w["markierung"] and _jahre(w["zeit"], heute) >= 0.5:
            aus.append({"art": "wert", "key": g["key"], "titel": f"{g['name']} war zuletzt zu {w['markierung']}", "seit": w["zeit"][:10],
                        "quelle": w["quelle"], "wert": w, "erklaert_durch": erklaert.get(g["key"])})
    return sorted(aus, key=lambda h: bool(h.get("erklaert_durch")))


# ---------------------------------------------------------------- Sicherung (verschlüsselt)
def _fernet(anlegen=False):
    from cryptography.fernet import Fernet
    s = SB.lesen(SCHLUESSEL_NAME, SCHLUESSEL_DIENST)
    if s is None:
        if not anlegen or os.path.exists(SICHERUNG):    # nie einen neuen Schlüssel neben eine alte Sicherung stellen
            raise RuntimeError(f"Schlüssel «{SCHLUESSEL_DIENST}» fehlt im Schlüsselbund")
        s = Fernet.generate_key().decode()
        SB.schreiben(SCHLUESSEL_NAME, s, SCHLUESSEL_DIENST)
    return Fernet(s.encode())


def _ersetzen(ziel, daten, rechte):
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    tmp = ziel + ".tmp"
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, rechte), "wb") as f:
        f.write(daten)
    os.replace(tmp, ziel)


def sichern():
    """Schreibt eine verschlüsselte Kopie ins Drive und prüft, dass sie sich entschlüsseln lässt. False = nichts Neues."""
    if not verfuegbar() or os.path.exists(SICHERUNG) and os.path.getmtime(SICHERUNG) >= os.path.getmtime(DB):
        return False
    with tempfile.TemporaryDirectory() as d:        # konsistenter Stand über die SQLite-Backup-API
        kopie = os.path.join(d, "k.sqlite")
        with _lesen() as q, contextlib.closing(sqlite3.connect(kopie)) as z:
            q.backup(z)
        with open(kopie, "rb") as f:
            roh = f.read()
    schloss = _fernet(anlegen=True)
    _ersetzen(SICHERUNG, schloss.encrypt(roh), 0o600)
    with open(SICHERUNG, "rb") as f:
        if schloss.decrypt(f.read()) != roh:
            raise RuntimeError("Sicherung lässt sich nicht entschlüsseln")
    return True


def wiederherstellen():
    if verfuegbar():
        raise RuntimeError(f"Lokale Datenbank ist vorhanden, nichts überschrieben: {DB}")
    with open(SICHERUNG, "rb") as f:
        roh = _fernet().decrypt(f.read())
    os.makedirs(os.path.dirname(DB), mode=0o700, exist_ok=True)
    _ersetzen(DB, roh, 0o600)


def main():
    p = argparse.ArgumentParser(description="Gesundheitszwilling (lokale Datenbank)")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--einlesen", metavar="JSON")
    g.add_argument("--apple-health", metavar="ZIP")
    g.add_argument("--zeigen", nargs="?", const="", metavar="SUCHWORT")
    g.add_argument("--ausschliessen", nargs=2, metavar=("ZEIT", "GRUND"))
    g.add_argument("--sichern", action="store_true")
    g.add_argument("--wiederherstellen", action="store_true")
    p.add_argument("--trotzdem", action="store_true", help="Apple-Health-Export auch mit deutlich weniger Werten einlesen")
    a = p.parse_args()
    if a.einlesen:
        q, n = einlesen(a.einlesen)
        print(f"{q} Quellen, {n} Einträge eingelesen")
    elif a.apple_health:
        w, e = apple_health(os.path.expanduser(a.apple_health), a.trotzdem)
        print(f"Apple Health: {w} Werte, {e} Einträge eingelesen")
    elif a.ausschliessen:
        print(f"{ausschliessen(*a.ausschliessen)} Werte entfernt")
    elif a.sichern:
        print("gesichert" if sichern() else "unverändert")
    elif a.wiederherstellen:
        wiederherstellen()
        print("wiederhergestellt")
    else:
        u = uebersicht()
        if a.zeigen and u["verfuegbar"]:
            s = a.zeigen.lower()
            u["messgroessen"] = [m for m in u["messgroessen"] if s in (m["name"] + m["gruppe"] + m["key"]).lower()]
            u["geraete"] = [m for m in u["geraete"] if s in (m["name"] + m["key"]).lower()]
            u["eintraege"] = {k: t for k, v in u["eintraege"].items() if (t := [e for e in v if s in f"{k} {e['titel']} {e['details']}".lower()])}
        json.dump(u, sys.stdout, ensure_ascii=False, indent=1)
        print()


if __name__ == "__main__":
    main()
