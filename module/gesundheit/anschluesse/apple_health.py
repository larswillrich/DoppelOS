"""Auswertung eines Apple-Health-Exports (export.zip) für den Gesundheitszwilling, ohne das Archiv zu entpacken.

Mehrere Apps schreiben dieselbe Messung in Apple Health, Uhr, Ring und Telefon zählen dieselben Schritte. Deshalb:
- Blutdruck: gleiche Minute zählt einmal; Werte, die eine andere App nur gespiegelt hat (Yazio), bleiben weg.
- Gewicht und Körperfett: Waage vor App; Profilangaben aus Garmin Connect sind keine Messung.
- Schritte und Schlaf: je Tag nur das Gerät mit dem höchsten Wert, nie die Summe über Geräte.
- Schlaf: nur Zeiten, die ein Gerät als Schlaf erkannt hat («im Bett» zählt nicht), dem Tag des Aufwachens zugeordnet;
  Nächte unter 3 Stunden gelten als unvollständig aufgezeichnet.
- Lärm: Tageswert als Mittel der Schallenergie über die Messdauer (ein lauter Moment zählt mehr als im einfachen Mittel).
"""
import bisect, collections, csv, datetime, io, math, re, statistics, zipfile
import xml.parsers.expat
from zoneinfo import ZoneInfo

import os, sys
sys.path.insert(0, os.path.join(os.path.abspath(__file__).rsplit(os.sep + "module" + os.sep, 1)[0], "wissen"))   # Kern
import einstellungen  # noqa: E402

ZONE = ZoneInfo(einstellungen.region()["zeitzone"])          # Einstellungen → Region: Tage beginnen um Mitternacht dort
Q, C = "HKQuantityTypeIdentifier", "HKCategoryTypeIdentifier"
TAGESMEDIAN = {Q + "RestingHeartRate": ("ruhepuls", 1), Q + "HeartRateVariabilitySDNN": ("hrv", 1), Q + "VO2Max": ("vo2max", 1),
               Q + "OxygenSaturation": ("spo2", 100), Q + "RespiratoryRate": ("atem", 1),
               Q + "AppleSleepingWristTemperature": ("temp", 1), Q + "AppleSleepingBreathingDisturbances": ("atemstoerung", 1)}
SUMMEN = {Q + "StepCount": "schritte", Q + "AppleExerciseTime": "sport"}
LAERM = {Q + "EnvironmentalAudioExposure": "laerm", Q + "HeadphoneAudioExposure": "kopfhoerer"}
MELDUNGEN = {C + "SleepApneaEvent": ("Hinweis der Uhr auf Schlafapnoe", "schlaf"), C + "IrregularHeartRhythmEvent": ("Hinweis der Uhr auf unregelmässigen Herzrhythmus", "herz")}
EINZELN = {Q + "BloodPressureSystolic": ("rr_sys", 1), Q + "BloodPressureDiastolic": ("rr_dia", 1), Q + "BodyMass": ("gewicht", 1), Q + "BodyFatPercentage": ("koerperfett", 100),
           Q + "LeanBodyMass": ("magermasse", 1)}
PHASEN = {"HKCategoryValueSleepAnalysisAsleepCore": "", "HKCategoryValueSleepAnalysisAsleepUnspecified": "", "HKCategoryValueSleepAnalysisAsleep": "",
          "HKCategoryValueSleepAnalysisAsleepDeep": "schlaf_tief", "HKCategoryValueSleepAnalysisAsleepREM": "schlaf_rem"}
KEINE_MESSUNG = {"gewicht": ("Connect",), "koerperfett": (), "magermasse": (), "rr_sys": ("Yazio",), "rr_dia": ("Yazio",)}
MINDESTSCHLAF = 3 * 3600


def _zeit(s):
    return datetime.datetime.fromisoformat(s[:19] + s[20:]).astimezone(ZONE)


def _geraet(name):
    n = name.replace("\xa0", " ")
    return "Apple Watch" if "Apple Watch" in n else "iPhone" if "iPhone" in n or n in ("Clock", "Health") else "Garmin" if n == "Connect" else n


def _vereinigt(stuecke):
    """Überlappende Intervalle zusammenfassen (dieselbe Nacht wird oft mehrfach synchronisiert)."""
    aus = []
    for a, b in sorted(stuecke):
        if aus and a <= aus[-1][1]:
            aus[-1][1] = max(aus[-1][1], b)
        else:
            aus.append([a, b])
    return aus


