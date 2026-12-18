"""Wealth: what you own and owe, in one place.

Bank accounts (incl. sub-accounts such as pockets) come straight from the synced balances. Everything that is not synced
(pillar 3a, a securities depot, crypto, a rent deposit, loans …) is an *asset* with dated valuations: each statement
or document you read adds one value with its date and source, so the page always says how fresh a number is.
A securities asset can also carry its positions (holdings) as of a date.

Kinds and how they count
  pension3a   tied pension (pillar 3a): yours, but locked until retirement
  pension2    occupational pension fund (2nd pillar, BVG / vested benefits): yours, locked until retirement
  securities  shares / ETFs / funds in a depot
  crypto      crypto holdings
  cash        cash outside the synced banks (e.g. a broker's cash, a foreign current account)
  deposit     money parked with someone else (rent deposit)
  loan        debt: counted negative
`share` (percent) is the part that is economically yours: a loan someone else repays half of has share 50.

No personal amounts live in this file: they are entered in the UI or by a one-off import and stored in the database.
"""

from __future__ import annotations

import json
import re
from bisect import bisect_right
from datetime import date, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,
    name        TEXT NOT NULL,
    institution TEXT,
    currency    TEXT NOT NULL DEFAULT 'CHF',
    share       REAL NOT NULL DEFAULT 100,
    note        TEXT,
    active      INTEGER NOT NULL DEFAULT 1,
    sort        INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS asset_values (
    asset_id INTEGER NOT NULL REFERENCES assets(id),
    date     TEXT NOT NULL,
    value    REAL NOT NULL,
    currency TEXT NOT NULL,
    source   TEXT,
    PRIMARY KEY (asset_id, date)
);
CREATE TABLE IF NOT EXISTS holdings (
    asset_id INTEGER NOT NULL REFERENCES assets(id),
    date     TEXT NOT NULL,
    name     TEXT NOT NULL,
    isin     TEXT,
    quantity REAL,
    value    REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'CHF',
    PRIMARY KEY (asset_id, date, name)
);
"""
KINDS = ("pension3a", "pension2", "securities", "crypto", "cash", "deposit", "loan")
GROUPS = [  # fixed order = fixed colour in the UI
    ("bank", "Bank accounts"), ("taxes", "Tax reserve (earmarked)"), ("pension3a", "Pillar 3a"), ("pension2", "Pension fund (BVG)"),
    ("securities", "Securities"), ("crypto", "Crypto"),
    ("cash", "Other cash"), ("deposit", "Deposits"), ("loan", "Debts"),
]
_CHF_PER = {"CHF": 1.0, "EUR": 0.93, "USD": 0.80, "GBP": 1.07}   # rough defaults; EUR follows the plan's setting, more in setting 'fx'


def _fx_default() -> dict[str, float]:
    """Base currency per unit (config.BASE_CURRENCY)."""
    from .config import BASE_CURRENCY
    base = _CHF_PER.get(BASE_CURRENCY, 1.0)
    return {k: v / base for k, v in _CHF_PER.items()} | {BASE_CURRENCY: 1.0}
STALE_DAYS = 45
# Bank accounts / pockets that hold money put aside for taxes: still yours on paper, but owed to the tax office.
# They count towards the gross amounts, are shown apart, and "free" net worth leaves them out.
EARMARKED = re.compile(r"\btax(es)?\b|steuer", re.I)
BALANCE_TYPES = ("CLBD", "closingBooked", "ITBD", "interimBooked", "XPCD", "expected", "ITAV", "CLAV", "XBKD")


def init(conn) -> None:
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(assets)")}
    if "invested" not in cols:  # money put in (cost basis), to show gain / loss; optional
        conn.execute("ALTER TABLE assets ADD COLUMN invested REAL")
        conn.execute("ALTER TABLE assets ADD COLUMN invested_currency TEXT")
    if "counted" not in cols:   # checkbox on the wealth page: 0 = listed, but left out of every total and the history
        conn.execute("ALTER TABLE assets ADD COLUMN counted INTEGER NOT NULL DEFAULT 1")
    conn.execute("CREATE TABLE IF NOT EXISTS account_settings (account_id TEXT PRIMARY KEY, counted INTEGER NOT NULL DEFAULT 1)")


def fx(conn) -> dict[str, float]:
    rates = _fx_default()
    row = conn.execute("SELECT value FROM plan_settings WHERE key = 'eur_chf'").fetchone()
    if row:
        rates["EUR"] = float(row[0])
    row = conn.execute("SELECT value FROM plan_settings WHERE key = 'fx'").fetchone()
    if row:
        rates.update({k.upper(): float(v) for k, v in json.loads(row[0]).items()})
    return rates


def _chf(v: float, cur: str, rates: dict) -> float | None:
    from .config import BASE_CURRENCY
    r = rates.get((cur or BASE_CURRENCY).upper())
    return None if r is None else v * r


# ---------------------------------------------------------------- writes
def save_asset(conn, a: dict) -> int:
    init(conn)
    fields = {k: a[k] for k in ("kind", "name", "institution", "currency", "share", "note", "active", "sort",
                                 "invested", "invested_currency", "counted") if k in a}
    if "counted" in fields:
        fields["counted"] = int(bool(fields["counted"]))
    if "kind" in fields and fields["kind"] not in KINDS:
        raise ValueError(f"unknown kind {fields['kind']}")
    if a.get("id"):
        sets = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(f"UPDATE assets SET {sets} WHERE id = ?", (*fields.values(), a["id"]))
        return int(a["id"])
    cols = ", ".join(fields)
    return conn.execute(f"INSERT INTO assets ({cols}) VALUES ({', '.join('?' * len(fields))})",
                        tuple(fields.values())).lastrowid


def add_value(conn, asset_id: int, day: str, value: float, currency: str, source: str | None = None) -> None:
    init(conn)
    date.fromisoformat(day)
    conn.execute("INSERT OR REPLACE INTO asset_values VALUES (?, ?, ?, ?, ?)",
                 (asset_id, day, float(value), currency.upper(), source))


def set_account_counted(conn, account_id: str, counted: bool) -> None:
    """Checkbox for a synced bank account: count it in net worth and history, or only list it."""
    init(conn)
    conn.execute("""INSERT INTO account_settings (account_id, counted) VALUES (?, ?)
                    ON CONFLICT(account_id) DO UPDATE SET counted = excluded.counted""", (account_id, int(bool(counted))))


def delete_value(conn, asset_id: int, day: str) -> None:
    conn.execute("DELETE FROM asset_values WHERE asset_id = ? AND date = ?", (asset_id, day))


def set_holdings(conn, asset_id: int, day: str, rows: list[dict], also_value: str | None = None) -> None:
    """Replace the positions of one depot on one date; with also_value, their sum becomes that date's valuation."""
    init(conn)
    conn.execute("DELETE FROM holdings WHERE asset_id = ? AND date = ?", (asset_id, day))
    for r in rows:
        conn.execute("INSERT INTO holdings VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (asset_id, day, r["name"], r.get("isin"), r.get("quantity"), float(r["value"]),
                      (r.get("currency") or "CHF").upper()))
    if also_value:
        cur = (rows[0].get("currency") or "CHF").upper() if rows else "CHF"
        add_value(conn, asset_id, day, sum(float(r["value"]) for r in rows), cur, also_value)


