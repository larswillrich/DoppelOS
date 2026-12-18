"""German versions of the texts stored in the database: plan items and their notes, findings, positions, salary notes.

The stored text stays as it is (amount checks and the money flow read it); the pages only show the German version when the
language is German (static/sprache.js). A text without a German version is shown as stored.
New texts: `python -m app.cli texts` lists what is missing, `python -m app.cli texts <file.json>` stores {"text": "German"}.
"""
import json

_TABLE = "CREATE TABLE IF NOT EXISTS texts_de (source TEXT PRIMARY KEY, de TEXT NOT NULL)"


def german(conn) -> dict[str, str]:
    conn.execute(_TABLE)
    return {r[0]: r[1] for r in conn.execute("SELECT source, de FROM texts_de")}


def save(conn, pairs: dict[str, str]) -> int:
    conn.execute(_TABLE)
    rows = [(k.strip(), v.strip()) for k, v in pairs.items() if k.strip() and v.strip()]
    conn.executemany("INSERT INTO texts_de (source, de) VALUES (?, ?) ON CONFLICT (source) DO UPDATE SET de = excluded.de", rows)
    return len(rows)


def stored(conn) -> list[str]:
    """Every distinct own text the pages show, in page order."""
    found: list[str | None] = []
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    for table, columns in {"plan_items": ("name", "note", "sheet_value"), "assets": ("name", "institution", "note"),
                           "asset_values": ("source",), "salary_entries": ("label", "note")}.items():
        for column in columns if table in tables else ():
            found += [r[0] for r in conn.execute(f"SELECT {column} FROM {table} ORDER BY rowid")]
    if "plan_settings" in tables:
        settings = dict(conn.execute("SELECT key, value FROM plan_settings WHERE key IN ('sheet_findings', 'sheet_source')").fetchall())
        found += json.loads(settings.get("sheet_findings") or "[]") + [settings.get("sheet_source")]
    return list(dict.fromkeys(t.strip() for t in found if t and any(c.isalpha() for c in t)))


def missing(conn) -> list[str]:
    known = german(conn)
    return [t for t in stored(conn) if t not in known]
