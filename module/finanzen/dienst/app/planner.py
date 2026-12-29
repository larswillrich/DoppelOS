"""Personal finance manager: a monthly budget (income, fixed costs, annual payments, transfers between accounts)
checked against the real bookings, plus a day-to-day action plan ("how much can I move to my everyday account today?").

The plan lives in the database (table plan_items / plan_settings) and is edited in the UI, so no personal amounts
or names are in the code. Every item can carry a regex that finds its real payments; from those the app derives
the last amount, the usual day of the month, whether it is already paid this month, and how far the plan is off.

Accounts are roles, not banks (`account` of an item):
  main        salary account: the salary arrives here, bills and the reserve for periodic payments leave from here
  main card   credit card paid from the main account
  spending    everyday account: gets a monthly transfer from the main account
  <other>     any other name, e.g. a loan account abroad
Which real account plays a role, and how it is called on screen, is in plan_settings "roles" (see roles()).

Kinds
  income    salary etc., arrives on the main account
  monthly   fixed cost every month, paid from `account`
  periodic  paid in specific months only (`months`, e.g. "11" or "3,6,9,12"); the main account keeps a reserve for these
  card      paid by credit card: informational, the card bill (a monthly item) is what leaves the main account
  loan      cost paid from a separate loan account (often abroad, in EUR); summed up into one monthly transfer to it
  saving    money put aside on purpose (pillar 3a …), paid from `account` in `months`
"""

from __future__ import annotations

import json
import re
import sqlite3
import statistics
from collections import defaultdict
from datetime import date, timedelta

from . import slips

SCHEMA = """
CREATE TABLE IF NOT EXISTS plan_items (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kind          TEXT NOT NULL,
    section       TEXT,
    name          TEXT NOT NULL,
    amount        REAL NOT NULL DEFAULT 0,
    currency      TEXT NOT NULL DEFAULT 'CHF',
    account       TEXT,
    months        TEXT,
    match         TEXT,
    match_account TEXT,
    active        INTEGER NOT NULL DEFAULT 1,
    note          TEXT,
    sheet_value   TEXT,
    sort          INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS plan_settings (key TEXT PRIMARY KEY, value TEXT);
"""
DEFAULT_SETTINGS = {"eur_chf": "1.10", "buffer": "500"}       # eur_chf: rate from EUR to the base currency (config.BASE_CURRENCY)
MAIN, CARD, SPENDING = "main", "main card", "spending"
ROLE_LABELS = {MAIN: "Salary account", SPENDING: "Everyday account"}
# Plans from before the roles named the banks themselves; init() renames them once and keeps the names as labels.
_OLD_ROLES = {MAIN: ("UBS",), CARD: ("UBS card",), SPENDING: ("Revolut",)}
FIELDS = ("kind", "section", "name", "amount", "currency", "account", "months", "match", "match_account",
          "active", "note", "sheet_value", "sort")
CASH_KINDS = ("monthly", "periodic", "saving")  # leave an account as real money (card items are inside the bill)


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO plan_settings VALUES (?, ?)", (k, v))
    _migrate_roles(conn)
    slips.init(conn)


def _migrate_roles(conn) -> None:
    """Older plans named the banks («UBS», «UBS card», «Revolut») instead of roles: rename once, keep the names."""
    old = {a for (a,) in conn.execute("SELECT DISTINCT account FROM plan_items")}
    if not any(n in old for names in _OLD_ROLES.values() for n in names):
        return
    roles = json.loads(settings(conn).get("roles") or "{}")
    for role, names in _OLD_ROLES.items():
        for n in names:
            if n in old:
                conn.execute("UPDATE plan_items SET account = ? WHERE account = ?", (role, n))
                if role != CARD:
                    acc = conn.execute("SELECT id FROM accounts WHERE bank = ? ORDER BY last_synced DESC LIMIT 1", (n,)).fetchone()
                    roles.setdefault(role, {"label": n, **({"account_id": acc[0]} if acc and role == MAIN else {})})
    conn.execute("INSERT OR REPLACE INTO plan_settings VALUES ('roles', ?)", (json.dumps(roles),))
    conn.commit()


