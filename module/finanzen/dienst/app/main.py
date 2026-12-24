"""Local web app: http://localhost:8000"""

from __future__ import annotations

import json
from pathlib import Path
from datetime import date, datetime, timedelta, timezone

from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import backup, config, db, planner, salary, slips, spending, sync, texts, wealth
from .connectors import enable_banking

app = FastAPI(title="PersonalAccountManager")
STATIC = config.ROOT / "static"


@app.get("/ablage-version", include_in_schema=False)
def ablage_version():
    version = Path.home() / ".local/share/wissen/ablage-version"
    try:
        stamp = version.read_text()
    except FileNotFoundError:
        stamp = "0"
    return PlainTextResponse(stamp, headers={"Cache-Control": "no-store"})


@app.middleware("http")
async def _backup_after_changes(request, call_next):
    """Everything saved through the API ends up in the Drive backup a few seconds later (BACKUP_PATH)."""
    response = await call_next(request)
    if request.method in ("POST", "PUT", "DELETE") and request.url.path.startswith("/api/") \
            and request.url.path != "/api/refresh" and response.status_code < 400:
        backup.schedule()
    return response


@app.middleware("http")
async def _always_fresh_pages(request, call_next):
    """Pages, scripts and styles: the browser must ask every time (a cheap 304 when unchanged), so after an update it
    never shows an old page, e.g. one without the current navigation."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
        # shown inside the Leitstand (finanzseite.js); no other website may frame these pages
        port = (request.url.port or 8000) + 787
        response.headers["Content-Security-Policy"] = f"frame-ancestors http://127.0.0.1:{port} http://localhost:{port}"
    return response


@app.middleware("http")
async def _only_from_this_computer(request, call_next):
    """Other websites in the same browser must not read or trigger anything: the server answers only under its local
    names (no DNS rebinding) and only to its own pages, the Leitstand and tools without a browser (no forged requests).
    Opening a page by link stays possible, the bank sends you back that way after the login."""
    host, port = request.url.hostname, request.url.port or 80
    origin = request.headers.get("origin")
    own = {f"http://{h}:{p}" for h in ("127.0.0.1", "localhost") for p in (port, port + 787)}
    opened = request.method == "GET" and request.headers.get("sec-fetch-mode") == "navigate"
    foreign = request.headers.get("sec-fetch-site") == "cross-site" and not opened
    if host not in ("127.0.0.1", "localhost") or foreign or (origin is not None and origin not in own):
        return PlainTextResponse("Forbidden", status_code=403)
    return await call_next(request)


@app.on_event("startup")
def _startup() -> None:
    db.init()


# ---------------------------------------------------------------- sync & import
@app.post("/api/sync")
def run_sync():
    return sync.run()


@app.post("/api/refresh")
def refresh_on_open():
    """Every page calls this after loading (nav.js) and redraws itself if something new came in."""
    return sync.refresh()


@app.post("/api/upload")
async def upload(files: list[UploadFile]):
    db.init()
    results = []
    with db.connect() as conn:
        for f in files:
            results.append(sync.import_bytes(conn, await f.read(), f.filename or "upload"))
    return {"files": results, "new_transactions": sum(r.get("new_transactions", 0) for r in results)}


@app.get("/api/status")
def status():
    with db.connect() as conn:
        last = conn.execute("SELECT * FROM sync_runs ORDER BY id DESC LIMIT 1").fetchone()
        conns = conn.execute(
            "SELECT provider, bank, valid_until, created_at FROM connections ORDER BY created_at DESC"
        ).fetchall()
    return {
        "watch_dirs": [str(p) for p in config.WATCH_DIRS],
        "enablebanking_configured": enable_banking.is_configured(), "enablebanking_bank": config.ENABLE_BANKING_ASPSP_NAME,
        "connections": [dict(c) for c in conns],
        "last_sync": dict(last) | {"summary": json.loads(last["summary"])} if last else None,
    }


# ---------------------------------------------------------------- Enable Banking consent
@app.get("/api/connect/enablebanking/start")
def eb_start():
    try:
        return RedirectResponse(enable_banking.start_auth()["url"])
    except enable_banking.NotConfigured as e:
        raise HTTPException(400, str(e))


@app.get("/api/connect/enablebanking/callback")
def eb_callback(background: BackgroundTasks, code: str | None = None, error: str | None = None):
    if error or not code:
        return RedirectResponse(f"/?connect_error={error or 'missing_code'}")
    _finish_consent(code, background)
    return RedirectResponse("/?connected=bank")


@app.post("/api/connect/enablebanking/code")
def eb_code(body: dict, background: BackgroundTasks):
    """Fallback when the bank redirects to an address this server can't answer (e.g. https://localhost):
    {"url": "<the full address from the browser's error page>"} or {"code": "..."}."""
    from urllib.parse import parse_qs, urlparse
    raw = (body.get("url") or body.get("code") or "").strip()
    q = parse_qs(urlparse(raw).query) if "code=" in raw or "error=" in raw else {}
    if q.get("error"):
        raise HTTPException(400, f"The bank reported: {q['error'][0]}")
    code = q["code"][0] if q.get("code") else raw
    if not code or "/" in code or " " in code:
        raise HTTPException(400, "No code found. Paste the full address from the page you landed on after the bank login.")
    try:
        _finish_consent(code, background)
    except Exception as e:
        raise HTTPException(400, f"Code not accepted ({e}). Codes expire after a few minutes: connect again and paste right away.")
    return {"ok": True}


def _finish_consent(code: str, background: BackgroundTasks) -> None:
    s = enable_banking.create_session(code)
    accounts = [enable_banking.account_from_api(a) for a in s.get("accounts", [])]
    with db.connect() as conn:
        # a renewed consent replaces the old one, so the same accounts are not fetched twice
        conn.execute("DELETE FROM connections WHERE provider = 'enablebanking' AND bank = ?",
                     (config.ENABLE_BANKING_ASPSP_NAME,))
        conn.execute(
            "INSERT OR REPLACE INTO connections VALUES (?,?,?,?,?,?)",
            ("enablebanking", s["session_id"], config.ENABLE_BANKING_ASPSP_NAME,
             (s.get("access") or {}).get("valid_until", ""), json.dumps(accounts),
             datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )
    # the bank serves the full history only shortly after login (PSD2): fetch it now, in the background
    background.add_task(_full_history_backfill)


def _full_history_backfill() -> None:
    start = (date.today() - timedelta(days=config.INITIAL_HISTORY_DAYS)).isoformat()
    with db.connect() as conn:
        res = sync.sync_enable_banking(conn, history_from=start)
        db.recategorize(conn)
        conn.execute("INSERT INTO sync_runs (started_at, finished_at, summary) VALUES (?,?,?)",
                     (db.now_iso(), db.now_iso(), json.dumps({"files": [], "apis": res, "backfill_from": start})))
    try:
        from . import backup
        backup.backup()
    except Exception:
        pass


# ---------------------------------------------------------------- read API for the UI
@app.get("/api/accounts")
def accounts():
    with db.connect() as conn:
        rows = conn.execute(
            """SELECT a.*,
                      (SELECT amount FROM balances b WHERE b.account_id = a.id
                         AND b.type IN ('CLBD','closingBooked','CLBD','ITBD','interimBooked','XPCD','expected','ITAV','CLAV')
                         ORDER BY b.date DESC,
                           CASE b.type WHEN 'CLBD' THEN 0 WHEN 'closingBooked' THEN 0
                                       WHEN 'ITBD' THEN 1 WHEN 'interimBooked' THEN 1 ELSE 2 END
                         LIMIT 1) AS balance,
                      (SELECT MAX(date) FROM balances b WHERE b.account_id = a.id) AS balance_date,
                      (SELECT COUNT(*) FROM transactions t WHERE t.account_id = a.id) AS tx_count,
                      (SELECT MIN(booking_date) FROM transactions t WHERE t.account_id = a.id) AS first_tx,
                      (SELECT MAX(booking_date) FROM transactions t WHERE t.account_id = a.id) AS last_tx
               FROM accounts a ORDER BY a.bank, a.currency"""
        ).fetchall()
    return [dict(r) for r in rows]


def _accounts_clause(account: str | None, col: str = "t.account_id") -> tuple[str, list]:
    """account: one id or several, comma-separated. Empty/None = all accounts."""
    ids = [a for a in (account or "").split(",") if a]
    if not ids:
        return "1=1", []
    return f"{col} IN ({','.join('?' * len(ids))})", ids


def _filters(account: str | None, date_from: str | None, date_to: str | None, q: str | None):
    clause, args = _accounts_clause(account)
    where = ["1=1", clause]
    if date_from:
        where.append("t.booking_date >= ?"); args.append(date_from)
    if date_to:
        where.append("t.booking_date <= ?"); args.append(date_to)
    if q:
        where.append("(t.counterparty LIKE ? OR t.description LIKE ? OR t.reference LIKE ?)")
        args += [f"%{q}%"] * 3
    return " AND ".join(where), args


@app.get("/api/transactions")
def transactions(account: str | None = None, date_from: str | None = None, date_to: str | None = None,
                 q: str | None = None, limit: int = 500, offset: int = 0):
    where, args = _filters(account, date_from, date_to, q)
    with db.connect() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM transactions t WHERE {where}", args).fetchone()[0]
        rows = conn.execute(
            f"""SELECT t.*, a.bank, a.name AS account_name FROM transactions t
                JOIN accounts a ON a.id = t.account_id
                WHERE {where} ORDER BY t.booking_date DESC, t.rowid DESC LIMIT ? OFFSET ?""",
            args + [limit, offset],
        ).fetchall()
    return {"total": total, "items": [dict(r) for r in rows]}


@app.get("/api/summary/monthly")
def monthly(account: str | None = None, date_from: str | None = None, date_to: str | None = None,
            q: str | None = None, transfers: bool = False):
    """Money in/out per month. By default only real flows count (external + family); moves between own
    accounts/pockets and currency exchanges are left out (transfers=true includes them). Money put aside
    (pillar 3a, rental deposit) is reported separately as `saved` (net), not as an expense."""
    where, args = _filters(account, date_from, date_to, q)
    flow = "COALESCE(t.category, 'external') IN ('external', 'family')"
    if transfers:
        flow = "COALESCE(t.category, 'external') != 'savings'"
    with db.connect() as conn:
        rows = conn.execute(
            f"""SELECT substr(booking_date,1,7) AS month, currency,
                       ROUND(SUM(CASE WHEN {flow} AND amount > 0 THEN amount ELSE 0 END),2) AS income,
                       ROUND(SUM(CASE WHEN {flow} AND amount < 0 THEN -amount ELSE 0 END),2) AS expenses,
                       ROUND(SUM(CASE WHEN t.category = 'savings' THEN -amount ELSE 0 END),2) AS saved,
                       COUNT(*) AS n
                FROM transactions t WHERE {where}
                GROUP BY month, currency ORDER BY month""",
            args,
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/balances/history")
def balance_history(account: str | None = None):
    """End-of-day balance per account. Banks that send daily closing balances (camt.053) are used as they are; for
    accounts with only a current balance (bank API) the history is rebuilt from that balance and every
    booking: balance on day d = known balance - bookings after d (+ bookings between snapshot and d)."""
    where, args = _accounts_clause(account, "a.id")
    with db.connect() as conn:
        accounts = conn.execute(f"SELECT a.id, a.currency FROM accounts a WHERE {where}", args).fetchall()
        out = []
        for acc in accounts:
            closing = conn.execute(
                """SELECT date, amount FROM balances WHERE account_id = ? AND type IN ('CLBD','closingBooked')
                   GROUP BY date ORDER BY date""", (acc["id"],)).fetchall()
            if len(closing) > 1:
                out += [{"account_id": acc["id"], "date": d, "amount": a, "currency": acc["currency"],
                         "derived": False} for d, a in closing]
                continue
            snap = conn.execute(
                """SELECT date, amount FROM balances WHERE account_id = ?
                   ORDER BY date DESC, CASE type WHEN 'CLBD' THEN 0 WHEN 'XBKD' THEN 1 WHEN 'ITBD' THEN 2
                                          ELSE 3 END LIMIT 1""",
                (acc["id"],)).fetchone()
            daily = conn.execute(
                """SELECT booking_date, SUM(amount) FROM transactions WHERE account_id = ?
                   GROUP BY booking_date ORDER BY booking_date""", (acc["id"],)).fetchall()
            if not snap or not daily:
                continue
            snap_date, snap_amt = snap
            # balance at the end of the snapshot day; bookings later than that are added on top
            after = sum(v for d, v in daily if d > snap_date)
            end_bal = snap_amt + after
            bal, points = end_bal, []
            for d, v in reversed(daily):
                points.append((d, round(bal, 2)))
                bal -= v
            out += [{"account_id": acc["id"], "date": d, "amount": a, "currency": acc["currency"], "derived": True}
                    for d, a in reversed(points)]
    out.sort(key=lambda r: r["date"])
    return out


# ---------------------------------------------------------------- analysis
@app.get("/api/analysis")
def analysis(account: str | None = None, date_from: str | None = None, date_to: str | None = None,
             currency: str = "CHF"):
    """Spending by category/merchant, fixed vs variable, recurring payments, small purchases. Only real flows
    (own transfers left out) in one currency. Recurring payments always use the full history so a yearly
    insurance is found even in a 3-month view."""
    acc_clause, acc_args = _accounts_clause(account)
    base = f"""SELECT t.id, t.booking_date, t.amount, t.counterparty, t.description,
                      COALESCE(t.category, 'external') AS category
               FROM transactions t
               WHERE {acc_clause} AND t.currency = ? AND COALESCE(t.category, 'external') != 'internal'"""
    with db.connect() as conn:
        own = spending.overrides(conn)
        all_rows = spending.classify([dict(r) for r in conn.execute(base, acc_args + [currency])], own)
    if not all_rows:
        return {"empty": True}
    data_start = min(r["booking_date"] for r in all_rows)
    data_end = max(r["booking_date"] for r in all_rows)
    d_from, d_to = max(date_from or data_start, data_start), min(date_to or data_end, data_end)
    rows = [r for r in all_rows if d_from <= r["booking_date"] <= d_to]
    out = spending.analyse(rows, d_from, d_to, all_rows, data_end)
    out["currency"] = currency
    return out


@app.get("/api/analysis/merchant")
def merchant_transactions(merchant: str, currency: str = "CHF", limit: int = 200):
    with db.connect() as conn:
        rows = conn.execute(
            """SELECT t.booking_date, t.amount, t.counterparty, t.description, a.bank FROM transactions t
               JOIN accounts a ON a.id = t.account_id
               WHERE t.currency = ? AND COALESCE(t.category, 'external') != 'internal'
               ORDER BY t.booking_date DESC""", (currency,)).fetchall()
    items = [dict(r) for r in rows if spending.merchant_key(r["counterparty"], r["description"]) == merchant]
    return items[:limit]


@app.get("/api/texts")
def german_texts():
    """{"stored text": "German version"} for the pages in German (static/sprache.js)."""
    with db.connect() as conn:
        return texts.german(conn)


@app.post("/api/analysis/merchant")
def assign_merchant(body: dict):
    """{"merchant": "<key>", "category": "<key>"}; category null/empty removes your assignment."""
    try:
        with db.connect() as conn:
            spending.set_override(conn, body["merchant"], body.get("category") or None)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


# ---------------------------------------------------------------- finance manager (plan)
@app.get("/api/plan")
def plan():
    with db.connect() as conn:
        return planner.overview(conn)


@app.post("/api/plan/item")
def plan_item(body: dict):
    try:
        with db.connect() as conn:
            planner.init(conn)
            return {"id": planner.save_item(conn, body)}
    except Exception as e:
        raise HTTPException(400, str(e))


@app.delete("/api/plan/item/{item_id}")
def plan_item_delete(item_id: int):
    with db.connect() as conn:
        conn.execute("DELETE FROM plan_items WHERE id = ?", (item_id,))
    return {"ok": True}


def _bill(conn, item_id: int) -> tuple[dict, str]:
    today = planner.overview(conn)["today"]
    bill = next((b for b in today["main_bills_this_month"] if b["id"] == item_id), None)
    if not bill:
        raise HTTPException(404, "not a bill of this salary cycle")
    return bill, today["cycle_month"]


@app.get("/api/plan/bill/{item_id}/qr")
def plan_bill_qr(item_id: int):
    """The Swiss QR code to pay this bill, as SVG."""
    with db.connect() as conn:
        bill, _ = _bill(conn, item_id)
    if not bill["slip"]:
        raise HTTPException(404, "no payment slip for this bill")
    return Response(slips.svg(bill["slip"]["payload"]), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@app.post("/api/plan/bill/{item_id}/paid")
def plan_bill_paid(item_id: int, body: dict):
    """{"paid": bool, "slip_id": shown slip or null}: you paid it (or not after all). Counts for the current salary cycle."""
    with db.connect() as conn:
        bill, cycle = _bill(conn, item_id)
        slip = bill["slip"]
        if body.get("paid") and body.get("slip_id") != (slip and slip["id"]):
            raise HTTPException(409, "The payment slip has changed. Please reload the page.")
        slips.set_paid(conn, item_id, cycle, bool(body.get("paid")), (slip and slip["amount"]) or bill["amount"], slip and slip["id"])
    return {"ok": True}


@app.post("/api/plan/balance")
def plan_balance(body: dict):
    """Exact balance of the main account typed in by you: {"amount", "date", "salary_in": bool, "paid_ids": [plan item ids already debited]}.
    Used until bank data of a later date arrives."""
    try:
        amount = float(body["amount"])
        day = date.fromisoformat(body.get("date") or date.today().isoformat()).isoformat()
    except (KeyError, ValueError) as e:
        raise HTTPException(400, f"invalid balance: {e}")
    data = {"amount": amount, "date": day, "salary_in": bool(body.get("salary_in", True)),
            "paid_ids": [int(i) for i in body.get("paid_ids", [])],
            "entered_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with db.connect() as conn:
        planner.init(conn)
        conn.execute("INSERT OR REPLACE INTO plan_settings VALUES ('manual_balance', ?)", (json.dumps(data),))
    return {"ok": True}


@app.delete("/api/plan/balance")
def plan_balance_clear():
    with db.connect() as conn:
        conn.execute("DELETE FROM plan_settings WHERE key = 'manual_balance'")
    return {"ok": True}


def _layout_key(page: str) -> str:
    """plan_settings key of a page's tile layout; the plan page keeps its original key."""
    if page not in ("plan", "wealth", "salary"):
        raise HTTPException(400, "unknown page")
    return "layout" if page == "plan" else f"layout_{page}"


