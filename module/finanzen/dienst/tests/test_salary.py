import sqlite3

import pytest

from app import salary as S

OWN = """
                         PAYSLIP JUNE 2025                                  Muster Max
Monthly salary                                                                      10'000.00
Performance bonus                                                                    5'000.00
referral bonus Erika Beispiel, 1st tranche                                           1'000.00
Total gross salary                                                                  16'000.00
Net salary credited                                                                 12'345.60
"""

OWN_LAYOUT = '''
import re
from app.salary import AMOUNT, MONTHS_EN, amount

def read(text):
    m = re.search(r"PAYSLIP ([A-Z]+) (\\d{4})", text)
    if not m:
        return None
    rows = [(n, amount(a)) for n, a in re.findall(r"^([A-Za-z].*?)\\s{2,}" + AMOUNT + "$", text, re.M)]
    return {"month": f"{m[2]}-{MONTHS_EN[m[1]]:02d}", "payer": "Gamma Ltd", "gross": rows[-2][1], "net": rows[-1][1],
            "lines": rows[:-2]}
'''

SWISS = """
 Beispiel (Schweiz) AG
 Lohnblatt
 Januar 2023
 100 Monatslohn                                   1.00          7'000.00      7'000.00
 211 Bonusauszahlung 4. Quartal 2022              1.00          9'000.00      9'000.00
 212 Akontozahlung Bonus                          1.00          1'500.00      1'500.00
 500 BRUTTOLOHN                                                              17'500.00
 610 AHV-Beitrag                            17'500.00         5.30 %           -927.50
 800 NETTOLOHN                                                               14'200.00
"""


def _db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE plan_settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("INSERT INTO plan_settings VALUES ('eur_chf', '0.9')")
    S.init(conn)
    return conn


def test_own_layout_splits_salary_and_one_off_bonuses(tmp_path, monkeypatch):
    monkeypatch.setattr(S.config, "DATA_DIR", tmp_path)
    with pytest.raises(ValueError):
        S.parse_payslip(OWN)
    (tmp_path / "payslip_layouts").mkdir()
    (tmp_path / "payslip_layouts/gamma.py").write_text(OWN_LAYOUT)
    main, *extras = S.parse_payslip(OWN, "slip.pdf")
    assert main["month"] == "2025-06" and main["payer"] == "Gamma Ltd"
    assert main["gross"] == 10000.00 and main["net"] == 12345.60
    assert {(x["label"], x["gross"]) for x in extras} == {("Performance bonus", 5000.0), ("Referral bonus", 1000.0)}
    assert S.parse_payslip(SWISS)[0]["payer"] == "Beispiel (Schweiz) AG"      # the built-in layout still works


def test_swiss_payslip_keeps_the_monthly_bonus_advance_in_the_salary():
    main, bonus = S.parse_payslip(SWISS)
    assert main["month"] == "2023-01" and main["payer"] == "Beispiel (Schweiz) AG"
    assert main["gross"] == 8500.00 and main["net"] == 14200.00
    assert bonus["label"] == "Performance bonus" and bonus["gross"] == 9000.00


def test_unknown_layout_is_refused():
    with pytest.raises(ValueError):
        S.parse_payslip("some other pdf")


def test_payslip_replaces_its_employer_and_estimates_but_not_other_employers():
    c = _db()
    S.upsert(c, {"month": "2023-01", "kind": "main", "payer": "Beispiel (Schweiz) AG", "currency": "CHF", "gross": 1, "net": 1,
                 "status": "estimated"})
    S.upsert(c, {"month": "2023-01", "kind": "main", "payer": "Gamma", "currency": "CHF", "gross": 5000, "net": 4000})
    S.replace_month(c, "2023-01", S.parse_payslip(SWISS))
    rows = {(r["payer"], r["label"]): r["gross"] for r in S.entries(c)}
    assert rows == {("Beispiel (Schweiz) AG", "Salary"): 8500.00, ("Beispiel (Schweiz) AG", "Performance bonus"): 9000.00,
                    ("Gamma", "Salary"): 5000}


def test_upsert_validates():
    c = _db()
    for bad in ({"month": "2023-13"}, {"month": "2023-01", "kind": "x"}, {"month": "2023-01", "kind": "main", "payer": ""},
                {"month": "2023-01", "kind": "main", "payer": "A", "currency": "USD"},
                {"month": "2023-01", "kind": "main", "payer": "A", "currency": "CHF"}):
        with pytest.raises(ValueError):
            S.upsert(c, bad)


def test_overview_converts_and_tracks_jobs():
    c = _db()

    def add(m, payer, cur, g, n, kind="main", label=None, status="actual"):
        S.upsert(c, {"month": m, "kind": kind, "payer": payer, "label": label, "currency": cur, "gross": g, "net": n,
                     "status": status})

    add("2015-11", "BAFÖG", "EUR", 600, 600)
    add("2015-12", "BAFÖG", "EUR", 600, 600)
    add("2015-12", "Uni", "EUR", 400, 380, kind="extra", label="Side job")
    add("2016-01", "Alpha", "EUR", 3000, 2000)
    add("2016-02", "Alpha", "EUR", 3000, 2000)
    add("2016-02", "Alpha", "EUR", 1000, None, kind="extra", label="Performance bonus")
    add("2026-01", "Beta/Schweiz", "CHF", 9000, 7000)
    add("2026-02", "Beta Schweiz +Gamma", "CHF", 9000, 7000, status="estimated")
    add("2026-03", "Gamma", "CHF", 10000, 8000)

    o = S.overview(c, "CHF")
    names = [(p["name"], p["start"], p["end"], p["kind"]) for p in o["phases"]]
    assert ("BAFÖG", "2015-11", "2015-12", "main") in names
    assert ("Uni", "2015-12", "2015-12", "extra") in names          # side job of another payer
    assert ("Beta Schweiz", "2026-01", "2026-02", "main") in names   # '/' spelling and handover month stay with Beta
    assert not any(n == "Alpha" and k == "extra" for n, *_, k in names)  # own bonus is no extra job
    y16 = next(y for y in o["years"] if y["year"] == 2016)
    assert y16["gross"] == pytest.approx(7000 * 1.090)               # EUR → CHF with the 2016 average
    y15 = next(y for y in o["years"] if y["year"] == 2015)
    assert y15["grant_gross"] == pytest.approx(1200 * 1.068) and y15["main_gross"] == 0
    y26 = next(y for y in o["years"] if y["year"] == 2026)
    assert y26["gross"] == 28000 and y26["estimated_months"] == 1     # CHF stays CHF
    assert o["kpis"]["current_employer"] == "Gamma" and o["kpis"]["actual_until"] == "2026-03"

    e = S.overview(c, "EUR")
    assert next(y for y in e["years"] if y["year"] == 2026)["gross"] == pytest.approx(28000 / 0.9)  # app setting
    assert e["rates"]["2026"] == 0.9
