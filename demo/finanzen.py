"""Erfundene Konten für die Demo: zwölf Monate Buchungen, Monatsplan, Vermögen und Lohn. Aufgerufen von demo.py mit dem Python der Finanz-App."""
import datetime, json, os, random, sys

sys.path.insert(0, os.getcwd())
from app import config, db, planner, salary, wealth  # noqa: E402

assert config.DATA_DIR.is_relative_to(os.path.expanduser("~")) and os.path.exists(os.path.expanduser("~/.doppelos-demo")), "nur für die Demo"
HEUTE, zufall = datetime.date.today(), random.Random(3)
HAUPT, ALLTAGSKONTO = "CH9300762011623852957", "demo-flinkbank-chf"
FIX = [(1, "Seeblick Verwaltung", "Miete Seeweg 1", -2150, "housing", "Rent"), (3, "Alpenkasse", "Prämie", -312.40, "insurance", "Health insurance"),
       (5, "Funk Telecom", "Internet", -59, "internet", "Internet"), (8, "VIAC", "Säule 3a", -588, None, None)]
ALLTAG = [("Coop", 38, 9), ("Migros", 52, 7), ("SBB", 24, 5), ("Restaurant Krone", 46, 4), ("Apotheke am Markt", 22, 1), ("Galaxus", 80, 2), ("Spotify", 13, 1), ("Kino Central", 19, 2)]


def monate(n):
    j, m = HEUTE.year, HEUTE.month
    for k in range(n - 1, -1, -1):
        jj, mm = divmod(j * 12 + m - 1 - k, 12)
        yield jj, mm + 1


db.init()
with db.connect() as c:
    planner.init(c)
    wealth.init(c)
    salary.init(c)
    for konto, bank, name in ((HAUPT, "Nordbank", "Privatkonto"), (ALLTAGSKONTO, "Flinkbank", "Flinkbank CHF")):
        c.execute("INSERT INTO accounts VALUES (?,?,?,?,?,?,?)", (konto, bank, name, konto if bank == "Nordbank" else None, "CHF", "demo", db.now_iso()))
    stand, nr = {HAUPT: 6200.0, ALLTAGSKONTO: 900.0}, 0

    def buchen(konto, tag, betrag, wer, was):
        global nr
        if tag > HEUTE:
            return
        nr += 1
        stand[konto] += betrag
        c.execute("INSERT INTO transactions (id, account_id, booking_date, value_date, amount, currency, counterparty, description, source, imported_at) VALUES (?,?,?,?,?,'CHF',?,?,'demo',?)",
                  (f"demo-{nr}", konto, tag.isoformat(), tag.isoformat(), round(betrag, 2), wer, was, db.now_iso()))

    for j, m in monate(13):
        d = lambda t: datetime.date(j, m, t)  # noqa: E731
        for t, wer, was, betrag, *_ in FIX:
            buchen(HAUPT, d(t), betrag, wer, was)
        buchen(HAUPT, d(25), 7120, "Nordlicht Design AG", "Salary payment")
        buchen(HAUPT, d(26), -2600, "Nora Muster", "To Flinkbank")
        buchen(ALLTAGSKONTO, d(26), 2600, "Nora Muster", "From Nordbank")
        for wer, mittel, anzahl in ALLTAG:
            for _ in range(anzahl):
                buchen(ALLTAGSKONTO, d(zufall.randint(1, 28)), -round(mittel * zufall.uniform(0.6, 1.5), 2), wer, "Card payment")
        if m == 2:
            buchen(HAUPT, d(14), -268, "Nordstern Versicherung", "Hausrat und Haftpflicht")
        salary.upsert(c, {"month": f"{j}-{m:02d}", "kind": "main", "payer": "Nordlicht Design AG", "currency": "CHF", "gross": 8400, "net": 7120, "origin": "Demo"})
        for konto in stand:
            c.execute("INSERT OR REPLACE INTO balances VALUES (?,?,?,?,?)", (konto, min(d(28), HEUTE).isoformat(), "CLBD", round(stand[konto], 2), "CHF"))
    for m in range(1, 10):
        salary.upsert(c, {"month": f"2020-{m:02d}", "kind": "main", "payer": "Papierwerk GmbH", "currency": "CHF", "gross": 6100, "net": 5230, "origin": "Demo"})

    planner.save_item(c, {"kind": "income", "section": "Income", "name": "Salary", "amount": 7120, "account": "main", "match": "Nordlicht"})
    for _, wer, _, betrag, bereich, name in FIX:
        if bereich:
            planner.save_item(c, {"kind": "monthly", "section": bereich, "name": name, "amount": -betrag, "account": "main", "match": wer})
    planner.save_item(c, {"kind": "saving", "section": "savings", "name": "Pillar 3a", "amount": 588, "account": "main", "months": ",".join(map(str, range(1, 13))), "match": "VIAC"})
    planner.save_item(c, {"kind": "periodic", "section": "insurance", "name": "Household insurance", "amount": 268, "account": "main", "months": "2", "match": "Nordstern"})
    planner.save_item(c, {"kind": "monthly", "section": "subscriptions", "name": "Music", "amount": 13, "account": "spending", "match": "Spotify"})
    planner.save_item(c, {"kind": "transfer", "section": "transfers", "name": "To Flinkbank", "amount": 2600, "account": "spending", "match": "To Flinkbank", "match_account": HAUPT})
    for art, name, wo, wert, schritt in (("pension3a", "Säule 3a", "Weitblick Vorsorge", 24800, 620), ("pension2", "Pensionskasse", "Nordlicht Design AG", 61200, 900), ("securities", "ETF-Depot", "Muster Kantonalbank", 15300, 240), ("deposit", "Mietkaution", "Muster Kantonalbank", 6450, 0)):
        a = wealth.save_asset(c, {"kind": art, "name": name, "institution": wo})
        for k, (j, m) in enumerate(monate(12)):
            wealth.add_value(c, a, min(datetime.date(j, m, 28), HEUTE).isoformat(), round(wert + schritt * k * zufall.uniform(0.9, 1.1)), "CHF", "Demo")
    c.execute("INSERT OR REPLACE INTO plan_settings VALUES ('roles', ?)",
              (json.dumps({"main": {"label": "Nordbank", "account_id": HAUPT}, "spending": {"label": "Flinkbank"}}),))
    db.recategorize(c)
print("Finanzen angelegt")