@app.get("/api/plan/layout")
def plan_layout_get(page: str = "plan"):
    with db.connect() as conn:
        planner.init(conn)
        row = conn.execute("SELECT value FROM plan_settings WHERE key = ?", (_layout_key(page),)).fetchone()
    return json.loads(row[0]) if row else {}


@app.post("/api/plan/layout")
def plan_layout_post(body: dict, page: str = "plan"):
    """Order, width and collapsed state of the tiles on a page (ids only, no amounts)."""
    key = _layout_key(page)
    ids = lambda xs: [str(x)[:40] for x in xs if isinstance(x, str)][:40]  # noqa: E731
    clean = {"order": ids(body.get("order", [])), "half": ids(body.get("half", [])),
             "collapsed": ids(body.get("collapsed", []))}
    with db.connect() as conn:
        planner.init(conn)
        if body.get("reset"):
            conn.execute("DELETE FROM plan_settings WHERE key = ?", (key,))
        else:
            conn.execute("INSERT OR REPLACE INTO plan_settings VALUES (?, ?)", (key, json.dumps(clean)))
    return {"ok": True}


@app.post("/api/plan/settings")
def plan_settings(body: dict):
    allowed = {"eur_chf", "buffer"}
    with db.connect() as conn:
        planner.init(conn)
        for k, v in body.items():
            if k in allowed:
                float(v)
                conn.execute("INSERT OR REPLACE INTO plan_settings VALUES (?, ?)", (k, str(v)))
        if isinstance(body.get("roles"), dict):          # names shown for the account roles, main account id
            old = planner.roles(conn)
            new = {}
            for role in planner.ROLE_LABELS:
                r = body["roles"].get(role) or {}
                label = str(r.get("label") or old[role]["label"]).strip()[:40]
                acc = r.get("account_id", old[role].get("account_id"))
                new[role] = {"label": label, **({"account_id": str(acc)} if acc and role == planner.MAIN else {})}
            conn.execute("INSERT OR REPLACE INTO plan_settings VALUES ('roles', ?)", (json.dumps(new),))
    return {"ok": True}


