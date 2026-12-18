"""Finanzdaten (Kontostände, Umsätze, Lohn) aus der lokalen Finanz-App (dienst/, PersonalAccountManager) – nur lesend.

Die Bankdaten bleiben in ~/.local/share/PersonalAccountManager/finance.db (lokal, nicht im Drive; Sicherung in _System/Finanzen/). Dieses Modul liest sie
read-only und verknüpft sie zur Abfragezeit mit dem Knowledge Graph (Konto per IBAN, Zahlungsempfänger per Name).
Pfad überschreibbar mit der Umgebungsvariable FINANZ_DB.
"""
import datetime, os, re, sqlite3, statistics
from collections import defaultdict

import graph as G
from pfade import E, EINSTELLUNGEN, HAUPTPERSON, MODULE

FINANZ_DB = os.path.expanduser(os.environ.get("FINANZ_DB", "~/.local/share/PersonalAccountManager/finance.db"))

def _name(n, kurz=False):
    """Muster für einen Namen, Vornamen mit Leerzeichen oder Bindestrich; kurz: auch «Anna M» (so zeigen ihn manche Banken)."""
    teile = [re.escape(t) for t in re.split(r"[\s-]+", n) if t]
    if len(teile) < 2:
        return r"(?!)"
    ganz, erster, letzter = "[ -]".join(teile), teile[0], teile[-1]
    return rf"{ganz}|{erster} ({letzter[0]}\b|{letzter})" if kurz else f"{ganz}|^{erster} {letzter}"


# Umbuchungen zwischen eigenen Konten/Pockets, Währungswechsel, Krypto-Käufe: weder Einnahme noch Ausgabe.
INTERN = re.compile(r"^(To|From) [A-Z]{3}\b|^Exchanged (to|from)\b|^Top-Up by\b|^Revolut\*\*|"
                    r"pocket|^Transfer (to|from) (savings|vault)|" + _name(HAUPTPERSON), re.I)
# Überweisungen innerhalb der Familie (z.B. Partnerin → gemeinsame Steuer-Pockets): getrennt ausweisen, nicht als Einkommen.
FAMILIE = re.compile(os.environ.get("FINANZ_FAMILIE") or "|".join(_name(n, kurz=True) for n in EINSTELLUNGEN["profil"]["haushalt"]) or r"(?!)", re.I)
# Allgemeine Wörter, die keinen Zahlungsempfänger identifizieren (sonst falsche Graph-Treffer)
STOPP = {"www", "help", "trip", "mobile", "schweiz", "suisse", "schweizerische", "group", "zurich", "zuerich", "werke",
         "versorgung", "balance", "closing", "service", "price", "premium", "repricing", "copy", "plan", "rest", "take",
         "away", "grill", "world", "store", "shop", "online", "payment", "card", "bank", "gmbh", "hauptb", "hauptbahnhof"}


def verfuegbar():
    return MODULE["finanzen"] and os.path.exists(FINANZ_DB)


