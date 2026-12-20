"""Kilometer-Kontingent geleaster Fahrzeuge: Kilometerstände sammeln und mit dem Kontingent aus dem Leasingvertrag vergleichen.

Kontingent, Laufzeit, Beginn, Mehrkilometerpreis und Anfangsstand kommen aus den Eigenschaften im Knowledge Graph (Leasingvertrag und
Fahrzeug), nichts davon steht im Code. Kilometerstände kommen aus dem Vertrag (Anfangsstand), von Hand (Leitstand, MCP) und vom Tesla-Anschluss
(höchstens einmal am Tag beim Öffnen der Seite und bei jeder Live-Abfrage im MCP «tesla»). Sie liegen lokal in KILOMETER_DB, nie im Drive betrieben;
die nächtliche Sicherung kopiert sie nach _System/Mobilitaet/.

Plan: Das Kontingent verteilt sich auf die Monate der Laufzeit, im Sommer um «sommer_weniger» Prozent weniger (z.B. weil dann ein
Zweirad fährt), im Winter entsprechend mehr; über die ganze Laufzeit bleibt die Summe gleich.

    python kilometer.py --sichern     Sicherung nach _System/Mobilitaet/kilometer-backup.sqlite
"""
import datetime as dt, json, os, re, sqlite3, sys

KILOMETER_DB = os.path.expanduser(os.environ.get("DOPPELOS_KILOMETER") or "~/.local/share/doppelos/mobilitaet/kilometer.sqlite")
SOMMER = {4: .5, 5: 1, 6: 1, 7: 1, 8: 1, 9: .5}          # Anteil «Sommer» je Kalendermonat
SOMMER_STANDARD = 25
TESLA_ABSTAND_H = 20                                      # Tesla rechnet jede Abfrage ab: höchstens so oft von selbst
MEILE = 1.609344


def _db():
    os.makedirs(os.path.dirname(KILOMETER_DB), exist_ok=True)
    c = sqlite3.connect(KILOMETER_DB, timeout=10)
    c.execute("""CREATE TABLE IF NOT EXISTS staende(fahrzeug TEXT NOT NULL, zeit TEXT NOT NULL, km REAL NOT NULL, quelle TEXT NOT NULL,
                 notiz TEXT, PRIMARY KEY(fahrzeug, zeit, quelle))""")
    c.execute("CREATE TABLE IF NOT EXISTS werte(schluessel TEXT PRIMARY KEY, wert TEXT)")
    return c


def wert(schluessel, vorgabe=None):
    with _db() as c:
        r = c.execute("SELECT wert FROM werte WHERE schluessel=?", (schluessel,)).fetchone()
    return json.loads(r[0]) if r else vorgabe


def wert_setzen(schluessel, w):
    with _db() as c:
        c.execute("INSERT OR REPLACE INTO werte VALUES(?,?)", (schluessel, json.dumps(w)))


def stand_speichern(fahrzeug, km, quelle, zeit=None, notiz=None):
    """fahrzeug: "id:<Graph-id>" oder "vin:<Fahrgestellnummer>". zeit: ISO-Datum oder -Zeitpunkt (Standard: jetzt)."""
    km = float(km)
    if not 0 <= km < 2_000_000:
        raise ValueError("Kilometerstand unplausibel")
    zeit = (zeit or dt.datetime.now().isoformat(timespec="minutes"))[:16]
    dt.datetime.fromisoformat(zeit)
    with _db() as c:
        c.execute("INSERT OR REPLACE INTO staende VALUES(?,?,?,?,?)", (fahrzeug, zeit, round(km, 1), quelle, notiz))
    return {"fahrzeug": fahrzeug, "zeit": zeit, "km": round(km, 1), "quelle": quelle}


def stand_loeschen(fahrzeug, zeit, quelle):
    with _db() as c:
        return c.execute("DELETE FROM staende WHERE fahrzeug=? AND zeit=? AND quelle=? AND quelle!='tesla'", (fahrzeug, zeit, quelle)).rowcount


def staende(schluessel):
    with _db() as c:
        return [{"zeit": z, "km": k, "quelle": q, "notiz": n, "fahrzeug": f} for f, z, k, q, n in c.execute(
            f"SELECT fahrzeug, zeit, km, quelle, notiz FROM staende WHERE fahrzeug IN ({','.join('?' * len(schluessel))}) ORDER BY zeit",
            list(schluessel))]


