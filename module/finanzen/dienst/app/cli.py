"""Small CLI: `uv run python -m app.cli sync` | `files` (new statement files only, no bank API) | `documents` (job on stdin) | `slips` (job on stdin) | `backfill <YYYY-MM-DD>` | `backup` | `aspsps <COUNTRY>` | `payslips <pdf…>`
| `texts` (own texts without a German version) | `texts <file.json>` (store German versions, see texts.py)"""
import json
import sys

from . import backup, db, documents, salary, slips, sync, texts
from .connectors import enable_banking

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sync"
    if cmd == "sync":
        print(json.dumps(sync.run(), indent=2, ensure_ascii=False))
    elif cmd == "files":
        print(json.dumps(sync.run(files_only=True), indent=2, ensure_ascii=False))
    elif cmd in ("documents", "slips"):  # one job as JSON on stdin, see documents.run and slips.run
        try:
            print(json.dumps((slips if cmd == "slips" else documents).run(json.load(sys.stdin)), ensure_ascii=False))
        except Exception as e:
            print(json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
    elif cmd == "backfill":  # one-off: re-read the whole Revolut history from a date (duplicates are skipped)
        db.init()
        with db.connect() as conn:
            res = sync.sync_enable_banking(conn, history_from=sys.argv[2] if len(sys.argv) > 2 else "2015-01-01")
            db.recategorize(conn)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        print(backup.backup() or "BACKUP_PATH not set")
    elif cmd == "backup":
        print(backup.backup() or "BACKUP_PATH not set")
    elif cmd == "aspsps":
        for a in enable_banking.list_aspsps(sys.argv[2] if len(sys.argv) > 2 else "LT"):
            if "revolut" in a["name"].lower() or len(sys.argv) > 3:
                print(a["name"], a["country"], a.get("psu_types"), a.get("maximum_consent_validity"))
    elif cmd == "payslips" and len(sys.argv) > 2:  # read payslip PDFs into the salary history
        db.init()
        with db.connect() as conn:
            for path in sys.argv[2:]:
                with open(path, "rb") as fh:
                    print(salary.import_payslip(conn, fh.read(), path.rsplit("/", 1)[-1]))
        print(backup.backup() or "BACKUP_PATH not set")
    elif cmd == "texts":
        db.init()
        with db.connect() as conn:
            if len(sys.argv) > 2:
                with open(sys.argv[2], encoding="utf-8") as fh:
                    print(texts.save(conn, json.load(fh)), "saved")
            print(json.dumps(texts.missing(conn), indent=1, ensure_ascii=False))
        if len(sys.argv) > 2:
            print(backup.backup() or "BACKUP_PATH not set")
    else:
        sys.exit(__doc__)