def roles(conn) -> dict:
    """{role: {"label": shown name, "account_id": real account (main only, optional)}}. Without a setting the main
    account is the one the salary arrives on."""
    r = json.loads(settings(conn).get("roles") or "{}")
    return {k: {"label": ROLE_LABELS[k], **r.get(k, {})} for k in ROLE_LABELS}


def settings(conn) -> dict:
    return {k: v for k, v in conn.execute("SELECT key, value FROM plan_settings")}


def save_item(conn, item: dict) -> int:
    data = {k: item.get(k) for k in FIELDS if k in item}
    if "amount" in data:
        data["amount"] = float(data["amount"] or 0)
    if "active" in data:
        data["active"] = 1 if data["active"] in (1, True, "1", "true") else 0
    if data.get("match"):
        re.compile(data["match"])  # fail early on a broken pattern
    if item.get("id"):
        sets = ", ".join(f"{k} = ?" for k in data)
        conn.execute(f"UPDATE plan_items SET {sets} WHERE id = ?", (*data.values(), item["id"]))
        return int(item["id"])
    cols = ", ".join(data)
    cur = conn.execute(f"INSERT INTO plan_items ({cols}) VALUES ({', '.join('?' * len(data))})", tuple(data.values()))
    return cur.lastrowid


def _months(item) -> list[int]:
    return [int(m) for m in re.split(r"[,\s]+", item["months"] or "") if m.strip().isdigit()]


def _per_month(item) -> float:
    """Monthly equivalent in the item's currency."""
    if item["kind"] in ("periodic", "saving"):
        return item["amount"] * len(_months(item)) / 12
    return item["amount"]


def _chf(amount: float, currency: str, rate: float) -> float:
    """Amount in the base currency (config.BASE_CURRENCY); EUR is converted with the plan's rate."""
    from .config import BASE_CURRENCY
    return amount * rate if currency == "EUR" and BASE_CURRENCY != "EUR" else amount


# ---------------------------------------------------------------- matching against real bookings
def _actuals(conn, items: list[dict], today: date, hits_out: dict | None = None) -> dict[int, dict]:
    """Per item: what the bank data shows. `this_month` is filled in later by overview() for the current budget
    cycle (salary to salary), because the cycle needs the salary dates first. The raw (date, amount) hits go to
    `hits_out` for that."""
    since = (today - timedelta(days=420)).isoformat()
    txs = conn.execute(
        """SELECT booking_date, amount, currency, account_id, COALESCE(counterparty,'') AS cp,
                  COALESCE(description,'') AS ds, COALESCE(counterparty_iban,'') AS iban
           FROM transactions WHERE booking_date >= ?""", (since,)).fetchall()
    out = {}
    for it in items:
        if not it["match"]:
            continue
        rx = re.compile(it["match"], re.I)
        # match_account "+<id>" = look at money arriving on that account (e.g. the monthly transfer into a tax pocket)
        acc_pat = (it["match_account"] or "").lstrip("+")
        acc = re.compile("^" + re.escape(acc_pat).replace("%", ".*") + "$") if acc_pat else None
        want_credit = it["kind"] == "income" or (it["match_account"] or "").startswith("+")
        hits = [t for t in txs if (t["amount"] > 0) == want_credit and (not acc or acc.match(t["account_id"]))
                and (rx.search(t["cp"]) or rx.search(t["ds"]) or rx.search(t["iban"]))]
        if not hits:
            out[it["id"]] = {"found": False}
            continue
        if hits_out is not None:
            hits_out[it["id"]] = [(t["booking_date"], abs(t["amount"])) for t in hits]
        by_month: dict[str, float] = defaultdict(float)
        last_day: dict[str, str] = {}
        for t in hits:
            m = t["booking_date"][:7]
            by_month[m] += abs(t["amount"])
            last_day[m] = max(last_day.get(m, ""), t["booking_date"])
        months = sorted(by_month)
        recent = months[-6:]
        last_m = months[-1]
        out[it["id"]] = {
            "found": True,
            "last_date": last_day[last_m],
            "last_amount": round(by_month[last_m], 2),
            "currency": hits[-1]["currency"],
            "avg_6m": round(statistics.mean(by_month[m] for m in recent), 2),
            "typical_day": int(statistics.median(int(t["booking_date"][8:]) for t in hits[-12:])),
            "this_month": 0.0,
            "count": len(hits),
            "history": [{"month": m, "amount": round(by_month[m], 2)} for m in months[-13:]],
        }
    return out