def auswerten(datei):
    """→ {stand, werte: [(groesse, zeit, wert, geraet)], eintraege: [...]}"""
    summen, median, schall, meldungen = collections.defaultdict(float), collections.defaultdict(list), collections.defaultdict(lambda: [0, 0]), set()
    einzeln, puls, schlaf = collections.defaultdict(dict), collections.defaultdict(list), collections.defaultdict(list)
    stand, gehoer = [None], []

    def start(name, a):
        if name == "Record":
            t = a["type"]
            if t in SUMMEN:
                summen[SUMMEN[t], _zeit(a["startDate"]).date().isoformat(), _geraet(a["sourceName"])] += float(a["value"])
            elif t in LAERM and float(a["value"]) > 0:
                von, dauer = _zeit(a["startDate"]), max((_zeit(a["endDate"]) - _zeit(a["startDate"])).total_seconds(), 1)
                x = schall[LAERM[t], von.date().isoformat()]
                x[0] += dauer * 10 ** (float(a["value"]) / 10)
                x[1] += dauer
            elif t in MELDUNGEN:
                meldungen.add((t, _zeit(a["startDate"]).date().isoformat()))
            elif t == Q + "HeartRate":
                z = _zeit(a["startDate"])
                puls[_geraet(a["sourceName"])].append((z.timestamp(), float(a["value"])))
            elif t == C + "SleepAnalysis":
                if a.get("value") in PHASEN:
                    schlaf[_geraet(a["sourceName"])].append((_zeit(a["startDate"]).timestamp(), _zeit(a["endDate"]).timestamp(), PHASEN[a["value"]]))
            elif t in TAGESMEDIAN:
                k, f = TAGESMEDIAN[t]
                median[k, _zeit(a["startDate"]).date().isoformat()].append((float(a["value"]) * f, _geraet(a["sourceName"])))
            elif t in EINZELN:
                k, f = EINZELN[t]
                if a["sourceName"] not in KEINE_MESSUNG[k]:
                    einzeln[k].setdefault(_zeit(a["startDate"]).strftime("%Y-%m-%dT%H:%M"), {})[_geraet(a["sourceName"])] = float(a["value"]) * f
        elif name == "ExportDate":
            stand[0] = _zeit(a["value"]).strftime("%Y-%m-%dT%H:%M")
        elif name == "Audiogram":
            gehoer.append((_zeit(a["startDate"]).date().isoformat(), []))
        elif name == "SensitivityPoint" and gehoer:
            gehoer[-1][1].append((float(a["frequencyValue"]), a.get("leftEarValue"), a.get("rightEarValue")))

    with zipfile.ZipFile(datei) as z:
        xml_name = next((n for n in z.namelist() if n.endswith("/export.xml") or n == "export.xml" or n.endswith("/Export.xml")), None)
        if not xml_name:
            raise ValueError("Kein Apple-Health-Export: export.xml fehlt im Archiv")
        p = xml.parsers.expat.ParserCreate()
        p.StartElementHandler = start
        with z.open(xml_name) as f:
            p.ParseFile(f)
        ekgs = [_ekg(z.read(n).decode("utf-8", "replace")) for n in sorted(z.namelist()) if "/electrocardiograms/" in n and n.endswith(".csv")]
    if not stand[0]:
        raise ValueError("Exportdatum fehlt, die Datei ist unvollständig")

    werte = []
    for k, je in einzeln.items():
        waage = {z[:10] for z, v in je.items() if set(v) - {"Yazio"}}
        for z, v in je.items():
            g = next((g for g in v if g != "Yazio"), "Yazio")
            if g != "Yazio" or z[:10] not in waage:
                werte.append((k, z, round(v[g], 1), g))
    rr = {z for k, z, *_ in werte if k == "rr_sys"}
    for t, w in puls.get("Withings", []):       # Puls, den der Blutdruckmesser mitliefert
        z = datetime.datetime.fromtimestamp(t, ZONE).strftime("%Y-%m-%dT%H:%M")
        if z in rr:
            werte.append(("puls", z, w, "Withings"))
    for (k, tag), v in median.items():
        werte.append((k, tag, round(statistics.median(x for x, _ in v), 1), ", ".join(sorted({g for _, g in v}))))
    je_tag = collections.defaultdict(dict)
    for (k, tag, g), n in summen.items():
        je_tag[k, tag][g] = n
    for (k, tag), v in je_tag.items():
        g = max(v, key=v.get)
        werte.append((k, tag, round(v[g]), g))
    for (k, tag), (energie, dauer) in schall.items():
        werte.append((k, tag, round(10 * math.log10(energie / dauer), 1), None))
    werte += _naechte(schlaf, puls)
    eindeutig = {(k, z): (k, z, w, g) for k, z, w, g in werte}
    return {"stand": stand[0], "werte": sorted(eindeutig.values()), "eintraege": ekgs + [_hoertest(*g) for g in gehoer] + [
        {"art": "untersuchung", "titel": MELDUNGEN[t][0], "von": tag, "status": "bitte abklären", "details": "Automatische Mitteilung, keine Diagnose.",
         "bereich": MELDUNGEN[t][1], "auffaellig": True} for t, tag in sorted(meldungen)]}


