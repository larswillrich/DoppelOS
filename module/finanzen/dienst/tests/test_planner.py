import sqlite3
from datetime import date

from app import planner as P


def _item(months, amount=120.0):
    return {"months": months, "amount": amount}


def test_reserve_accrues_between_due_months():
    # yearly in March: in November 8 of 12 months have passed since the last payment
    assert round(P._reserve_share(_item("3"), None, date(2026, 11, 22)), 2) == 80.0
    # quarterly 3,6,9,12: in November 2 of 3 months since September
    assert round(P._reserve_share(_item("3,6,9,12"), None, date(2026, 11, 22)), 2) == 80.0
    # due this month → no reserve, it is an open bill instead
    assert P._reserve_share(_item("11"), None, date(2026, 11, 22)) == 0.0


def _db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE accounts (id TEXT PRIMARY KEY, bank TEXT, name TEXT, iban TEXT, currency TEXT, source TEXT, last_synced TEXT);
        CREATE TABLE transactions (id TEXT PRIMARY KEY, account_id TEXT, booking_date TEXT, value_date TEXT, amount REAL,
            currency TEXT, counterparty TEXT, description TEXT, reference TEXT, status TEXT, source TEXT,
            imported_at TEXT, category TEXT, counterparty_iban TEXT);
        CREATE TABLE balances (account_id TEXT, date TEXT, type TEXT, amount REAL, currency TEXT);
        CREATE TABLE merchant_categories (merchant TEXT PRIMARY KEY, category TEXT NOT NULL);
        INSERT INTO accounts VALUES ('U', 'Muster Bank', 'x', 'CH1', 'CHF', 'pdf', '2026-11-20');
        INSERT INTO balances VALUES ('U', '2026-11-20', 'CLBD', 5000, 'CHF');
        INSERT INTO transactions (id, account_id, booking_date, amount, currency, counterparty, description, category)
        VALUES ('1', 'U', '2026-10-26', -2000, 'CHF', 'Landlord AG', '', 'external'),
               ('2', 'U', '2026-11-03', -50, 'CHF', 'Telco', '', 'external'),
               ('3', 'U', '2026-10-24', 8000, 'CHF', 'Employer', 'salary payment', 'external');
    """)
    P.init(conn)
    P.save_item(conn, {"kind": "income", "name": "Salary", "amount": 8000, "account": "main", "match": "salary payment"})
    P.save_item(conn, {"kind": "monthly", "name": "Rent", "amount": 2000, "account": "main", "match": "landlord"})
    P.save_item(conn, {"kind": "monthly", "name": "Phone", "amount": 50, "account": "main", "match": "telco"})
    P.save_item(conn, {"kind": "periodic", "name": "Yearly", "amount": 120, "account": "main", "months": "3"})
    return conn


def test_before_salary_the_cycle_still_counts_end_of_last_month_bookings():
    # 22 Nov, salary (24 Oct) not yet repeated: November cycle runs 24 Oct - 23 Nov, rent of 26 Oct is November's
    conn = _db()
    t = P.overview(conn, today=date(2026, 11, 22))["today"]
    assert t["cycle_month"] == "2026-11" and t["cycle_start"] == "2026-10-24"
    assert t["open_bills"] == []
    assert t["reserve_now"] == 80.0
    assert t["transferable_now"] == 5000 - 80 - 500
    assert not t["salary_open"]


def test_after_salary_day_the_next_cycle_starts_and_early_month_bills_are_open_again():
    # 27 Nov, statement only up to 20 Nov: the December cycle has begun, phone paid 3 Nov belongs to November
    conn = _db()
    o = P.overview(conn, today=date(2026, 11, 27))
    t = o["today"]
    assert t["cycle_month"] == "2026-12" and t["cycle_start"] == "2026-11-24" and t["statement_date"] == "2026-11-20"
    assert [b["name"] for b in t["open_bills"]] == ["Phone", "Rent"]
    assert not any(b["paid"] for b in t["main_bills_this_month"])
    assert t["reserve_now"] == 90.0
    assert t["transferable_now"] == 5000 - 2050 - 90 - 500
    assert t["salary_open"] and t["transferable_after_salary"] == t["transferable_now"] + 8000
    # forecast: salary 24 Nov, rent 26 Nov, phone 3 Dec – each once per cycle
    names = [(e["date"], e["name"]) for e in o["forecast"]["events"]]
    assert ("2026-11-24", "Salary") in names and ("2026-11-26", "Rent") in names and ("2026-12-03", "Phone") in names
    assert sum(1 for _, n in names if n == "Rent") == 2  # December and January cycle


def test_booking_on_salary_day_or_later_counts_for_next_cycle():
    conn = _db()
    conn.execute("""INSERT INTO transactions (id, account_id, booking_date, amount, currency, counterparty, description,
                    category) VALUES ('4', 'U', '2026-11-24', 8000, 'CHF', 'Employer', 'salary payment', 'external'),
                    ('5', 'U', '2026-11-26', -2000, 'CHF', 'Landlord AG', '', 'external')""")
    t = P.overview(conn, today=date(2026, 11, 27))["today"]
    assert not t["salary_open"]
    assert [b["name"] for b in t["open_bills"]] == ["Phone"]


def test_periodic_month_shifts_when_booked_after_salary_day():
    c = P.Cycle(date(2026, 11, 27), 23, [])
    assert c.months_of({"months": "10", "typical_day": 26}) == [11]   # electricity booked 26 Oct is November's
    assert c.months_of({"months": "11", "typical_day": 11}) == [11]
    assert c.months_of({"months": "12", "typical_day": 28}) == [1]


def test_late_salary_does_not_push_earlier_bookings_back_into_the_old_cycle():
    c = P.Cycle(date(2026, 11, 28), 24, ["2026-10-23", "2026-11-27"])
    assert c.start == date(2026, 11, 24) and c.month == (2026, 12)
    assert c.total([("2026-11-25", 941.25), ("2026-11-23", 7258.0)]) == 941.25


def test_transfers_to_own_accounts_are_told_apart_by_iban():
    conn = _db()
    conn.execute("""INSERT INTO transactions (id, account_id, booking_date, amount, currency, counterparty, counterparty_iban)
                    VALUES ('a', 'R', '2026-11-25', -556, 'EUR', 'Me', 'DE89370400440532013000'),
                           ('b', 'R', '2026-11-25', -55.15, 'EUR', 'Me', 'CH9300762011623852957')""")
    P.save_item(conn, {"kind": "transfer", "name": "To bank A", "account": "A", "match": r"^DE\d\d37040044"})
    P.save_item(conn, {"kind": "monthly", "name": "To bank B", "amount": 55.15, "currency": "EUR", "account": "spending",
                       "match": r"^CH\d\d00762011"})
    items = {i["name"]: i for i in P.overview(conn, today=date(2026, 11, 27))["items"]}
    assert items["To bank A"]["actual"]["this_month"] == 556
    assert items["To bank B"]["actual"]["this_month"] == 55.15 and items["To bank B"]["paid_this_month"]


def test_main_account_is_where_the_salary_arrives():
    conn = _db()
    t = P.overview(conn, today=date(2026, 11, 20))["today"]
    assert t["main_balance"] == 5000            # no account set: the salary account is found from the bookings


def test_old_plans_with_bank_names_become_roles():
    conn = _db()
    conn.execute("UPDATE plan_items SET account = 'UBS'")
    conn.execute("INSERT INTO plan_items (kind, name, amount, account) VALUES ('card', 'Streaming', 10, 'UBS card')")
    conn.execute("UPDATE accounts SET bank = 'UBS'")
    d = P.overview(conn, today=date(2026, 11, 20))
    assert {i["account"] for i in d["items"]} == {"main", "main card"}
    assert d["roles"]["main"] == "UBS" and d["roles"]["spending"] == "Everyday account"
    assert P.roles(conn)["main"]["account_id"] == "U"


def test_monthly_pension_payment_is_a_group_of_its_own_and_no_reserve():
    conn = _db()
    P.save_item(conn, {"kind": "monthly", "section": "Pension", "name": "Pension account", "amount": 600, "account": "main"})
    P.save_item(conn, {"kind": "saving", "section": "Pension", "name": "Pension once a year", "amount": 1200, "account": "main", "months": "12"})
    o = P.overview(conn, today=date(2026, 11, 22))
    amounts = {g["key"]: g["amount"] for g in o["groups"]["groups"]}
    assert amounts["pension"] == 600 and amounts["annual"] == 110
    assert "Pension account" not in [r["name"] for r in o["today"]["reserve_items"]]