# ---------------------------------------------------------------- the picture
def _bank_accounts(conn, rates: dict, all_rows: bool = False) -> list[dict]:
    rows = conn.execute(f"""
        SELECT a.id, a.bank, a.name, a.currency,
               (SELECT amount FROM balances b WHERE b.account_id = a.id AND b.type IN ({','.join('?' * len(BALANCE_TYPES))})
                  ORDER BY b.date DESC, CASE b.type WHEN 'CLBD' THEN 0 WHEN 'closingBooked' THEN 0
                                                    WHEN 'ITBD' THEN 1 WHEN 'interimBooked' THEN 1 ELSE 2 END LIMIT 1) AS balance,
               (SELECT MAX(date) FROM balances b WHERE b.account_id = a.id) AS date,
               COALESCE((SELECT s.counted FROM account_settings s WHERE s.account_id = a.id), 1) AS counted
        FROM accounts a ORDER BY a.bank, a.name""", BALANCE_TYPES).fetchall()
    out = []
    for r in rows:
        if not all_rows and (r["balance"] is None or abs(r["balance"]) < 0.005):
            continue
        chf = _chf(r["balance"] or 0, r["currency"], rates)
        label = f'{r["currency"]} account' if ":current:" in r["id"] else r["name"]
        out.append({"id": r["id"], "name": f'{r["bank"]} · {label}', "institution": r["bank"],
                    "group": "taxes" if EARMARKED.search(r["name"] or "") else "bank",
                    "currency": r["currency"], "value": round(r["balance"], 2),
                    "chf": None if chf is None else round(chf, 2), "date": r["date"], "source": "synced",
                    "counted": bool(r["counted"])})
    return out


