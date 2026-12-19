"""Newly filed documents: payslips go into the salary history, statements of assets into wealth.

Called by the filing run (module/finanzen/belege.py), which finds the files and has a model read statements; everything
that touches the database happens here. Each file is looked at once (table documents_seen). Existing values are never
overwritten: a date that already has a value for an asset keeps it.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from . import backup, config, db, salary, wealth

SCHEMA = "CREATE TABLE IF NOT EXISTS documents_seen (path TEXT PRIMARY KEY, at TEXT NOT NULL, result TEXT NOT NULL)"


def init(conn) -> None:
    conn.execute(SCHEMA)


def mark(conn, path: str, result: str) -> None:
    init(conn)
    conn.execute("INSERT OR REPLACE INTO documents_seen VALUES (?, ?, ?)", (path, db.now_iso(), result))


def pending(conn, paths: list[str]) -> dict:
    """Paths not looked at yet. On the very first run everything there counts as seen (it was entered by hand)."""
    init(conn)
    seen = {r[0] for r in conn.execute("SELECT path FROM documents_seen")}
    if not seen:
        for p in paths:
            mark(conn, p, "existing")
        return {"paths": [], "first_run": len(paths)}
    return {"paths": [p for p in paths if p not in seen], "first_run": 0}


def payslip(conn, path: str, root: str) -> dict:
    out = salary.import_payslip(conn, (Path(root) / path).read_bytes(), Path(path).name)
    mark(conn, path, f"payslip {out['month']}")
    return out


def assets(conn) -> list[dict]:
    wealth.init(conn)
    return [dict(r) for r in conn.execute("""SELECT a.id, a.kind, a.name, a.institution, a.currency, MAX(v.date) AS last_date
        FROM assets a LEFT JOIN asset_values v ON v.asset_id = a.id WHERE a.active = 1 GROUP BY a.id ORDER BY a.id""")]


def store_values(conn, path: str, values: list[dict], today: date | None = None) -> dict:
    """values: [{asset_id, date, parts: [{value, currency}], holdings: [...]}]; parts are summed in the asset's currency."""
    wealth.init(conn)
    known, rates = {a["id"]: a for a in assets(conn)}, wealth.fx(conn)
    stored, skipped, errors = [], [], []
    for v in values:
        try:
            a = known[int(v["asset_id"])]
            day = date.fromisoformat(v["date"])
            if day > (today or date.today()):
                raise ValueError(f"date {day} is in the future")
            if not v["parts"]:
                raise ValueError("no amount")
            if conn.execute("SELECT 1 FROM asset_values WHERE asset_id = ? AND date = ?", (a["id"], day.isoformat())).fetchone():
                skipped.append(f"{a['name']} {day}")
                continue
            total = sum(float(p["value"]) * rates[p["currency"].upper()] for p in v["parts"]) / rates[a["currency"].upper()]
            wealth.add_value(conn, a["id"], day.isoformat(), round(total, 2), a["currency"], f"Document {path}")
            if v.get("holdings"):
                wealth.set_holdings(conn, a["id"], day.isoformat(), v["holdings"])
            stored.append(f"{a['name']} {day}")
        except (KeyError, ValueError, TypeError) as e:
            errors.append(f"{v.get('asset_id')}: {type(e).__name__} {e}")
    return {"stored": stored, "skipped": skipped, "errors": errors}


def run(job: dict) -> dict:
    """One job from the filing run: {"action": pending | payslip | assets | values | seen, …}."""
    db.init()
    action = job["action"]
    with db.connect() as conn:
        if action == "pending":
            watched = [str(d) for d in config.WATCH_DIRS]       # statements there are read by sync.scan_watch_dirs
            paths = [p for p in job["paths"] if str((Path(job["root"]) / p).parent) not in watched]
            return pending(conn, paths)
        if action == "assets":
            return {"assets": assets(conn)}
        if action == "payslip":
            out = payslip(conn, job["path"], job["root"])
        elif action == "values":
            out = store_values(conn, job["path"], job["values"])
            mark(conn, job["path"], "; ".join(out["stored"]) or "nothing to store")
        elif action == "seen":
            mark(conn, job["path"], job.get("result") or "nothing to store")
            return {"ok": True}
        else:
            raise ValueError(f"unknown action {action}")
    backup.backup()
    return out
