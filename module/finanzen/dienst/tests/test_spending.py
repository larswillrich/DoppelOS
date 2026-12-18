import sqlite3
from datetime import date, timedelta

import pytest

from app import spending as S


def _row(d, amount, cp, desc="", category="external"):
    return {"id": f"{d}{cp}{amount}", "booking_date": d, "amount": amount, "counterparty": cp,
            "description": desc, "category": category}


def test_merchant_key_drops_store_numbers_and_references():
    assert S.merchant_key("Coop-4120 Musterdorf") == S.merchant_key("COOP-4120 MUSTERDORF") == "coop musterdorf"
    assert S.merchant_key("Easyjet     000k1abc2d") == "easyjet"
    assert S.merchant_key(None, "Sbb Easyride") == "sbb easyride"


def test_rules():
    cases = {
        ("Coop-4120 Musterdorf", ""): "groceries",
        ("Coop-1234 Musterdorf Rest.", ""): "restaurants",
        ("Sbb Easyride", ""): "transport",
        ("Bkg*hotel At Booking.c", ""): "travel",
        ("Swissintair 1234567890123", ""): "travel",
        ("Alpenkasse Grundversicherungen AG", "e-banking payment order"): "insurance",
        ("Steueramt Musterdorf", ""): "taxes",
        ("Openai *chatgpt Subscr", ""): "subscriptions",
        ("Uber   *one Membership", ""): "subscriptions",
        ("UBS Switzerland AG", "VIS1W OBJECTION TO UBS WITHIN 30 DAYS; direct debit"): "credit_card",
        ("Balance closing of service prices", None): "bank_fees",
        ("Some Unknown Shop", ""): "other",
    }
    for (cp, desc), want in cases.items():
        assert S.rule_category(cp, desc, -10) == want, cp
    assert S.rule_category("ACME SA", "salary payment", 5000) == "income"
    assert S.rule_category("Somebody", "credit", 100) == "income"


def test_own_rules_join_the_built_in_ones(tmp_path, monkeypatch):
    (tmp_path / "merchant_rules.json").write_text('{"rules": {"leisure": ["hausboot"]}, "fallback": {"subscriptions": ["probeabo"]}}')
    monkeypatch.setattr(S.config, "DATA_DIR", tmp_path)
    rules, fallback = (dict(x) for x in S._with_own())
    assert rules["leisure"].search("Hausboot Nord") and rules["leisure"].search("Kino") and fallback["subscriptions"].search("Probeabo")
    (tmp_path / "merchant_rules.json").write_text('{"rules": {"nonsense": ["x"]}}')
    with pytest.raises(ValueError):
        S._with_own()


def test_own_assignment_wins_and_refunds_net_out():
    conn = sqlite3.connect(":memory:")
    S.set_override(conn, "my landlord", "housing")
    rows = S.classify([
        _row("2026-01-01", -2000, "My Landlord"),
        _row("2026-01-05", -500, "Sanitas"),
        _row("2026-01-20", 200, "Sanitas"),           # refund
        _row("2026-01-25", 6000, "ACME SA", "salary payment"),
        _row("2026-01-26", -300, "Anna", category="family"),
    ], S.overrides(conn))
    assert [r["spend_category"] for r in rows] == ["housing", "insurance", "insurance", "income", "family"]
    out = S.analyse(rows, "2026-01-01", "2026-01-31", rows, "2026-01-31")
    cats = {c["key"]: c for c in out["categories"]}
    assert cats["insurance"]["net"] == 300
    assert out["totals"]["income"] == 6000
    assert out["totals"]["spending"] == 2600
    assert out["kinds"]["fixed"] == 2300


def test_recurring_finds_subscriptions_but_not_groceries():
    start = date(2025, 1, 3)
    rows = []
    for i in range(12):
        d = (start + timedelta(days=30 * i)).isoformat()
        rows.append(_row(d, -20 if i < 6 else -23, "Streamflix"))          # monthly, price went up
        rows.append(_row(d, -(40 + i * 7), "Coop-1234 Town"))              # monthly-ish but amount varies a lot
    for i in range(3):
        rows.append(_row((start + timedelta(days=365 * i)).isoformat(), -150, "Car Insurance AG"))
    rows += [_row((start + timedelta(days=30 * i)).isoformat(), -9.9, "Old Gym") for i in range(4)]  # cancelled
    S.classify(rows, {})
    rec = {r["merchant"]: r for r in S.recurring(rows, "2026-01-10")}
    assert "coop town" not in rec
    assert rec["streamflix"]["interval"] == "monthly" and rec["streamflix"]["active"]
    assert rec["streamflix"]["price_change"] == 15.0
    assert rec["car insurance ag"]["interval"] == "yearly" and rec["car insurance ag"]["annual"] == 150
    assert rec["old gym"]["active"] is False