# ---------------------------------------------------------------- wealth
@app.get("/api/wealth")
def wealth_get():
    hist = balance_history()
    with db.connect() as conn:
        return wealth.overview(conn, hist)


@app.post("/api/wealth/asset")
def wealth_asset(body: dict):
    with db.connect() as conn:
        try:
            return {"id": wealth.save_asset(conn, body)}
        except ValueError as e:
            raise HTTPException(400, str(e))


@app.post("/api/wealth/account")
def wealth_account(body: dict):
    """Checkbox for a synced bank account: {"account_id", "counted": true/false}."""
    with db.connect() as conn:
        try:
            wealth.set_account_counted(conn, str(body["account_id"]), bool(body.get("counted", True)))
        except KeyError as e:
            raise HTTPException(400, f"missing {e}")
    return {"ok": True}


@app.post("/api/wealth/value")
def wealth_value(body: dict):
    with db.connect() as conn:
        try:
            wealth.add_value(conn, int(body["asset_id"]), body["date"], float(body["value"]),
                             body.get("currency") or "CHF", body.get("source"))
        except (KeyError, ValueError) as e:
            raise HTTPException(400, f"invalid value: {e}")
    return {"ok": True}


@app.delete("/api/wealth/value")
def wealth_value_delete(asset_id: int, date: str):
    with db.connect() as conn:
        wealth.delete_value(conn, asset_id, date)
    return {"ok": True}