# ---------------------------------------------------------------- Vertragsdaten aus dem Graph
def _zahl(s):
    m = re.search(r"(\d{1,3}(?:[’'.\s]\d{3})+|\d+)(?:[.,](\d+))?", s or "")
    if not m:
        return None
    return float(re.sub(r"\D", "", m.group(1)) + ("." + m.group(2) if m.group(2) else ""))


def _datum(s):
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s or "") or re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s or "")
    if not m:
        return None
    y, mo, d = (m.groups() if len(m.group(1)) == 4 else (m.group(3), m.group(2), m.group(1)))
    try:
        return dt.date(int(y), int(mo), int(d))
    except ValueError:
        return None


def _suche(eig, muster, art):
    for e in eig:
        if re.search(muster, e["name"], re.I):
            v = art(str(e["wert"]))
            if v:
                return v
    return None


def vertragsdaten(eig_vertrag, eig_fahrzeug):
    """Kontingent aus den Eigenschaften (Liste {name, wert}) oder None."""
    km_jahr = _suche(eig_vertrag, r"fahrleistung|laufleistung|kilometer.*jahr|km.*(jahr|year)|mileage", _zahl)
    monate = _suche(eig_vertrag, r"^(laufzeit|vertragsdauer|dauer)\b(?!ende)", lambda s: _zahl(s) if re.search(r"monat|month", s, re.I) else None)
    beginn = _suche(eig_vertrag, r"übernahme|uebernahme|leasingbeginn|vertragsbeginn|^beginn|auslieferung", _datum)
    ende = _suche(eig_vertrag, r"laufzeitende|vertragsende|leasingende|^ende", _datum)
    if not km_jahr or not (beginn or ende) or not (monate or (beginn and ende)):
        return None
    if beginn and ende and not monate:
        monate = round((ende - beginn).days / 30.44)
    if not beginn:
        beginn = _plus_monate(ende, -int(monate))
    if not ende:
        ende = _plus_monate(beginn, int(monate))
    return {"km_jahr": km_jahr, "laufzeit_monate": int(monate), "beginn": beginn.isoformat(), "ende": ende.isoformat(),
            "kontingent": round(km_jahr * monate / 12),
            "mehrkm_chf": _suche(eig_vertrag, r"mehrkilometer|mehr-km|excess", lambda s: _zahl(re.sub(r"^\D*?(\d+[.,]\d+).*$", r"\1", s))),
            "km_start": _suche(eig_fahrzeug, r"kilometerstand.*(vertrag|übernahme|uebernahme|leasing|auslieferung|beginn)", _zahl)}


