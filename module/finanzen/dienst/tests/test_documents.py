import json
from datetime import date, datetime, timedelta, timezone

import pytest

from app import config, db, documents, sync, wealth


@pytest.fixture
def conn(tmp_path, monkeypatch):
    for k, v in {"DATA_DIR": tmp_path, "DB_PATH": tmp_path / "finance.db", "ARCHIVE_DIR": tmp_path / "archive",
                 "INBOX_DIR": tmp_path / "inbox", "WATCH_DIRS": [tmp_path / "inbox"], "BACKUP_PATH": None}.items():
        monkeypatch.setattr(config, k, v)
    db.init()
    with db.connect() as c:
        yield c


def test_first_run_takes_nothing_then_only_new_files(conn):
    assert documents.pending(conn, ["a.pdf", "b.pdf"]) == {"paths": [], "first_run": 2}
    assert documents.pending(conn, ["a.pdf", "c.pdf"])["paths"] == ["c.pdf"]


def test_values_are_converted_and_never_overwrite(conn):
    a = wealth.save_asset(conn, {"kind": "securities", "name": "Depot", "currency": "CHF"})
    conn.execute("CREATE TABLE IF NOT EXISTS plan_settings (key TEXT PRIMARY KEY, value TEXT)")
    rate = wealth.fx(conn)["USD"]
    job = {"asset_id": a, "date": "2026-03-31", "parts": [{"value": 100, "currency": "CHF"}, {"value": 50, "currency": "usd"}]}
    today = date(2026, 4, 1)
    assert documents.store_values(conn, "x.pdf", [job], today)["stored"] == ["Depot 2026-03-31"]
    assert conn.execute("SELECT value FROM asset_values").fetchone()[0] == round(100 + 50 * rate, 2)
    again = documents.store_values(conn, "y.pdf", [{**job, "parts": [{"value": 1, "currency": "CHF"}]}], today)
    assert again["skipped"] and not again["stored"]
    bad = [{**job, "asset_id": 99}, {**job, "date": "2026-05-01"}, {**job, "date": "2026-02-28", "parts": [{"value": 1, "currency": "XXX"}]}]
    assert len(documents.store_values(conn, "z.pdf", bad, today)["errors"]) == 3


def test_opening_a_page_asks_the_bank_only_now_and_then(conn, monkeypatch):
    calls = []
    monkeypatch.setattr(sync, "run", lambda files_only=False: calls.append(files_only) or {"new_transactions": 0, "files": []})
    conn.commit()
    sync.refresh()
    for hours in (1, 4):
        at = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")
        conn.execute("DELETE FROM sync_runs")
        conn.execute("INSERT INTO sync_runs (started_at, finished_at, summary) VALUES (?,?,?)", (at, at, json.dumps({"apis": [{"status": "ok"}]})))
        conn.commit()
        sync.refresh()
    assert calls == [False, True, False]