@app.post("/api/wealth/holdings")
def wealth_holdings(body: dict):
    with db.connect() as conn:
        wealth.set_holdings(conn, int(body["asset_id"]), body["date"], body.get("rows", []), body.get("source"))
    return {"ok": True}


# ---------------------------------------------------------------- salary history
@app.get("/api/salary")
def salary_get(ccy: str = "CHF"):
    with db.connect() as conn:
        return salary.overview(conn, ccy)


@app.post("/api/salary/entry")
def salary_entry(body: dict):
    """Add or correct one payment by hand: {month, kind, payer, label, currency, gross, net, status, note}."""
    with db.connect() as conn:
        try:
            salary.upsert(conn, {**body, "origin": body.get("origin") or "Entered by hand"})
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
    return {"ok": True}


@app.delete("/api/salary/entry/{entry_id}")
def salary_entry_delete(entry_id: int):
    with db.connect() as conn:
        salary.delete(conn, entry_id)
    return {"ok": True}


@app.post("/api/salary/payslips")
async def salary_payslips(files: list[UploadFile]):
    """Payslip PDFs: each replaces what its employer had stored for that month."""
    out = []
    with db.connect() as conn:
        for f in files:
            try:
                out.append({"file": f.filename, **salary.import_payslip(conn, await f.read(), f.filename or "upload.pdf")})
            except Exception as e:  # unknown layout, protected PDF, missing pdftotext
                out.append({"file": f.filename, "error": str(e)[:200]})
    return {"files": out}



