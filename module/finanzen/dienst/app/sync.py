"""One-click sync: pull every configured source into the local database."""

from __future__ import annotations

import json
import shutil
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import backup, config, db
from .connectors import camt053, enable_banking, own_layouts, revolut_csv, ubs_pdf

FILE_SUFFIXES = {".xml", ".zip", ".csv", ".pdf"}
MAX_FILE_BYTES = 50 * 1024 * 1024
SKIPPED = "skipped (not a recognised statement)"


def detect_and_parse(data: bytes):
    """Return (kind, statements, notes) — kind is None if the file is not a bank statement."""
    if data[:5] == b"%PDF-":
        text = ubs_pdf.pdf_to_text(data)
        if ubs_pdf.looks_like_ubs_transactions(text):
            return "ubs_pdf", ubs_pdf.parse_text(text), {"check": ubs_pdf.check(text)}
        for kind, layout in own_layouts.load():
            if layout.recognises(text):
                return kind, layout.parse(text), {"check": layout.check(text)}
        return None, [], {}
    if data[:2] == b"PK":
        statements = camt053.parse_file(data)
        return ("camt053", statements, {}) if statements else (None, [], {})
    if camt053.looks_like_camt053(data):
        return "camt053", camt053.parse(data), {}
    if revolut_csv.looks_like_revolut_csv(data):
        return "revolut_csv", revolut_csv.parse(data), {}
    return None, [], {}


def import_bytes(conn, data: bytes, filename: str) -> dict:
    sha = db.sha256_bytes(data)
    if db.file_already_imported(conn, sha):
        return {"file": filename, "status": "already imported"}
    kind, statements, notes = detect_and_parse(data)
    if not kind:
        # remember it, so unrelated PDFs in watched folders aren't re-read on every sync
        db.record_import(conn, sha, filename, "ignored", 0)
        return {"file": filename, "status": SKIPPED}
    new = seen = 0
    for st in statements:
        n, s = db.store_statement(conn, st, source=kind)
        new += n
        seen += s
    dest = config.ARCHIVE_DIR / kind / f"{sha[:12]}-{Path(filename).name}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    db.record_import(conn, sha, filename, kind, new)
    return {"file": filename, "status": "imported", "kind": kind, "new_transactions": new, "in_file": seen, **notes}


def scan_watch_dirs(conn) -> list[dict]:
    results = []
    for d in config.WATCH_DIRS:
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.suffix.lower() not in FILE_SUFFIXES or not p.is_file():
                continue
            if p.stat().st_size > MAX_FILE_BYTES:
                continue
            try:
                r = import_bytes(conn, p.read_bytes(), str(p))
            except Exception as e:  # malformed file must not break the whole sync
                r = {"file": str(p), "status": f"error: {e}"}
            if r["status"] not in (SKIPPED, "already imported"):
                results.append(r)
    return results


def sync_enable_banking(conn, history_from: str | None = None) -> list[dict]:
    """history_from: fetch every account from this date (one-off backfill); default = only what is new."""
    if not enable_banking.is_configured():
        return [{"source": "enablebanking", "status": "not configured"}]
    rows = conn.execute(
        "SELECT * FROM connections WHERE provider = 'enablebanking' AND valid_until > datetime('now')"
    ).fetchall()
    if not rows:
        return [{"source": "enablebanking", "status": "no active consent — click 'Connect bank'"}]
    results = []
    for row in rows:
        accounts = json.loads(row["accounts"])
        try:
            # older consents lack account type / pocket name: look them up once and persist
            if enable_banking.enrich(accounts):
                conn.execute("UPDATE connections SET accounts = ? WHERE session_id = ?",
                             (json.dumps(accounts), row["session_id"]))
            since: dict[str, str | None] = {}
            for a in accounts:
                key = enable_banking.account_key(a)
                if history_from:
                    since[key] = history_from
                    continue
                last = conn.execute("SELECT MAX(booking_date) FROM transactions WHERE account_id = ?",
                                    (key,)).fetchone()[0]
                # re-read a week of overlap: late bookings are caught, duplicates are ignored by id
                since[key] = (date.fromisoformat(last) - timedelta(days=7)).isoformat() if last else None
            new = 0
            for st in enable_banking.fetch(accounts, since):
                n, _ = db.store_statement(conn, st, source="enablebanking")
                new += n
            results.append({"source": "enablebanking", "bank": row["bank"], "status": "ok", "new_transactions": new})
        except Exception as e:
            results.append({"source": "enablebanking", "bank": row["bank"], "status": f"error: {e}"})
    return results


_refreshing = threading.Lock()
BANK_EVERY = timedelta(hours=3)      # banks limit how often an app may ask per day


def refresh() -> dict:
    """When a page opens: new statement files always, the bank connection only if the last try is BANK_EVERY ago."""
    if not _refreshing.acquire(blocking=False):      # several pages opened at once: one is enough
        return {"new_transactions": 0, "files": 0}
    try:
        db.init()
        with db.connect() as conn:
            rows = conn.execute("SELECT finished_at, summary FROM sync_runs ORDER BY id DESC LIMIT 50").fetchall()
        last = next((r["finished_at"] for r in rows if json.loads(r["summary"]).get("apis")), None)
        fresh = last and datetime.now(timezone.utc) - datetime.fromisoformat(last) < BANK_EVERY
        res = run(files_only=bool(fresh))
        return {"new_transactions": res["new_transactions"], "files": len(res["files"])}
    finally:
        _refreshing.release()


def run(files_only: bool = False) -> dict:
    """files_only: read new statement files, no bank API call (filing run, after new documents have been filed)."""
    db.init()
    with db.connect() as conn:
        started = db.now_iso()
        files = scan_watch_dirs(conn)
        if files_only and not files:
            return {"files": [], "apis": [], "new_transactions": 0}
        summary = {"files": files, "apis": [] if files_only else sync_enable_banking(conn)}
        summary["new_transactions"] = sum(
            r.get("new_transactions", 0) for r in summary["files"] + summary["apis"]
        )
        db.recategorize(conn)  # also links reversals across files/sources
        conn.execute(
            "INSERT INTO sync_runs (started_at, finished_at, summary) VALUES (?,?,?)",
            (started, db.now_iso(), json.dumps(summary)),
        )
    # after the commit above: snapshot to the synced backup folder (if BACKUP_PATH is set)
    try:
        path = backup.backup()
        summary["backup"] = str(path) if path else "disabled"
    except Exception as e:  # a failed backup must not fail the sync itself
        summary["backup"] = f"error: {e}"
    return summary