def _status(it: dict, a: dict | None) -> str:
    if it["kind"] == "transfer":
        return "tracked"
    if not a or not a.get("found"):
        return "unverifiable" if it["account"] == CARD or it["kind"] == "loan" or not it["match"] else "not_found"
    ref = a["avg_6m"] if it["note"] and "variable" in (it["note"] or "").lower() else a["last_amount"]
    tol = 0.35 if it["note"] and "variable" in (it["note"] or "").lower() else 0.03
    if not it["amount"]:
        return "differs"
    return "ok" if abs(ref - it["amount"]) <= tol * it["amount"] else "differs"


def _reserve_share(it: dict, a: dict | None, today: date, months: list[int] | None = None) -> float:
    """Part of a periodic payment that should already sit on the account (sinking fund): accrued linearly from the
    previous due month to the next one. Due this month and still open → it is in the open bills instead.
    `today` carries the (cycle) month, `months` the cycle months the item is due in."""
    months = sorted(months if months is not None else _months(it))
    if not months:
        return 0.0
    cur = today.month
    if cur in months:
        return 0.0
    prev = max((m for m in months if m < cur), default=months[-1] - 12)
    nxt = min((m for m in months if m > cur), default=months[0] + 12)
    return it["amount"] * (cur - prev) / (nxt - prev)


def _last_day(y: int, m: int) -> int:
    return (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)).day


def _next_ym(y: int, m: int, k: int = 1) -> tuple[int, int]:
    n = y * 12 + (m - 1) + k
    return n // 12, n % 12 + 1


class Cycle:
    """The budget month runs from salary to salary. The salary that arrives around the 23rd of November pays for
    December, so everything the main account books from that day on (rent on the 26th, the card bill …) belongs to December, while
    a bill booked on 6 November still belongs to November. Bookings are placed by their booking date on the main account (the date
    on the statement). Without a salary item the cycle is the calendar month.

    `months` of a periodic item stay what the statement shows (the month the payment is booked); a payment
    typically booked on or after the salary day counts for the following cycle month."""

    def __init__(self, today: date, salary_day: int | None, salary_dates: list[str]):
        self.shift = bool(salary_day)
        self.day = salary_day or 1
        self.actual: dict[tuple[int, int], date] = {}
        for s in sorted(salary_dates):
            d = date.fromisoformat(s)
            if d.day >= self.day - 7:  # an early salary (weekend, holiday) still opens the cycle
                self.actual.setdefault((d.year, d.month), d)
        if self.shift:
            y, m = today.year, today.month
            self.month = _next_ym(y, m) if today >= self.salary_date(y, m) else (y, m)
        else:
            self.month = (today.year, today.month)
        self.start = self.start_of(*self.month)
        self.end = self.start_of(*_next_ym(*self.month))  # exclusive

    def salary_date(self, y: int, m: int) -> date:
        """Day the salary arrives (or is expected) in calendar month y-m; it opens the cycle of the next month.
        An early salary opens the cycle early; a late one does not push bills booked before it back into the old
        cycle (rent or the card bill on the 25th still belong to the next month when the salary comes on the 27th)."""
        expected = date(y, m, min(self.day, _last_day(y, m)))
        return min(self.actual.get((y, m), expected), expected)

    def start_of(self, y: int, m: int) -> date:
        return self.salary_date(*_next_ym(y, m, -1)) if self.shift else date(y, m, 1)

    def label(self) -> str:
        return f"{self.month[0]}-{self.month[1]:02d}"

    def months_of(self, it: dict) -> list[int]:
        """Cycle months an item is due in (from the statement months and its usual booking day)."""
        late = self.shift and (it.get("typical_day") or 0) >= self.day
        return sorted({(m % 12) + 1 if late else m for m in _months(it)})

    def date_in(self, y: int, m: int, day: int | None) -> date:
        """Expected booking date of a payment with usual day `day` inside cycle month y-m."""
        if not self.shift:
            return date(y, m, min(max(day or 28, 1), _last_day(y, m)))
        if day and day >= self.day:
            py, pm = _next_ym(y, m, -1)
            return date(py, pm, min(day, _last_day(py, pm)))
        d = day or self.day - 1  # unknown day: assume late in the cycle
        return date(y, m, min(max(d, 1), _last_day(y, m)))

    def total(self, hits: list[tuple[str, float]], y: int | None = None, m: int | None = None) -> float:
        start, end = (self.start, self.end) if y is None else (self.start_of(y, m), self.start_of(*_next_ym(y, m)))
        return round(sum(a for d, a in hits if start <= date.fromisoformat(d) < end), 2)