def _plus_monate(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    tag = min(d.day, [31, 29 if (d.year + y) % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m])
    return dt.date(d.year + y, m + 1, tag)


# ---------------------------------------------------------------- Plan
def _monate(beginn, ende):
    """[(JJJJ-MM, von, bis)] mit Tagesgrenzen innerhalb [beginn, ende)."""
    aus, d = [], dt.date(beginn.year, beginn.month, 1)
    while d < ende:
        n = _plus_monate(d, 1)
        aus.append((d.strftime("%Y-%m"), max(d, beginn), min(n, ende)))
        d = n
    return aus


def _faktor(monat, prozent):
    return 1 - prozent / 100 * SOMMER.get(int(monat[5:]), 0)


def _km_bei(punkte, t):
    """Kilometerstand zum Zeitpunkt t (datetime) linear zwischen Ablesungen; None vor der ersten oder nach der letzten."""
    if not punkte or t < punkte[0][0] or t > punkte[-1][0]:
        return None
    for (t0, k0), (t1, k1) in zip(punkte, punkte[1:]):
        if t0 <= t <= t1:
            return k0 + (k1 - k0) * ((t - t0).total_seconds() / max(1, (t1 - t0).total_seconds()))
    return punkte[-1][1]


def plan(vertrag, ablesungen, sommer_weniger=SOMMER_STANDARD, heute=None):
    heute = heute or dt.date.today()
    b, e = dt.date.fromisoformat(vertrag["beginn"]), dt.date.fromisoformat(vertrag["ende"])
    tage = lambda a, z: max(0, (z - a).days)
    ms = _monate(b, e)
    gewicht = {m: tage(a, z) * _faktor(m, sommer_weniger) for m, a, z in ms}
    summe = sum(gewicht.values()) or 1
    kont = vertrag["kontingent"]
    budget = {m: kont * g / summe for m, g in gewicht.items()}
    t = lambda d: dt.datetime.combine(d, dt.time())
    punkte = sorted({(dt.datetime.fromisoformat(a["zeit"]), a["km"]) for a in ablesungen})
    if vertrag.get("km_start") is not None and not any(p[0].date() <= b for p in punkte):
        punkte.insert(0, (t(b), vertrag["km_start"]))
    punkte = [p for i, p in enumerate(punkte) if i == 0 or p[1] >= punkte[i - 1][1]]     # Zähler läuft nie rückwärts
    start = _km_bei(punkte, t(b)) if punkte else None
    letzte = punkte[-1] if punkte else None
    monate = []
    for m, a, z in ms:
        x = {"monat": m, "budget": round(budget[m]), "tage": tage(a, z)}
        if start is not None and letzte and t(a) <= letzte[0]:
            k0, k1 = _km_bei(punkte, t(a)), _km_bei(punkte, min(t(z), letzte[0]))
            if k0 is not None and k1 is not None:
                x["gefahren"] = round(k1 - k0)
                x["laufend"] = t(z) > letzte[0]
        monate.append(x)
    erlaubt_bis = lambda d: sum(budget[m] * (tage(a, min(z, d)) / max(1, tage(a, z))) for m, a, z in ms if a < d)
    aus = {**vertrag, "sommer_weniger": sommer_weniger, "monate": monate, "heute": heute.isoformat()}
    if start is None or not letzte:
        aus["hinweis"] = "Noch kein Kilometerstand bei Vertragsbeginn. Bitte einen Stand eintragen."
        return aus
    stand_d = letzte[0].date()
    gefahren = letzte[1] - start
    erlaubt = erlaubt_bis(min(stand_d, e))
    vergangen = sum(tage(a, min(z, stand_d)) * _faktor(m, sommer_weniger) for m, a, z in ms if a < stand_d)
    rest_gewicht = sum(tage(max(a, stand_d), z) * _faktor(m, sommer_weniger) for m, a, z in ms if z > stand_d)
    aus.update({"stand": {"zeit": letzte[0].isoformat(timespec="minutes"), "km": letzte[1]}, "km_beginn": round(start),
                "gefahren": round(gefahren), "erlaubt_bis_stand": round(erlaubt), "puffer": round(erlaubt - gefahren),
                "rest_km": round(kont - gefahren), "tage_seit_beginn": tage(b, stand_d), "tage_rest": tage(stand_d, e)})
    rest = kont - gefahren
    aktuell = next((m for m, a, z in ms if a <= heute < z), None)
    if aktuell and rest_gewicht > 0:      # Rest so verteilen, dass es bis zum Ende aufgeht, mit derselben Saison
        aus["empfehlung_monat"] = round(rest * tage(max(dict((m, a) for m, a, z in ms)[aktuell], stand_d), dict((m, z) for m, a, z in ms)[aktuell])
                                        * _faktor(aktuell, sommer_weniger) / rest_gewicht)
        aus["empfehlung_schnitt"] = round(rest / max(1, tage(stand_d, e)) * 30.44)
    if aus["tage_seit_beginn"] >= 14 and vergangen > 0:
        tempo = gefahren / vergangen       # km je «Saisontag»
        prog = gefahren + tempo * rest_gewicht
        aus.update({"prognose_ende": round(prog), "prognose_mehr_km": round(prog - kont),
                    "prognose_kosten": round(max(0, prog - kont) * vertrag["mehrkm_chf"]) if vertrag.get("mehrkm_chf") else None})
    else:
        aus["prognose_hinweis"] = "Prognose ab 14 Tagen Fahrdaten"
    kurve, d = [], b
    while d <= e:                          # kumuliert: erlaubt (Plan) und gefahren, wöchentlich
        p = {"datum": d.isoformat(), "erlaubt": round(erlaubt_bis(d))}
        k = _km_bei(punkte, t(d))
        if k is not None:
            p["gefahren"] = round(k - start)
        kurve.append(p)
        d += dt.timedelta(days=7)
    kurve.append({"datum": e.isoformat(), "erlaubt": kont})
    aus["kurve"] = kurve
    aus["punkte"] = [{"datum": p[0].isoformat(timespec="minutes"), "gefahren": round(p[1] - start)} for p in punkte if p[0].date() >= b]
    return aus


# ---------------------------------------------------------------- für die Seite und die Tools
def _vin(eig):
    return next((m.group(0) for e in eig for m in [re.search(r"\b[A-HJ-NPR-Z0-9]{17}\b", str(e["wert"]))] if m), None)


def plaene(db, fahrzeuge, eigenschaften, heute=None):
    """fahrzeuge: Liste aus mobilitaet.fahrzeuge(); eigenschaften(id, typ) → alle Eigenschaften. Je laufendem Leasing mit Kontingent ein Plan."""
    prozent = wert("sommer_weniger", SOMMER_STANDARD)
    aus = []
    for f in fahrzeuge:
        if f.get("rolle") != "fahrzeug" or (f.get("zeit") or {}).get("status") == "ehemalig":
            continue
        eig_f = eigenschaften(f["id"], "Objekt")
        for v in f["vertraege"]:
            z = v.get("zeit") or {}
            if v["typ"] != "Vertrag" or v["art"] != "finanzierung" or z.get("art") == "angebot" or z.get("status") not in ("aktuell", "endet_bald"):
                continue
            vd = vertragsdaten(eigenschaften(v["id"], "Vertrag"), eig_f)
            if not vd:
                continue
            vin = _vin([e for e in eig_f if re.search(r"fahrgestell|vin|chassis", e["name"], re.I)])
            schluessel = [f"id:{f['id']}"] + ([f"vin:{vin}"] if vin else [])
            abl = staende(schluessel)
            p = plan(vd, abl, prozent, heute)
            p.update({"fahrzeug": {"id": f["id"], "name": f["name"], "form": f.get("form")}, "vertrag": {"id": v["id"], "name": v["name"]},
                      "vin": vin, "ablesungen": abl[-8:][::-1], "tesla_versuch": wert("tesla_versuch")})
            aus.append(p)
            break
    return aus


def tesla_auffrischen(erzwingen=False):
    """Kilometerstand vom Tesla holen, wenn der letzte Versuch über TESLA_ABSTAND_H Stunden her ist (oder erzwingen).
    Weckt das Auto nie: schläft es, bleibt es beim letzten Stand. Liefert eine kurze Meldung."""
    try:
        import mobilitaet as MO
        if not MO.tesla_eingerichtet():
            return {"ok": False, "meldung": "Tesla-Zugang nicht eingerichtet"}
    except Exception:
        return {"ok": False, "meldung": "Tesla-Zugang nicht verfügbar"}
    letzt = wert("tesla_versuch") or {}
    if not erzwingen and letzt.get("zeit") and dt.datetime.now() - dt.datetime.fromisoformat(letzt["zeit"]) < dt.timedelta(hours=TESLA_ABSTAND_H):
        return {"ok": True, "meldung": "zuletzt abgefragt " + letzt["zeit"], "uebersprungen": True}
    jetzt = dt.datetime.now().isoformat(timespec="minutes")
    try:
        import tesla_api as T
        t = T.Tesla()
        gesichert = []
        for a in t.holen("/api/1/vehicles").get("response") or []:
            if a.get("state") != "online":
                continue
            try:
                d = t.holen(f"/api/1/vehicles/{a['vin']}/vehicle_data", {"endpoints": "vehicle_state"}).get("response") or {}
            except T.TeslaFehler as e:
                if e.code == 408:
                    continue
                raise
            km = (d.get("vehicle_state") or {}).get("odometer")
            if km:
                gesichert.append(stand_speichern(f"vin:{a['vin']}", km * MEILE, "tesla"))
        m = {"zeit": jetzt, "ok": True, "meldung": f"{len(gesichert)} Stand gespeichert" if gesichert else "Auto schläft, kein neuer Stand"}
    except Exception as e:
        m = {"zeit": jetzt, "ok": False, "meldung": str(e)[:200]}
    wert_setzen("tesla_versuch", m)
    return m


def sichern():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "wissen"))
    from pfade import SYSTEM
    if not os.path.exists(KILOMETER_DB):
        return
    ziel = os.path.join(SYSTEM, "Mobilitaet", "kilometer-backup.sqlite")
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    tmp = ziel + ".neu"
    with _db() as q, sqlite3.connect(tmp) as z:
        q.backup(z)
    os.replace(tmp, ziel)
    print("Kilometerstände gesichert:", ziel)


if __name__ == "__main__":
    if "--sichern" in sys.argv:
        sichern()