def overview(conn, bank_history: list[dict] | None = None, today: date | None = None) -> dict:
    init(conn)
    today = today or date.today()
    rates = fx(conn)
    assets = [dict(r) for r in conn.execute("SELECT * FROM assets WHERE active = 1 ORDER BY sort, id")]
    values = {}
    for r in conn.execute("SELECT * FROM asset_values ORDER BY date"):
        values.setdefault(r["asset_id"], []).append(dict(r))
    for a in assets:
        hist = values.get(a["id"], [])
        last = hist[-1] if hist else None
        a["history"] = hist
        a["value"] = last["value"] if last else None
        a["value_currency"] = last["currency"] if last else a["currency"]
        a["date"] = last["date"] if last else None
        a["source"] = last["source"] if last else None
        chf = _chf(last["value"], last["currency"], rates) if last else None
        # a depot in several currencies (e.g. US and German shares): its positions on the valuation date are
        # converted one by one, so the total follows the current rates
        hrows = conn.execute("SELECT value, currency FROM holdings WHERE asset_id = ? AND date = ?",
                             (a["id"], last["date"])).fetchall() if last else []
        if hrows and len({h["currency"] for h in hrows}) > 1:
            parts = [_chf(h["value"], h["currency"], rates) for h in hrows]
            if None not in parts:
                chf = sum(parts)
        a["chf_full"] = None if chf is None else round(chf, 2)
        a["chf"] = None if chf is None else round(chf * a["share"] / 100 * (-1 if a["kind"] == "loan" else 1), 2)
        a["closed"] = bool(last and abs(last["value"]) < 0.005)      # last value 0: closed or paid off – needs no fresh value
        a["stale"] = bool(last and not a["closed"] and (today - date.fromisoformat(last["date"])).days > STALE_DAYS)
        a["estimated"] = bool(last and (last["source"] or "").lower().startswith("estimate"))
        inv = _chf(a["invested"], a["invested_currency"] or a["currency"], rates) if a.get("invested") else None
        a["invested_chf"] = None if inv is None else round(inv * a["share"] / 100, 2)
        a["gain_chf"] = None if inv is None or a["chf"] is None else round(a["chf"] - a["invested_chf"], 2)
        a["gain_pct"] = None if a["gain_chf"] is None or not a["invested_chf"] else round(a["gain_chf"] / a["invested_chf"] * 100, 1)
        hd = conn.execute("SELECT MAX(date) FROM holdings WHERE asset_id = ?", (a["id"],)).fetchone()[0]
        a["holdings_date"] = hd
        a["holdings"] = [dict(h) for h in conn.execute(
            "SELECT name, isin, quantity, value, currency FROM holdings WHERE asset_id = ? AND date = ? ORDER BY value DESC",
            (a["id"], hd))] if hd else []
    bank = _bank_accounts(conn, rates)

    # Positions with the checkbox off stay in the lists but count nowhere: not in totals, groups or the history
    for a in assets:
        a["counted"] = bool(a.get("counted", 1))
    counted = [a for a in assets if a["counted"]]
    left_out = {b["id"] for b in _bank_accounts(conn, rates, all_rows=True) if not b["counted"]}
    totals = {k: 0.0 for k, _ in GROUPS}
    for b in bank:
        if b["counted"]:
            totals[b["group"]] += b["chf"] or 0
    for a in counted:
        totals[a["kind"]] += a["chf"] or 0
    groups = [{"key": k, "label": l, "amount": round(totals[k], 2)} for k, l in GROUPS]
    gross = sum(v for k, v in totals.items() if k != "loan")
    return {
        "fx": rates, "bank": bank, "assets": assets, "groups": groups,
        "totals": {"net": round(gross + totals["loan"], 2), "gross": round(gross, 2), "debts": round(-totals["loan"], 2) + 0.0,
                   "earmarked": round(totals["taxes"], 2), "net_free": round(gross + totals["loan"] - totals["taxes"], 2),
                   "liquid": round(totals["bank"] + totals["cash"], 2),
                   "invested": round(totals["securities"] + totals["crypto"], 2),
                   "pension": round(totals["pension3a"] + totals["pension2"], 2)},
        "history": _history(counted, [r for r in bank_history or [] if r["account_id"] not in left_out], rates, today,
                            {b["id"] for b in _bank_accounts(conn, rates, all_rows=True) if b["group"] == "taxes"}),
        "stale": [a["name"] for a in counted if a["stale"]],
        "missing": [a["name"] for a in counted if a["value"] is None],
    }