# ---------------------------------------------------------------- the whole picture
def overview(conn, today: date | None = None) -> dict:
    init(conn)
    today = today or date.today()
    st = settings(conn)
    rate = float(st.get("eur_chf") or 1.1)
    buffer = float(st.get("buffer") or 0)
    items = [dict(r) for r in conn.execute("SELECT * FROM plan_items ORDER BY sort, id")]
    hits: dict[int, list] = {}
    actual = _actuals(conn, items, today, hits)
    salary_item = next((i for i in items if i["active"] and i["kind"] == "income"), None)
    sa = actual.get(salary_item["id"]) if salary_item else None
    cyc = Cycle(today, (sa["typical_day"] if sa and sa.get("found") else 25) if salary_item else None,
                [d for d, _ in hits.get(salary_item["id"], [])] if salary_item else [])
    cy, cm = cyc.month
    marks = slips.payments(conn, cyc.label())
    for it in items:
        a = actual.get(it["id"])
        if a and a.get("found"):
            a["this_month"] = cyc.total(hits[it["id"]])  # booked inside the current salary cycle
        it["actual"] = a
        it["status"] = _status(it, a)
        it["per_month_base"] = round(_chf(_per_month(it), it["currency"], rate), 2)
        it["typical_day"] = a["typical_day"] if a and a.get("found") else None
        it["cycle_months"] = cyc.months_of(it)
        due = not _months(it) or cm in it["cycle_months"]
        paid = bool(a and a.get("found") and a["this_month"] >= 0.5 * (it["amount"] or 1))
        it["due_this_month"] = due and it["kind"] != "card"
        it["paid_this_month"] = paid
        # marked as paid by you (QR code on the plan page); the booking itself is not in the bank data yet
        it["marked_paid"] = marks.get(it["id"]) if not paid else None
        if it["marked_paid"]:
            it["paid_this_month"] = True

    act = [i for i in items if i["active"]]
    income = sum(i["per_month_base"] for i in act if i["kind"] == "income")
    main_monthly = sum(i["per_month_base"] for i in act if i["kind"] == "monthly" and i["account"] == MAIN)
    main_reserve = sum(i["per_month_base"] for i in act if i["kind"] == "periodic" and i["account"] == MAIN)
    main_saving = sum(i["per_month_base"] for i in act if i["kind"] == "saving" and i["account"] == MAIN)
    loan_eur = sum(_per_month(i) if i["currency"] == "EUR" else _per_month(i) / rate
                      for i in act if i["kind"] == "loan")
    spending_costs = sum(i["per_month_base"] for i in act if i["kind"] in ("monthly", "periodic") and i["account"] == SPENDING)
    loan_name = next((i["account"] for i in items if i["kind"] == "loan" and i["account"]), "Loan account")
    to_spending = income - main_monthly - main_reserve - main_saving
    budget = {
        "income": round(income, 2), "main_monthly": round(main_monthly, 2), "main_reserve": round(main_reserve, 2),
        "main_saving": round(main_saving, 2), "to_spending": round(to_spending, 2),
        "loan_eur": round(loan_eur, 2), "loan_base": round(loan_eur * rate, 2),
        "loan_account": loan_name, "spending_costs": round(spending_costs, 2),
        "free_on_spending": round(to_spending - loan_eur * rate - spending_costs, 2),
        "card_items": round(sum(i["per_month_base"] for i in act if i["kind"] == "card"), 2),
    }

    # ---- today: what is still to come on the main account this month, what must stay, what can go
    rl = roles(conn)
    main_id = rl[MAIN].get("account_id") or _salary_account(conn, salary_item)
    bal = conn.execute("""SELECT date, amount FROM balances WHERE account_id = ? AND type IN ('CLBD','closingBooked')
                          ORDER BY date DESC LIMIT 1""", (main_id,)).fetchone() if main_id else None
    bal = dict(bal) if bal else None
    statement_date = bal["date"] if bal else None
    # A balance you typed in (e.g. right after the salary) wins over older bank data of the same month.
    manual = json.loads(st.get("manual_balance") or "null")
    manual_active = bool(manual and manual.get("date", "") >= cyc.start.isoformat()
                         and (not bal or manual["date"] >= bal["date"]))
    if manual_active:
        bal = {"date": manual["date"], "amount": float(manual["amount"])}
        for it in act:
            if it["id"] in manual.get("paid_ids", []) or (it["kind"] == "income" and manual.get("salary_in")):
                it["paid_this_month"] = True
    # Paid but not debited yet: the balance still contains it. A balance typed in on a later day already is without it.
    for it in act:
        mark = it["marked_paid"] if it["account"] == MAIN else None
        it["pending_debit"] = mark["amount"] if mark and not (manual_active and manual["date"] > mark["paid_on"]) else 0
    pending = round(sum(i["pending_debit"] for i in act), 2)
    open_bills = [
        {"id": i["id"], "name": i["name"], "amount": round(_chf(i["amount"], i["currency"], rate), 2),
         "day": i["typical_day"], "kind": i["kind"]}
        for i in act if i["account"] == MAIN and i["kind"] in CASH_KINDS and i["due_this_month"]
        and not i["paid_this_month"]
    ]
    open_bills.sort(key=lambda b: b["day"] or 99)
    reserve_items = [
        {"id": i["id"], "name": i["name"],
         "share": round(_reserve_share(i, i["actual"], date(cy, cm, 1), i["cycle_months"]), 2),
         "amount": i["amount"], "months": i["months"]}
        for i in act if i["account"] == MAIN and i["kind"] in ("periodic", "saving")
    ]
    reserve_now = sum(r["share"] for r in reserve_items)
    salary = next((i for i in act if i["kind"] == "income"), None)
    salary_open = bool(salary and not salary["paid_this_month"])
    balance = bal["amount"] if bal else None
    transferable_now = None if balance is None else balance - pending - sum(b["amount"] for b in open_bills) - reserve_now - buffer
    spending_tr = next((i for i in items if i["kind"] == "transfer" and i["account"] == SPENDING), None)
    loan_tr = next((i for i in items if i["kind"] == "transfer" and i["account"] == loan_name), None)
    with_slips = {r[0] for r in conn.execute("SELECT DISTINCT item_id FROM pay_slips")}
    today_view = {
        "date": today.isoformat(),
        # budget month = salary cycle; the bank data is only known up to the statement date
        "cycle_month": cyc.label(), "cycle_start": cyc.start.isoformat(),
        "cycle_end": (cyc.end - timedelta(days=1)).isoformat(),
        "statement_date": statement_date,
        "main_balance": balance, "main_balance_date": bal["date"] if bal else None,
        "balance_source": "manual" if manual_active else "bank",
        "manual": manual if manual_active else None,
        "main_bills_this_month": [
            {"id": i["id"], "name": i["name"], "amount": round(_chf(i["amount"], i["currency"], rate), 2),
             "day": i["typical_day"], "paid": i["paid_this_month"],
             "marked": i["marked_paid"], "pending": i["pending_debit"],
             "slip": None if i["paid_this_month"] else slips.public(slips.for_item(conn, i["id"], hits.get(i["id"], []), cyc.start, i["amount"], i["currency"])),
             "slip_missing": not i["paid_this_month"] and i["id"] in with_slips,
             "paid_by_bank": bool(i["actual"] and i["actual"].get("found") and i["actual"]["this_month"] >= 0.5 * (i["amount"] or 1))}
            for i in sorted(act, key=lambda x: x["typical_day"] or 99)
            if i["account"] == MAIN and i["kind"] in CASH_KINDS and i["due_this_month"]],
        "pending_total": pending,
        "open_bills": open_bills, "open_total": round(sum(b["amount"] for b in open_bills), 2),
        "reserve_items": reserve_items, "reserve_now": round(reserve_now, 2), "buffer": buffer,
        "transferable_now": None if transferable_now is None else round(transferable_now, 2),
        "salary_open": salary_open,
        "salary_expected": round(salary["amount"], 2) if salary else None,
        "salary_day": salary["typical_day"] if salary else None,
        "transferable_after_salary": None if transferable_now is None or not salary_open
        else round(transferable_now + salary["amount"], 2),
        "moved_to_spending": spending_tr["actual"]["this_month"] if spending_tr and spending_tr["actual"]
        and spending_tr["actual"].get("found") else 0,
        "loan_done_eur": loan_tr["actual"]["this_month"] if loan_tr and loan_tr["actual"]
        and loan_tr["actual"].get("found") else 0,
        "loan_plan_eur": round(loan_eur, 2),
    }

    calendar = _calendar(act, cyc, rate)

    return {"settings": st, "roles": {k: v["label"] for k, v in rl.items()}, "items": items, "budget": budget, "today": today_view, "calendar": calendar,
            "groups": _groups(act, rate, budget), "forecast": _forecast(act, today, None if balance is None else balance - pending, rate, bal, cyc),
            "sheet_findings": json.loads(st.get("sheet_findings") or "[]"),
            "not_in_plan": _not_in_plan(conn, items)}