def _naechte(schlaf, puls):
    naechte = collections.defaultdict(dict)
    for g, stuecke in schlaf.items():
        je = collections.defaultdict(list)
        for a, b, phase in stuecke:
            je[(datetime.datetime.fromtimestamp(b, ZONE) + datetime.timedelta(hours=6)).date().isoformat()].append((a, b, phase))
        for tag, v in je.items():
            ganz = _vereinigt((a, b) for a, b, _ in v)
            dauer = sum(b - a for a, b in ganz)
            if dauer >= MINDESTSCHLAF:
                naechte[tag][g] = (dauer, ganz, v)
    for v in puls.values():
        v.sort()
    aus = []
    for tag, v in naechte.items():
        g = max(v, key=lambda x: v[x][0])
        dauer, ganz, stuecke = v[g]
        aus.append(("schlaf", tag, round(dauer / 3600, 2), g))
        for phase in ("schlaf_tief", "schlaf_rem"):
            s = sum(b - a for a, b in _vereinigt((a, b) for a, b, p in stuecke if p == phase))
            if s:
                aus.append((phase, tag, round(s / 3600, 2), g))
        p = puls.get(g, [])
        im_schlaf = [w for a, b in ganz for _, w in p[bisect.bisect_left(p, (a,)):bisect.bisect_right(p, (b, 999))]]
        if len(im_schlaf) >= 10:
            aus.append(("schlafpuls", tag, round(statistics.median(im_schlaf), 1), g))
    return aus


def _ekg(text):
    kopf = {z[0]: z[1] for z in csv.reader(io.StringIO(text[:2000])) if len(z) == 2}
    ergebnis = {"Sinus Rhythm": "Sinusrhythmus", "Atrial Fibrillation": "Zeichen von Vorhofflimmern"}.get(kopf.get("Classification"), kopf.get("Classification") or "ohne Ergebnis")
    return {"art": "untersuchung", "titel": "EKG mit der Apple Watch", "von": kopf.get("Recorded Date", "")[:10] or None, "status": ergebnis,
            "details": "Eine Ableitung, automatisch eingestuft. Ersetzt kein ärztliches EKG.", "bereich": "herz",
            "auffaellig": ergebnis != "Sinusrhythmus", "daten": _kurve(text, kopf)}


def _kurve(text, kopf):
    """Spannung in µV, auf rund 128 Werte je Sekunde gemittelt."""
    m = re.match(r"(\d+)", kopf.get("Sample Rate", ""))
    uv = [float(z.replace(",", ".")) for z in text.splitlines() if re.fullmatch(r"-?\d+(?:[.,]\d+)?", z.strip())]
    if not m or not uv:
        return None
    n = max(1, int(m[1]) // 128)
    return {"art": "ekg", "hz": int(m[1]) / n, "uv": [round(sum(uv[i:i + n]) / len(uv[i:i + n])) for i in range(0, len(uv), n)]}


def _hoertest(tag, punkte):
    zahl = lambda x: None if x is None else round(float(x))
    laut = [f"{f:g} Hz: links {zahl(l)}, rechts {zahl(r)}" for f, l, r in sorted(punkte) if max(zahl(l) or 0, zahl(r) or 0) > 25]
    return {"art": "untersuchung", "titel": "Hörtest mit den AirPods", "von": tag, "status": "über 25 dB bei einzelnen Tonhöhen" if laut else "unauffällig",
            "details": ("Hörschwelle in dB HL: " + "; ".join(laut) + ". " if laut else "") + "Selbsttest, ersetzt keine Messung beim Ohrenarzt.",
            "bereich": "ohren", "auffaellig": bool(laut), "daten": {"art": "hoertest", "punkte": [[f, zahl(l), zahl(r)] for f, l, r in sorted(punkte)]}}
