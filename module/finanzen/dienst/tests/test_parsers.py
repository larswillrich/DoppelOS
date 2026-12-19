from pathlib import Path

import pytest

from app import config, db, sync
from app.connectors import camt053, revolut_csv

FIX = Path(__file__).parent / "fixtures"


def test_camt053_parses_balances_and_splits_collective_entry():
    [st] = camt053.parse((FIX / "ubs_camt053_sample.xml").read_bytes())
    assert st.account.id == "CH9300762011623852957" and st.account.currency == "CHF"
    amounts = sorted(t.amount for t in st.transactions)
    assert amounts == [-1200.0, -150.0, 6000.0]          # pending entry skipped, batch split
    assert {t.counterparty for t in st.transactions} == {"Employer AG", "Landlord GmbH", "Swisscom"}
    clbd = [b for b in st.balances if b.type == "CLBD"][0]
    assert clbd.amount == 5650.0 and clbd.date == "2026-11-01"
    assert len({t.id for t in st.transactions}) == 3


def test_revolut_csv_nets_fees_skips_pending_and_keeps_identical_rows():
    sts = {s.account.id: s for s in revolut_csv.parse((FIX / "revolut_sample.csv").read_bytes())}
    chf = sts["revolut:current:CHF"]
    assert [t.amount for t in chf.transactions] == [500.0, -42.5, -42.5, -100.5]
    assert len({t.id for t in chf.transactions}) == 4
    assert sts["revolut:current:EUR"].transactions[0].amount == 104.0
    assert max(chf.balances, key=lambda b: b.date).amount == 314.5


@pytest.fixture
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "finance.db")
    monkeypatch.setattr(config, "ARCHIVE_DIR", tmp_path / "archive")
    monkeypatch.setattr(config, "INBOX_DIR", tmp_path / "inbox")
    monkeypatch.setattr(config, "WATCH_DIRS", [tmp_path / "inbox"])
    # never touch the real backup or the bank API from tests (values come from the developer's .env)
    monkeypatch.setattr(config, "BACKUP_PATH", None)
    monkeypatch.setattr(config, "ENABLE_BANKING_APP_ID", "")
    db.init()
    return tmp_path


def test_sync_imports_inbox_once(tmp_data):
    inbox = tmp_data / "inbox"
    for f in FIX.iterdir():
        (inbox / f.name).write_bytes(f.read_bytes())
    first = sync.run()
    assert first["new_transactions"] == 3 + 5
    second = sync.run()
    assert second["new_transactions"] == 0
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 8


def test_files_only_imports_statements_without_bank_api(tmp_data, monkeypatch):
    def no_api(*a, **k):
        raise AssertionError("bank API called")

    monkeypatch.setattr(sync, "sync_enable_banking", no_api)
    assert sync.run(files_only=True)["files"] == []
    (config.INBOX_DIR / "ubs.xml").write_bytes((FIX / "ubs_camt053_sample.xml").read_bytes())
    first = sync.run(files_only=True)
    assert first["files"][0]["status"] == "imported" and first["new_transactions"] > 0
    assert sync.run(files_only=True)["files"] == []


def test_ubs_pdf_text_parses_fee_rows_page_breaks_and_self_checks():
    from app.connectors import ubs_pdf
    text = (FIX / "ubs_pdf_sample.txt").read_text()
    [st] = ubs_pdf.parse_text(text)
    assert st.account.id == "CH9300762011623852957" and st.account.name == "UBS Household"
    assert [t.amount for t in st.transactions] == [3000.0, -214.85, -1535.15]
    assert st.transactions[0].counterparty == "EMPLOYER COMPANY SARL"
    assert st.transactions[1].counterparty == "UBS Switzerland AG"      # not eaten by header filter
    assert st.transactions[1].booking_date == "2026-09-29"
    assert st.transactions[1].description == "VIS1W OBJECTION TO UBS WITHIN 30 DAYS; direct debit"
    assert ubs_pdf.check(text) == {"rows": 3, "balance_chain_errors": 0, "expected_rows": 3,
                                   "totals_match": True, "ok": True}