def _salary_account(conn, salary_item) -> str | None:
    """The account the salary arrives on most often (main account when no account is set)."""
    if not salary_item or not salary_item["match"]:
        return None
    rx, n = re.compile(salary_item["match"], re.I), defaultdict(int)
    for acc, cp, ds in conn.execute("""SELECT account_id, COALESCE(counterparty,''), COALESCE(description,'') FROM transactions
                                       WHERE amount > 0 ORDER BY booking_date DESC LIMIT 5000"""):
        if rx.search(cp) or rx.search(ds):
            n[acc] += 1
    return max(n, key=n.get) if n else None


def _calendar(act: list[dict], cyc: Cycle, rate: float) -> list[dict]:
    """Annual & quarterly payments for the next 12 budget months (salary cycles, starting with the current one),
    plus the sinking fund that pays them: every item is saved up linearly from its previous due month to the next.
      needed  reserve that must be on the main account when the month starts (its own bills included, they are paid from it)
      after   what stays in the reserve once the month's bills are paid
      save    what goes into the reserve during the month, so that `needed` of the next month is there"""
    periodic = [i for i in act if i["kind"] in ("periodic", "saving") and i["account"] == MAIN and _months(i)]

    def level(y: int, m: int) -> tuple[float, list[dict]]:
        due, total = [], 0.0
        for i in periodic:
            amt = _chf(i["amount"], i["currency"], rate)
            if m in i["cycle_months"]:
                due.append({"name": i["name"], "amount": round(amt, 2), "kind": i["kind"], "account": i["account"]})
                total += amt
            else:
                total += _chf(_reserve_share(i, None, date(y, m, 1), i["cycle_months"]), i["currency"], rate)
        return total, due

    out = []
    months = [_next_ym(*cyc.month, k) for k in range(13)]
    levels = [level(y, m) for y, m in months]
    for k, (y, m) in enumerate(months[:12]):
        needed, due = levels[k]
        paid = sum(d["amount"] for d in due)
        after = needed - paid
        out.append({"month": f"{y}-{m:02d}", "items": due, "total": round(paid, 2), "needed": round(needed, 2),
                    "after": round(after, 2), "save": round(levels[k + 1][0] - after, 2)})
    return out