def _db():
    db = sqlite3.connect(f"file:{FINANZ_DB}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def ist_intern(gegenpartei, beschreibung=None):
    return bool(INTERN.search(gegenpartei or "") or INTERN.search(beschreibung or ""))


# Massgeblich ist die Spalte transactions.category, die PersonalAccountManager setzt (Regeln + Namen dort in .env).
# Die Muster oben sind nur Rückfall für Datenbanken ohne diese Spalte.
_KAT = {"internal": "intern", "family": "familie", "external": "extern", "savings": "sparen"}
FLUSS = ("extern", "familie")   # zählt als Einnahme/Ausgabe (Familie hat getrennte Finanzen, ist nur markiert)


def _kat(row):
    k = row["category"] if "category" in row.keys() else None
    return _KAT.get(k) or kategorie(row["counterparty"] if "counterparty" in row.keys() else row["gegenpartei"],
                                    row["description"] if "description" in row.keys() else row["beschreibung"])


def kategorie(gegenpartei, beschreibung=None):
    if ist_intern(gegenpartei, beschreibung):
        return "intern"
    if FAMILIE.search(gegenpartei or "") or FAMILIE.search(beschreibung or ""):
        return "familie"
    return "extern"


def _graph_konto(gdb, iban):
    """Konto-Entität im Graph über die IBAN (Alias id:<IBAN>)."""
    k = G.norm_id(iban or "")
    if not (gdb and k):
        return None
    r = gdb.execute("SELECT e.id, e.name FROM g_aliases a JOIN g_entities e ON e.id=a.entity_id WHERE a.alias=?",
                    ("id:" + k,)).fetchone()
    return {"id": r[0], "name": r[1]} if r else None


def _graph_partner(gdb, gegenpartei):
    """Bester Graph-Treffer (Organisation/Vertrag/Person) für einen Zahlungsempfänger, über das prägnanteste Wort."""
    if not gdb:
        return None
    woerter = [w for w in G.norm(gegenpartei).split() if len(w) >= 4 and not w.isdigit() and w not in STOPP]
    for w in woerter[:2]:
        t = G.find_entities(gdb, w, limit=10)
        # nur ganze Wörter: "rice" darf nicht "Patrice" treffen
        t = [x for x in t if x["typ"] in ("Organisation", "Vertrag", "Person") and w in G.norm(x["name"]).split()]
        if t:
            return {"id": t[0]["id"], "name": t[0]["name"], "typ": t[0]["typ"]}
    return None


def kontostaende(gdb=None, mit_null=False):
    """Neuester Saldo je Konto, mit Graph-Entität (falls per IBAN gefunden)."""
    with _db() as db:
        rows = db.execute("""
            SELECT a.id, a.bank, a.name, a.iban, a.currency, a.last_synced,
                   (SELECT amount FROM balances b WHERE b.account_id=a.id ORDER BY date DESC LIMIT 1) saldo,
                   (SELECT date FROM balances b WHERE b.account_id=a.id ORDER BY date DESC LIMIT 1) saldo_datum,
                   (SELECT MAX(booking_date) FROM transactions t WHERE t.account_id=a.id) letzte_buchung
              FROM accounts a ORDER BY a.bank, a.currency, a.name""").fetchall()
    treffer = {r["id"]: _graph_konto(gdb, r["iban"]) for r in rows}
    # Konten ohne IBAN-Treffer (Revolut-Pockets, CHF-Konto mit Schweizer Empfangs-IBAN): Graph-Konto derselben Bank
    je_bank = {r["bank"]: treffer[r["id"]] for r in rows if treffer[r["id"]]}
    out = []
    for r in rows:
        if not mit_null and (r["saldo"] or 0) == 0:
            continue
        g = treffer[r["id"]] or je_bank.get(r["bank"])
        out.append({"konto_id": r["id"], "bank": r["bank"], "name": r["name"], "waehrung": r["currency"],
                    "saldo": r["saldo"], "saldo_stand": r["saldo_datum"], "letzte_buchung": r["letzte_buchung"],
                    "art": "Pocket" if ":pocket:" in r["id"] else "Konto",
                    "graph": g, "graph_zuordnung": ("IBAN" if treffer[r["id"]] else "Bank") if g else None})
    return out


def daten_stand():
    """Wie aktuell die Bankdaten sind, je Bank: letzte Buchung und letzter Abgleich (Auszüge oder Bankschnittstelle)."""
    if not verfuegbar():
        return {"verfuegbar": False}
    with _db() as db:
        rows = db.execute("""SELECT a.bank, MAX(t.booking_date), MAX(a.last_synced) FROM accounts a
                             LEFT JOIN transactions t ON t.account_id=a.id GROUP BY a.bank ORDER BY a.bank""").fetchall()
    return {bank: {"letzte_buchung": buchung, "letzter_abgleich": abgleich} for bank, buchung, abgleich in rows}


def umsaetze(suche=None, konto=None, von=None, bis=None, min_betrag=None, max_betrag=None, nur_extern=False, anzahl=50):
    """Umsätze filtern. suche: Teilstring in Gegenpartei/Beschreibung (mehrere Wörter = alle müssen vorkommen)."""
    sql = ["""SELECT t.booking_date datum, t.amount betrag, t.currency waehrung, t.counterparty gegenpartei,
                     t.description beschreibung, a.bank, a.name konto, t.account_id konto_id, t.*
                FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE 1=1"""]
    p = []
    for w in (suche or "").split():
        sql.append("AND (t.counterparty LIKE ? OR t.description LIKE ?)")
        p += [f"%{w}%", f"%{w}%"]
    if konto:
        sql.append("AND (t.account_id LIKE ? OR a.name LIKE ? OR a.bank LIKE ?)")
        p += [f"%{konto}%"] * 3
    if von:
        sql.append("AND t.booking_date >= ?"); p.append(von)
    if bis:
        sql.append("AND t.booking_date <= ?"); p.append(bis + "-99" if len(bis) < 10 else bis)
    if min_betrag is not None:
        sql.append("AND ABS(t.amount) >= ?"); p.append(min_betrag)
    if max_betrag is not None:
        sql.append("AND ABS(t.amount) <= ?"); p.append(max_betrag)
    sql.append("ORDER BY t.booking_date DESC")
    with _db() as db:
        rows = []
        for r in db.execute(" ".join(sql), p):
            d = {k: r[k] for k in ("datum", "betrag", "waehrung", "gegenpartei", "beschreibung", "bank", "konto", "konto_id")}
            d["kategorie"] = _kat(r)
            rows.append(d)
    if nur_extern:
        rows = [r for r in rows if r["kategorie"] != "intern"]
    summe = defaultdict(float)
    for r in rows:
        summe[r["waehrung"]] += r["betrag"]
    return {"treffer": len(rows), "summe": {k: round(v, 2) for k, v in summe.items()}, "umsaetze": rows[:anzahl]}


def _buchungen(db, seit, waehrung, kat=FLUSS):
    kat = (kat,) if isinstance(kat, str) else kat
    return [r for r in db.execute(
        """SELECT * FROM transactions WHERE booking_date >= ? AND currency = ? ORDER BY booking_date""", (seit, waehrung))
        if _kat(r) in kat]


def monatsuebersicht(monate=12, waehrung=None):
    waehrung = waehrung or E.region()["waehrung"]
    """Einnahmen/Ausgaben je Monat über alle Konten (ohne interne Umbuchungen), plus grösste Ausgabenposten."""
    seit = (datetime.date.today().replace(day=1) - datetime.timedelta(days=31 * (monate - 1))).replace(day=1).isoformat()
    with _db() as db:
        rows = _buchungen(db, seit, waehrung)
        fam = _buchungen(db, seit, waehrung, "familie")
        spar = _buchungen(db, seit, waehrung, "sparen")
    m = defaultdict(lambda: {"einnahmen": 0.0, "ausgaben": 0.0, "familie": 0.0, "gespart": 0.0})
    for r in fam:
        m[r["booking_date"][:7]]["familie"] += r["amount"]
    for r in spar:
        m[r["booking_date"][:7]]["gespart"] -= r["amount"]
    gegen = defaultdict(float)
    for r in rows:
        k = r["booking_date"][:7]
        if r["amount"] > 0:
            m[k]["einnahmen"] += r["amount"]
        else:
            m[k]["ausgaben"] += -r["amount"]
            gegen[r["counterparty"] or r["description"] or "?"] += -r["amount"]
    monate_out = [{"monat": k, "einnahmen": round(v["einnahmen"], 2), "ausgaben": round(v["ausgaben"], 2),
                   "saldo": round(v["einnahmen"] - v["ausgaben"], 2),
                   "gespart": round(v["gespart"], 2), "davon_familie_netto": round(v["familie"], 2)} for k, v in sorted(m.items())]
    top = sorted(gegen.items(), key=lambda x: -x[1])[:15]
    return {"waehrung": waehrung, "seit": seit, "hinweis": "ohne Umbuchungen zwischen eigenen Konten/Pockets, Währungswechsel, Krypto-Käufe und Rückbuchungen; "
                       "Familie (getrennte Finanzen) zählt als Einnahme/Ausgabe, davon_familie_netto zeigt den Anteil; "
                       "gespart = Ansparungen (Säule 3a, Mietkaution), nicht in den Ausgaben",
            "monate": monate_out, "groesste_ausgaben_nach_empfaenger": [{"empfaenger": k, "summe": round(v, 2)} for k, v in top]}


def _schluessel(gegenpartei):
    return re.sub(r"\s+", " ", re.sub(r"[\d*#]+", " ", (gegenpartei or "").lower())).strip()


def wiederkehrende(gdb=None, monate=13, waehrung=None):
    waehrung = waehrung or E.region()["waehrung"]
    """Regelmässige Zahlungen (Abos, Prämien, Miete …): gleicher Empfänger, in ≥3 Monaten, Betrag weitgehend konstant,
    höchstens ~2× pro Monat. Mit Graph-Treffer (Vertrag/Organisation), damit Prämien mit Policen abgeglichen werden können."""
    seit = (datetime.date.today() - datetime.timedelta(days=31 * monate)).isoformat()
    with _db() as db:
        rows = [r for r in _buchungen(db, seit, waehrung) if r["amount"] < 0]
    grp = defaultdict(list)
    for r in rows:
        grp[_schluessel(r["counterparty"] or r["description"])].append(r)
    out = []
    for k, rs in grp.items():
        monats = {r["booking_date"][:7] for r in rs}
        betraege = [-r["amount"] for r in rs]
        if len(monats) < 3 or len(rs) > 2.2 * len(monats):
            continue
        med = statistics.median(betraege)
        if med <= 0 or statistics.pstdev(betraege) / med > 0.2:
            continue
        name = rs[-1]["counterparty"] or rs[-1]["description"]
        rhythmus = "monatlich" if len(monats) >= 0.7 * min(monate, _monate_seit(rs[0]["booking_date"])) else "unregelmässig/quartalsweise"
        out.append({"empfaenger": name, "betrag_typisch": round(med, 2), "anzahl": len(rs), "monate": len(monats),
                    "rhythmus": rhythmus, "zuletzt": rs[-1]["booking_date"], "erste": rs[0]["booking_date"],
                    "pro_jahr_geschaetzt": round(sum(betraege) / max(1, _monate_seit(rs[0]["booking_date"])) * 12, 2),
                    "graph": _graph_partner(gdb, name)})
    return sorted(out, key=lambda x: -x["pro_jahr_geschaetzt"])


def _monate_seit(datum):
    d = datetime.date.fromisoformat(datum)
    t = datetime.date.today()
    return max(1, (t.year - d.year) * 12 + t.month - d.month + 1)


def zahlungen_fuer_entitaet(gdb, eid, anzahl=12):
    """Für Entitäten im Graph: Konto → Saldo + letzte Umsätze; Organisation/Vertrag/Person → Zahlungen an/von ihr."""
    e = gdb.execute("SELECT typ, name, attrs FROM g_entities WHERE id=?", (eid,)).fetchone()
    if not e or not verfuegbar():
        return None
    typ, name, attrs = e
    if typ == "Konto":
        for k in kontostaende(gdb, mit_null=True):
            if k["graph"] and k["graph"]["id"] == eid:
                return {"konto": k, "letzte_umsaetze": umsaetze(konto=k["konto_id"], anzahl=anzahl)["umsaetze"]}
        return None
    if typ not in ("Organisation", "Vertrag", "Person"):
        return None
    # Name des Vertragspartners bzw. der Organisation als Suchwort (prägnantestes Wort mit ≥4 Zeichen)
    woerter = [w for w in G.norm(name).split() if len(w) >= 4 and not w.isdigit()]
    for w in woerter[:3]:
        r = umsaetze(suche=w, von=(datetime.date.today() - datetime.timedelta(days=730)).isoformat(), anzahl=anzahl, nur_extern=True)
        if r["treffer"]:
            return {"suchwort": w, "hinweis": "Zuordnung über den Namen – bei allgemeinen Wörtern prüfen.", **r}
    return None


def status_text(gdb=None):
    """Kurzer Finanzblock für ziele_und_status(): Salden, letzte 3 Monate, grösste wiederkehrende Zahlungen."""
    if not verfuegbar():
        return ""
    L = ["## Finanzen (aus PersonalAccountManager, live)"]
    total = defaultdict(float)
    for k in kontostaende(gdb):
        total[k["waehrung"]] += k["saldo"] or 0
        L.append(f"- {k['bank']} · {k['name']} ({k['art']}): {k['waehrung']} {k['saldo']:,.2f} (Stand {k['saldo_stand']})".replace(",", "'"))
    L.append("- Summe: " + ", ".join(f"{c} {v:,.2f}".replace(",", "'") for c, v in total.items()))
    mu = monatsuebersicht(3)
    for m in mu["monate"]:
        L.append((f"- {m['monat']}: Einnahmen {m['einnahmen']:,.0f} · Ausgaben {m['ausgaben']:,.0f} · Saldo {m['saldo']:,.0f} CHF"
                  + (f" · gespart {m['gespart']:,.0f}" if m["gespart"] else "")).replace(",", "'"))
    w = wiederkehrende(gdb)[:8]
    if w:
        L.append("- Grösste wiederkehrende Zahlungen: " + "; ".join(
            f"{x['empfaenger']} ~{x['betrag_typisch']:.0f} ({x['rhythmus']})" for x in w))
    L.append("- Details: kontostaende(), umsaetze(), monatsuebersicht(), wiederkehrende_zahlungen()")
    return "\n".join(L)


def lohnverlauf():
    """Lohn und Zusätzliches (Bonus, Nebenerwerb …) je Jahr und Arbeitgeber aus der Gehaltsseite der Finanz-App, nur lesend.
    Angebot für das Modul Karriere. Beträge bleiben in ihrer Währung. Rückgabe: {"jahre": [...], "letzter_monat": {...}} oder
    {"jahre": []}, wenn die Finanz-App noch keinen Lohn kennt."""
    if not verfuegbar():
        return {"jahre": [], "hinweis": "Finanz-App ohne Daten"}
    with _db() as db:
        try:
            zeilen = db.execute("""SELECT month, kind, payer, label, currency, gross, net, status FROM salary_entries
                                   WHERE status != 'planned' ORDER BY month""").fetchall()
        except sqlite3.OperationalError:
            return {"jahre": [], "hinweis": "Noch keine Lohndaten"}
    jahre = {}
    for z in zeilen:
        k = (z["month"][:4], z["payer"], z["currency"])
        j = jahre.setdefault(k, {"jahr": k[0], "arbeitgeber": k[1], "waehrung": k[2], "lohn_brutto": 0.0, "zusatz_brutto": 0.0,
                                 "netto": 0.0, "monate": set(), "geschaetzt": False, "zusaetze": defaultdict(float)})
        brutto = z["gross"] or 0
        if z["kind"] == "main":
            j["lohn_brutto"] += brutto
            j["monate"].add(z["month"])
        else:
            j["zusatz_brutto"] += brutto
            j["zusaetze"][z["label"] or "Zusatz"] += brutto
        j["netto"] += z["net"] or 0
        j["geschaetzt"] |= z["status"] == "estimated"
    aus = []
    for j in jahre.values():
        aus.append({**j, "monate": len(j["monate"]), "zusaetze": {k: round(v, 2) for k, v in j["zusaetze"].items()},
                    **{k: round(j[k], 2) for k in ("lohn_brutto", "zusatz_brutto", "netto")}})
    haupt = [z for z in zeilen if z["kind"] == "main" and z["gross"]]
    letzter = dict(haupt[-1]) if haupt else None
    return {"jahre": sorted(aus, key=lambda x: (x["jahr"], x["arbeitgeber"])),
            "letzter_monat": letzter and {"monat": letzter["month"], "arbeitgeber": letzter["payer"], "waehrung": letzter["currency"],
                                          "brutto": letzter["gross"], "netto": letzter["net"]}}