# ---------------------------------------------------------------- static UI
@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/spending")
def spending_page():
    return FileResponse(STATIC / "analysis.html")


@app.get("/analysis")
def analysis_page():
    """Old address of the spending page (browsers may still hold a stale copy under it)."""
    return RedirectResponse("/spending", status_code=301)


@app.get("/wealth")
def wealth_page():
    return FileResponse(STATIC / "wealth.html")


@app.get("/salary")
def salary_page():
    return FileResponse(STATIC / "salary.html")


@app.get("/plan")
def plan_page():
    return FileResponse(STATIC / "plan.html")


@app.get("/static/region.js")
def region_script():
    """Base currency and number format for the pages (window.REGION), from config / DoppelOS settings."""
    body = f"window.REGION = {json.dumps({'waehrung': config.BASE_CURRENCY, 'zahlenformat': config.NUMBER_LOCALE})};"
    return Response(body, media_type="text/javascript")


# Shared with the Leitstand (core, leitstand/static): design and automatic reload after an update
KERN_STATIC = config.ROOT.parents[2] / "leitstand" / "static"


@app.get("/static/design.css")
def shared_design():
    return FileResponse(KERN_STATIC / "design.css", media_type="text/css")


@app.get("/static/aktualisierung.js")
def shared_update_script():
    return FileResponse(KERN_STATIC / "aktualisierung.js", media_type="text/javascript")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