def _not_in_plan(conn, items) -> list[dict]:
    """Recurring payments in the bank data that no plan item covers."""
    from . import spending
    rows = conn.execute(
        """SELECT id, booking_date, amount, counterparty, description, COALESCE(category,'external') AS category
           FROM transactions WHERE currency = 'CHF' AND COALESCE(category,'external') != 'internal'""").fetchall()
    rows = spending.classify([dict(r) for r in rows], spending.overrides(conn))
    end = max((r["booking_date"] for r in rows), default=date.today().isoformat())
    rxs = [re.compile(i["match"], re.I) for i in items if i["match"]]
    out = []
    for r in spending.recurring(rows, end):
        if not r["active"] or any(rx.search(r["name"]) or rx.search(r["merchant"]) for rx in rxs):
            continue
        out.append({k: r[k] for k in ("name", "merchant", "category", "interval", "amount", "annual", "last")})
    return out


# ---------------------------------------------------------------- views for the charts
GROUPS = [  # fixed order = fixed colour in the UI (first seven keep their old colours)
    ("housing", "Housing"), ("taxes", "Tax reserve"), ("loans", "Loans"), ("health", "Health & fitness"),
    ("family", "Family support"), ("subs", "Subscriptions & digital"), ("annual", "Annual & quarterly"),
    ("mobility", "Car & mobility"), ("fees", "Bank & account fees"), ("internet", "Internet"),
    ("pension", "Pension savings"), ("other", "Other"),
]
# The plan item's section decides the group, so moving an item is a matter of editing its section in the plan.
SECTION_GROUP = {
    "housing": "housing", "taxes": "taxes", "loans": "loans", "insurance": "health", "health": "health",
    "family": "family", "digital services": "subs", "subscriptions": "subs",
    "transfers": "subs",  # fixed transfers you make yourself are settlements of shared subscriptions
    "mobility": "mobility", "bank fees": "fees", "credit card": "card", "internet": "internet",
    "pension": "pension",  # paid in every month (kind 'monthly'); a yearly payment (kind 'saving') stays in the reserve
}