def _history(assets: list[dict], bank_history: list[dict], rates: dict, today: date, earmarked: set | None = None,
             months: int | None = None) -> list[dict]:
    """Month-end values per group since the earliest valuation of any asset (all months unless `months` caps it): banks from
    their daily balances, assets as a step function (the latest valuation on or before the month end). Before that first
    valuation the assets would count as 0 and the curve would show a jump that never happened, so the series starts there.
    Months before the first synced bank balance are flagged `partial`: only the balances someone documented count there."""
    firsts = [a["history"][0]["date"] for a in assets if a["history"]]
    n = (today.year - date.fromisoformat(min(firsts)).year) * 12 + today.month - date.fromisoformat(min(firsts)).month + 1 if firsts else 24
    months = max(1, min(months or n, n))
    ends = []
    y, m = today.year, today.month
    for _ in range(months):
        ends.append(min(date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1), today))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    ends.reverse()
    by_acc: dict[str, list] = {}
    for r in bank_history:
        by_acc.setdefault(r["account_id"], []).append(r)
    for rows in by_acc.values():
        rows.sort(key=lambda r: r["date"])
    dates = {acc: [r["date"] for r in rows] for acc, rows in by_acc.items()}
    first_bank = min((d[0] for d in dates.values() if d), default=None)
    asset_dates = [(a, [v["date"] for v in a["history"]]) for a in assets]
    out = []
    for e in ends:
        iso = e.isoformat()
        point = {"date": iso, **{k: 0.0 for k, _ in GROUPS}}
        estimated = []
        for acc, rows in by_acc.items():
            i = bisect_right(dates[acc], iso)
            if i:
                last = rows[i - 1]
                point["taxes" if acc in (earmarked or ()) else "bank"] += _chf(last["amount"], last["currency"], rates) or 0
        for a, ds in asset_dates:
            i = bisect_right(ds, iso)
            if i:
                last = a["history"][i - 1]
                if (last["source"] or "").lower().startswith("estimate"):
                    estimated.append(a["name"])
                chf = (_chf(last["value"], last["currency"], rates) or 0) * a["share"] / 100
                point[a["kind"]] += -chf if a["kind"] == "loan" else chf
        point = {k: round(v, 2) if isinstance(v, float) else v for k, v in point.items()}
        point["net"] = round(sum(point[k] for k, _ in GROUPS), 2)
        point["net_free"] = round(point["net"] - point["taxes"], 2)
        point["estimated"] = estimated  # positions whose value that month is an estimate (e.g. purchases at cost)
        point["partial"] = bool(first_bank and iso < first_bank)    # no synced bank data yet: only documented balances
        out.append(point)
    return out
