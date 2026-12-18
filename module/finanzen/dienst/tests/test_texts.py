import sqlite3

from app import texts


def _conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return conn


def test_german_versions_are_kept_apart_from_the_stored_text():
    conn = _conn()
    conn.execute("CREATE TABLE assets (name TEXT, institution TEXT, note TEXT)")
    conn.execute("INSERT INTO assets VALUES ('Rent deposit', 'Bank X', 'paid in full')")
    conn.execute("CREATE TABLE plan_settings (key TEXT, value TEXT)")
    conn.execute("INSERT INTO plan_settings VALUES ('sheet_findings', '[\"One finding\", \"12\"]')")
    assert texts.missing(conn) == ["Rent deposit", "Bank X", "paid in full", "One finding"]
    assert texts.save(conn, {"Rent deposit": "Mietkaution", " Bank X ": "Bank X", "paid in full": ""}) == 2
    texts.save(conn, {"Rent deposit": "Kaution"})
    assert texts.german(conn) == {"Rent deposit": "Kaution", "Bank X": "Bank X"}
    assert texts.missing(conn) == ["paid in full", "One finding"]
    assert conn.execute("SELECT name FROM assets").fetchone()[0] == "Rent deposit"


def test_no_tables_yet():
    assert texts.stored(_conn()) == []