def _group_of(it: dict) -> str:
    if it["kind"] in ("periodic", "saving"):
        return "annual"
    sec = (it["section"] or "").lower()
    return SECTION_GROUP.get(sec, "loans" if it["kind"] == "loan" else "other")


def _groups(act: list[dict], rate: float, budget: dict) -> dict:
    """Monthly fixed costs per group (CHF) for the donut. The credit card bill is no fixed cost (it is whatever was
    bought with the card); the fixed subscriptions on the card (kind 'card') count instead. Transfers are no costs.
    The bill still leaves the main account, so it stays in its bills and the forecast."""
    out = {k: {"key": k, "label": l, "amount": 0.0, "items": []} for k, l in GROUPS}
    for it in act:
        if it["kind"] in ("income", "transfer") or _group_of(it) == "card":
            continue
        g = out[_group_of(it)]
        v = _chf(_per_month(it), it["currency"], rate)
        g["amount"] += v
        g["items"].append({"id": it["id"], "name": it["name"], "amount": round(v, 2)})
    groups = [dict(g, amount=round(g["amount"], 2)) for g in out.values() if g["amount"] > 0]
    fixed = sum(g["amount"] for g in groups)
    return {"income": budget["income"], "fixed": round(fixed, 2), "free": round(budget["income"] - fixed, 2),
            "groups": groups}


def _forecast(act: list[dict], today: date, balance: float | None, rate: float, bal_row, cyc: Cycle) -> dict:
    """Projected main account balance per day from the last balance to the end of the next salary cycle, from the plan:
    salary in, bills out. Transfers to the everyday account are left out on purpose: the gap above the 'must stay' line is
    what can be moved."""
    if balance is None:
        return {"points": [], "events": []}
    nxt = _next_ym(*cyc.month)
    end = cyc.start_of(*_next_ym(*nxt)) - timedelta(days=1)
    start = date.fromisoformat(bal_row["date"]) if bal_row else today
    events = []
    for it in act:
        if it["account"] != MAIN or it["kind"] not in ("income",) + CASH_KINDS:
            continue
        amount = _chf(it["amount"], it["currency"], rate) * (1 if it["kind"] == "income" else -1)
        for (y, m), is_current in ((cyc.month, True), (nxt, False)):
            if _months(it) and m not in it["cycle_months"]:
                continue
            if is_current and it["paid_this_month"]:
                continue
            d = cyc.date_in(y, m, it["typical_day"])
            if is_current and d <= start:  # overdue / should have happened: assume it comes right after today
                d = max(today, start) + timedelta(days=1)
            events.append({"date": d.isoformat(), "name": it["name"], "amount": round(amount, 2), "kind": it["kind"]})
    events.sort(key=lambda e: (e["date"], -e["amount"]))
    points, bal_now, i = [], balance, 0
    d = start
    while d <= end:
        day_events = [e for e in events if e["date"] == d.isoformat()]
        bal_now += sum(e["amount"] for e in day_events)
        points.append({"date": d.isoformat(), "balance": round(bal_now, 2), "events": day_events})
        d += timedelta(days=1)
    return {"points": points, "events": events, "start": start.isoformat(), "end": end.isoformat()}
