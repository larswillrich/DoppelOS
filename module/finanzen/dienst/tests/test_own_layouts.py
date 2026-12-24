"""Own statement readers from DATA_DIR/statement_layouts; bank, names and amounts are invented."""
import pytest

from app import config, db, sync
from app.categories import categorize
from test_parsers import tmp_data  # noqa: F401

LAYOUT = '''
from app.models import Account, Balance, ParsedStatement, Transaction, stable_id

def recognises(text):
    return "Bank Beispiel" in text

def parse(text):
    if not check(text)["ok"]:
        raise ValueError("does not add up")
    rows = [line.split("|") for line in text.splitlines()[1:]]
    return [ParsedStatement(Account(id="B1", bank="Bank Beispiel", currency="EUR", name="Konto"),
        [Transaction(id=stable_id("B1", i), booking_date=d, amount=float(a), currency="EUR", counterparty=n, description=t)
         for i, (d, a, n, t) in enumerate(rows)],
        [Balance("2017-01-31", "CLBD", 540.0, "EUR"), Balance("2016-12-31", "CLBD", 0.0, "EUR", only_if_missing=True)])]

def check(text):
    return {"ok": "broken" not in text}
'''
TEXT = """Bank Beispiel
2017-01-02|-60|Beispiel Miete GmbH|Miete Nora Muster
2017-01-24|600|Beispiel Werke AG|Lohn"""


@pytest.fixture
def layout(tmp_data, monkeypatch):  # noqa: F811
    (tmp_data / "statement_layouts").mkdir()
    (tmp_data / "statement_layouts/beispiel.py").write_text(LAYOUT)
    monkeypatch.setattr(sync.ubs_pdf, "pdf_to_text", lambda data: data.decode()[5:])
    return tmp_data


def test_own_layout_is_used_for_pdf_statements(layout):
    (config.INBOX_DIR / "a.pdf").write_bytes(b"%PDF-" + TEXT.encode())
    (config.INBOX_DIR / "b.pdf").write_bytes(b"%PDF-" + TEXT.encode() + b" broken")
    ok, bad = sync.run(files_only=True)["files"]
    assert ok["kind"] == "own_layout:beispiel" and ok["new_transactions"] == 2 and ok["check"] == {"ok": True}
    assert bad["status"].startswith("error")            # refused as a whole
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 2


def test_weaker_balance_never_replaces_a_stored_one(layout):
    [st] = sync.own_layouts.load()[0][1].parse(TEXT)
    with db.connect() as conn:
        db.store_statement(conn, st, "x")
        conn.execute("UPDATE balances SET amount = 7")
        db.store_statement(conn, st, "x")
        assert dict(conn.execute("SELECT date, amount FROM balances").fetchall()) == {"2016-12-31": 7, "2017-01-31": 540}


def test_names_count_in_the_counterparty_only(monkeypatch):
    import re
    monkeypatch.setattr("app.categories.INTERNAL", re.compile("Nora Muster"))
    assert categorize("Beispiel Miete GmbH", "Miete Nora Muster", "own_layout:beispiel") == "external"
    assert categorize("Nora Muster", "Umbuchung", "own_layout:beispiel") == "internal"
    assert categorize("Beispiel Miete GmbH", "Miete Nora Muster", "other") == "internal"


def test_securities_loans_and_top_ups_on_german_statements():
    assert categorize("WP-ABRECHNUNG 1", "Effekten; Kauf WKN: 000000") == "savings"
    assert categorize("Beispielbank", "Auszahlung Konsumentenkredit") == "internal"
    assert categorize("REVOLUT - 1234") == "internal" and categorize("Revolutionary Cafe") == "external"
