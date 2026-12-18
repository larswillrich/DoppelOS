import sqlite3
from datetime import date

from app import wealth as W


def _db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE accounts (id TEXT PRIMARY KEY, bank TEXT, name TEXT, iban TEXT, currency TEXT, source TEXT, last_synced TEXT);
        CREATE TABLE balances (account_id TEXT, date TEXT, type TEXT, amount REAL, currency TEXT);
        CREATE TABLE plan_settings (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO plan_settings VALUES ('eur_chf', '0.9');
        INSERT INTO accounts VALUES ('U', 'UBS', 'Household', 'CH1', 'CHF', 'pdf', '2026-11-27');
        INSERT INTO balances VALUES ('U', '2026-11-27', 'CLBD', 10000, 'CHF');
    """)
    return conn


def test_net_worth_counts_shares_debts_and_currencies():
    c = _db()
    p = W.save_asset(c, {"kind": "pension3a", "name": "3a"})
    W.add_value(c, p, "2026-11-23", 7000, "CHF")
    loan = W.save_asset(c, {"kind": "loan", "name": "Loan", "currency": "EUR", "share": 50})
    W.add_value(c, loan, "2025-12-31", 2000, "EUR")
    W.save_asset(c, {"kind": "crypto", "name": "Wallet"})  # no value yet
    o = W.overview(c, [{"account_id": "U", "date": "2026-11-27", "amount": 10000, "currency": "CHF"}], today=date(2026, 11, 27))
    t = o["totals"]
    assert t["pension"] == 7000 and t["liquid"] == 10000
    assert t["debts"] == 900          # 2000 EUR × 0.9 × 50 %
    assert t["net"] == 10000 + 7000 - 900
    assert o["missing"] == ["Wallet"] and o["stale"] == ["Loan"]
    assert o["history"][-1]["net"] == t["net"]
    assert o["history"][-2]["pension3a"] == 0   # 3a valued only from 23 Nov on


def test_holdings_can_set_the_valuation():
    c = _db()
    d = W.save_asset(c, {"kind": "securities", "name": "Depot"})
    W.set_holdings(c, d, "2026-10-31", [{"name": "A", "value": 100}, {"name": "B", "value": 50.5}], also_value="statement")
    a = W.overview(c, [], today=date(2026, 11, 1))["assets"][0]
    assert a["value"] == 150.5 and [h["name"] for h in a["holdings"]] == ["A", "B"]


def test_tax_pockets_count_but_are_earmarked():
    c = _db()
    c.executescript("""INSERT INTO accounts VALUES ('P', 'Revolut', 'Taxes 2026', NULL, 'CHF', 'api', '2026-11-27');
                       INSERT INTO balances VALUES ('P', '2026-11-27', 'ITAV', 3000, 'CHF');""")
    hist = [{"account_id": "U", "date": "2026-11-27", "amount": 10000, "currency": "CHF"},
            {"account_id": "P", "date": "2026-11-27", "amount": 3000, "currency": "CHF"}]
    o = W.overview(c, hist, today=date(2026, 11, 27))
    t = o["totals"]
    assert t["net"] == 13000 and t["earmarked"] == 3000 and t["net_free"] == 10000 and t["liquid"] == 10000
    assert {b["name"]: b["group"] for b in o["bank"]} == {"UBS · Household": "bank", "Revolut · Taxes 2026": "taxes"}
    assert o["history"][-1]["taxes"] == 3000 and o["history"][-1]["net_free"] == 10000


def test_multi_currency_depot_follows_rates_and_estimates_are_flagged():
    c = _db()
    d = W.save_asset(c, {"kind": "securities", "name": "Mixed"})
    W.add_value(c, d, "2026-10-31", 1000, "CHF", "estimate: purchases at cost")
    W.set_holdings(c, d, "2026-11-27", [{"name": "US", "value": 100, "currency": "USD"},
                                         {"name": "DE", "value": 100, "currency": "EUR"}])
    W.add_value(c, d, "2026-11-27", 999, "CHF", "statement")
    o = W.overview(c, [], today=date(2026, 11, 27))
    a = o["assets"][0]
    assert a["chf"] == round(100 * 0.80 + 100 * 0.9, 2) and not a["estimated"]
    assert o["history"][-2]["estimated"] == ["Mixed"] and o["history"][-1]["estimated"] == []


def test_positions_with_checkbox_off_are_listed_but_not_counted():
    c = _db()
    dep = W.save_asset(c, {"kind": "deposit", "name": "Old deposit"})
    W.add_value(c, dep, "2026-01-31", 5000, "CHF")
    W.save_asset(c, {"id": dep, "counted": False})
    W.set_account_counted(c, "U", False)
    o = W.overview(c, [{"account_id": "U", "date": "2026-11-27", "amount": 10000, "currency": "CHF"}], today=date(2026, 11, 27))
    assert o["totals"]["net"] == 0 and o["totals"]["liquid"] == 0
    assert [a["name"] for a in o["assets"] if not a["counted"]] == ["Old deposit"]
    assert [b["counted"] for b in W._bank_accounts(c, W.fx(c))] == [False]
    assert all(p["net"] == 0 for p in o["history"])
    W.save_asset(c, {"id": dep, "counted": True})
    W.set_account_counted(c, "U", True)
    o = W.overview(c, [{"account_id": "U", "date": "2026-11-27", "amount": 10000, "currency": "CHF"}], today=date(2026, 11, 27))
    assert o["totals"]["net"] == 15000 and o["history"][-1]["deposit"] == 5000
