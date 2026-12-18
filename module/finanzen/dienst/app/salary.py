"""Salary history: every pay month since the first job, stored in the app's own database.

One row per month and payment: the main pay (`kind='main'`) and anything on top (`kind='extra'`: bonus, referral,
side job, refund). Amounts stay in the currency they were paid in; the page converts for display.
Each row says where it comes from (`origin`: payslip file, salary certificate, the old workbook …) and how sure it is
(`status`: actual = from a payslip or the workbook, estimated = reconstructed, e.g. from a yearly salary certificate,
planned = not paid yet).

New months come in by uploading a payslip PDF or by hand on the page. Swiss payslips with the usual wage type numbers
(500 BRUTTOLOHN, 800 NETTOLOHN) are read; other layouts go into your own files, see `own_layouts`.
"""

from __future__ import annotations

import importlib.util
import re
import sqlite3
from statistics import median

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS salary_entries (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    month     TEXT NOT NULL,                 -- YYYY-MM (month paid)
    kind      TEXT NOT NULL,                 -- 'main' | 'extra'
    payer     TEXT NOT NULL,                 -- employer / payer
    label     TEXT NOT NULL DEFAULT '',      -- what it is: 'Salary', 'Performance bonus', 'Side job', …
    currency  TEXT NOT NULL,                 -- 'CHF' | 'EUR'
    gross     REAL,
    net       REAL,                          -- credited to the account
    status    TEXT NOT NULL DEFAULT 'actual',  -- actual | estimated | planned
    origin    TEXT,                          -- source document
    note      TEXT,
    UNIQUE (month, kind, payer, label)
);
"""

# Yearly average CHF per EUR (ECB reference rates, rounded). Later years use the app's own 'eur_chf' setting.
CHF_PER_EUR = {2009: 1.510, 2010: 1.380, 2011: 1.233, 2012: 1.205, 2013: 1.231, 2014: 1.215, 2015: 1.068,
               2016: 1.090, 2017: 1.112, 2018: 1.155, 2019: 1.112, 2020: 1.071, 2021: 1.081, 2022: 1.005,
               2023: 0.972, 2024: 0.953, 2025: 0.937}
_GRANT = re.compile(r"baf[öo]g", re.I)  # student grant, not a salary
FIELDS = ("month", "kind", "payer", "label", "currency", "gross", "net", "status", "origin", "note")


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


# ---------------------------------------------------------------- write side
def upsert(conn: sqlite3.Connection, e: dict) -> None:
    """Insert or replace one payment (same month, kind, payer and label = the same payment)."""
    init(conn)
    row = {k: e.get(k) for k in FIELDS}
    for k in ("gross", "net"):
        row[k] = None if row[k] in (None, "") else float(row[k])
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", row["month"] or ""):
        raise ValueError("month must be YYYY-MM")
    if row["kind"] not in ("main", "extra"):
        raise ValueError("kind must be main or extra")
    if not (row["payer"] or "").strip():
        raise ValueError("payer is required")
    if row["currency"] not in ("CHF", "EUR"):
        raise ValueError("currency must be CHF or EUR")
    if row["gross"] is None and row["net"] is None:
        raise ValueError("gross or net is required")
    if row["status"] not in ("actual", "estimated", "planned"):
        row["status"] = "actual"
    row["label"] = (row["label"] or "").strip() or ("Salary" if row["kind"] == "main" else "Extra")
    row["payer"] = row["payer"].strip()
    conn.execute(f"""INSERT INTO salary_entries ({", ".join(FIELDS)}) VALUES ({", ".join(":" + k for k in FIELDS)})
                     ON CONFLICT (month, kind, payer, label) DO UPDATE SET
                     currency = excluded.currency, gross = excluded.gross, net = excluded.net, status = excluded.status,
                     origin = excluded.origin, note = excluded.note""", row)


def replace_month(conn: sqlite3.Connection, month: str, entries_: list[dict]) -> None:
    """A payslip is the whole truth for its month and employer: drop what that employer had there (and estimates or
    imported rows of the month), store its entries. Another employer's payslip of the same month stays."""
    init(conn)
    payer = entries_[0]["payer"]
    conn.execute("""DELETE FROM salary_entries WHERE month = ? AND (payer = ? OR status != 'actual'
                    OR origin LIKE 'Workbook%')""", (month, payer))
    for e in entries_:
        upsert(conn, e)


def delete(conn: sqlite3.Connection, entry_id: int) -> None:
    conn.execute("DELETE FROM salary_entries WHERE id = ?", (entry_id,))


# ---------------------------------------------------------------- payslip PDFs
MONTHS_EN = {m: i for i, m in enumerate(["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
                                         "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"], 1)}
MONTHS_DE = {m: i for i, m in enumerate(["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
                                         "September", "Oktober", "November", "Dezember"], 1)}
AMOUNT = r"(-?\d{1,3}(?:[’' ]\d{3})*\.\d{2})"


def amount(s: str) -> float:
    return float(re.sub(r"[’'\s]", "", s))


def swiss_payslip(text: str) -> dict | None:
    """Swiss wage sheet ("Lohnblatt") with wage type numbers; the first line names the employer."""
    m = re.search(r"Lohnblatt\s+(\S+)\s+(\d{4})", text)
    if not m or m.group(1) not in MONTHS_DE:
        return None
    gross = re.search(r"500\s+BRUTTOLOHN\s+" + AMOUNT, text)
    net = re.search(r"800\s+NETTOLOHN\s+" + AMOUNT, text)
    if not gross or not net:
        raise ValueError("payslip without BRUTTOLOHN / NETTOLOHN")
    return {"month": f"{m.group(2)}-{MONTHS_DE[m.group(1)]:02d}", "payer": text.strip().splitlines()[0].strip(),
            "gross": amount(gross.group(1)), "net": amount(net.group(1)),
            "lines": [(l.group(1), amount(l.group(2)))
                      for l in re.finditer(r"^\s*[1-4]\d\d\s+(.+?)\s+\d+\.\d{2}\s+\S+\s+" + AMOUNT + r"\s*$", text, re.M)]}


def own_layouts() -> list:
    """Readers for your employers' payslips: every *.py in DATA_DIR/payslip_layouts with a function
    `read(text) -> dict | None` (keys like swiss_payslip; None = not this layout). They stay on your computer,
    run before the built-in one and may import `amount`, `AMOUNT`, `MONTHS_DE`, `MONTHS_EN` from app.salary."""
    out = []
    for f in sorted((config.DATA_DIR / "payslip_layouts").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"payslip_layout_{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out.append(mod.read)
    return out


def parse_payslip(text: str, origin: str | None = None) -> list[dict]:
    """Entries of one payslip. Raises ValueError for an unknown layout."""
    slip = next((r for read in [*own_layouts(), swiss_payslip] if (r := read(text))), None)
    if not slip:
        raise ValueError("unknown payslip layout – add the month by hand")
    month, payer, gross_total, net_total = slip["month"], slip["payer"], slip["gross"], slip["net"]
    currency = slip.get("currency", "CHF")
    lines = [(re.sub(r"\s+", " ", n).strip(), a) for n, a in slip["lines"]]

    # one-off payments (bonus payouts, referral bonus) are extras; regular parts (salary, allowances, the monthly
    # bonus advance) stay in the main pay
    one_off = lambda n: bool(re.search(r"bonus", n, re.I)) and not re.search(r"akonto", n, re.I)  # noqa: E731
    extras = [(n, a) for n, a in lines if one_off(n)]
    regular = [f"{n} {a:,.2f}".replace(",", "'") for n, a in lines if not one_off(n)]
    out = [{"month": month, "kind": "main", "payer": payer, "label": "Salary", "currency": currency,
            "gross": round(gross_total - sum(a for _, a in extras), 2), "net": net_total, "status": "actual",
            "origin": origin, "note": " + ".join(regular) or None}]
    for name, a in extras:
        label = "Referral bonus" if re.search(r"referral", name, re.I) else "Performance bonus"
        prev = next((e for e in out[1:] if e["label"] == label), None)
        if prev:  # e.g. two referral tranches in one month
            prev["gross"] = round(prev["gross"] + a, 2)
            prev["note"] += f"; {name}"
        else:
            out.append({"month": month, "kind": "extra", "payer": payer, "label": label, "currency": currency,
                        "gross": a, "net": None, "status": "actual", "origin": origin, "note": name})
    return out


def import_payslip(conn: sqlite3.Connection, data: bytes, filename: str) -> dict:
    from .connectors.ubs_pdf import pdf_to_text
    found = parse_payslip(pdf_to_text(data), origin=f"Payslip {filename}")
    replace_month(conn, found[0]["month"], found)
    return {"month": found[0]["month"], "payer": found[0]["payer"],
            "gross": round(sum(e["gross"] or 0 for e in found), 2), "net": found[0]["net"], "entries": len(found)}


# ---------------------------------------------------------------- read side
def _eur_per_chf(conn: sqlite3.Connection, year: int) -> float:
    if year in CHF_PER_EUR:
        return 1 / CHF_PER_EUR[year]
    has = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'plan_settings'").fetchone()
    row = conn.execute("SELECT value FROM plan_settings WHERE key = 'eur_chf'").fetchone() if has else None
    return 1 / float(row[0]) if row else 1 / 0.93


def _employer(name: str | None) -> str:
    """'Muster/Schweiz' and 'Muster Schweiz' are one employer; 'A +B' (handover month) counts as A."""
    s = re.sub(r"\s+", " ", (name or "").replace("/", " ")).strip()
    return s.split(" +")[0].strip() or "Unknown"


def entries(conn: sqlite3.Connection) -> list[dict]:
    init(conn)
    return [dict(r) for r in conn.execute("SELECT * FROM salary_entries ORDER BY month, kind DESC, id")]


def overview(conn: sqlite3.Connection, ccy: str = "CHF") -> dict:
    """Everything the page shows, converted to `ccy` (CHF or EUR) with yearly average rates."""
    ccy = "EUR" if ccy == "EUR" else "CHF"
    rows = entries(conn)
    if not rows:
        return {"currency": ccy, "months": [], "years": [], "phases": [], "kpis": None, "rates": {}}
    rates: dict[int, float] = {}

    def conv(amount: float | None, cur: str, year: int) -> float:
        if not amount:
            return 0.0
        if cur == ccy:
            return amount
        r = rates.setdefault(year, _eur_per_chf(conn, year))
        return amount * r if ccy == "EUR" else amount / r

    by_month: dict[str, dict] = {}
    for r in rows:
        y = int(r["month"][:4])
        m = by_month.setdefault(r["month"], {"month": r["month"], "gross": 0.0, "net": 0.0, "main_gross": 0.0,
                                              "main_net": 0.0, "extra_gross": 0.0, "extra_net": 0.0, "source": None,
                                              "raw_source": None, "grant": False, "paid_in": None,
                                              "orig_gross": None, "orig_net": None, "projected": False,
                                              "estimated": False, "origins": [], "notes": [], "extras": [],
                                              "entries": []})
        g, n = conv(r["gross"], r["currency"], y), conv(r["net"], r["currency"], y)
        m["entries"].append(r)
        m["projected"] |= r["status"] == "planned"
        m["estimated"] |= r["status"] == "estimated"
        if r["origin"] and r["origin"] not in m["origins"]:
            m["origins"].append(r["origin"])
        if r["note"] and r["note"] not in m["notes"]:
            m["notes"].append(r["note"])
        if r["kind"] == "main" and m["source"] is None:
            m.update(source=_employer(r["payer"]), raw_source=r["payer"], grant=bool(_GRANT.search(r["payer"])),
                     paid_in=r["currency"], orig_gross=r["gross"], orig_net=r["net"])
            m["main_gross"] += g
            m["main_net"] += n
        else:
            m["extras"].append({"source": r["label"] if r["payer"] == m["raw_source"] else r["payer"],
                                "payer": r["payer"], "label": r["label"], "gross": g or None, "net": n or None})
            m["extra_gross"] += g
            m["extra_net"] += n
        m["gross"] += g
        m["net"] += n
    months = list(by_month.values())
    for m in months:
        m["note"] = "; ".join(m.pop("notes")) or None

    years: dict[int, dict] = {}
    for m in months:
        y = years.setdefault(int(m["month"][:4]), {"year": int(m["month"][:4]), "gross": 0.0, "net": 0.0,
                                                   "main_gross": 0.0, "extra_gross": 0.0, "grant_gross": 0.0,
                                                   "months": 0, "projected_months": 0, "estimated_months": 0,
                                                   "chf": False})
        for k in ("gross", "net", "main_gross", "extra_gross"):
            y[k] += m[k]
        if m["grant"]:
            y["grant_gross"] += m["main_gross"]
            y["main_gross"] -= m["main_gross"]
        y["months"] += 1
        y["projected_months"] += m["projected"]
        y["estimated_months"] += m["estimated"]
        y["chf"] = y["chf"] or m["paid_in"] == "CHF"

    # jobs: who paid, from when to when (main payers and side jobs of other payers)
    phases: list[dict] = []
    open_: dict[str, dict] = {}
    last_main: dict | None = None
    for m in months:
        if m["source"] and "+" in (m["raw_source"] or "") and last_main and last_main["name"].startswith(m["source"]):
            m["source"] = last_main["name"]  # handover month 'A +B' stays with A
        payers = [(m["source"], m["main_gross"] or m["main_net"], "main")] if m["source"] else []
        payers += [(_employer(e["payer"]), e["gross"] or e["net"] or 0, "extra") for e in m["extras"]
                   if e["label"] in ("Side job", "Salary") and e["payer"] != m["raw_source"]]
        for name, amount, kind in payers:
            p = open_.get(name)
            if p is None or p["end"] < _prev(_prev(m["month"])):  # a one-month gap does not end a job
                p = {"name": name, "start": m["month"], "end": m["month"], "kind": kind, "months": 0,
                     "grant": bool(_GRANT.search(name)), "chf": False, "amounts": [], "projected": False}
                phases.append(p)
                open_[name] = p
            p["end"] = m["month"]
            p["months"] += 1
            p["projected"] = p["projected"] or m["projected"]
            p["chf"] = p["chf"] or (kind == "main" and m["paid_in"] == "CHF")
            if not m["projected"] and amount:
                p["amounts"].append(amount)
            if kind == "main":
                p["kind"] = "main"
                last_main = p
    for p in phases:
        a = p.pop("amounts")
        p["first_gross"], p["last_gross"] = (_regular(a[:3]), _regular(a[-6:])) if a else (None, None)
        p["total_gross"] = sum(a)

    actual = [m for m in months if not m["projected"]]
    work = [m for m in actual if not m["grant"] and m["main_gross"]]
    full_years = [y for y in years.values() if y["months"] == 12]  # a year with forecast months counts, flagged
    kpis = {
        "start": months[0]["month"],
        "actual_until": actual[-1]["month"] if actual else None,
        "regular_gross": _regular([m["main_gross"] for m in work[-6:]]),
        "regular_net": _regular([m["main_net"] for m in work[-6:]]),
        "current_employer": work[-1]["source"] if work else None,
        "latest_year": full_years[-1] if full_years else None,
        "lifetime_gross": sum(m["gross"] for m in actual),
        "lifetime_net": sum(m["net"] for m in actual),
        "employers": len({p["name"] for p in phases if not p["grant"]}),
        "estimated_months": sum(m["estimated"] for m in months),
    }
    return {"currency": ccy, "rates": {str(y): round(1 / r, 4) for y, r in sorted(rates.items())},
            "months": months, "years": list(years.values()), "phases": phases, "kpis": kpis}


def _prev(month: str) -> str:
    y, m = int(month[:4]), int(month[5:])
    return f"{y - (m == 1):04d}-{12 if m == 1 else m - 1:02d}"


def _regular(values: list[float]) -> float | None:
    """Typical monthly pay: the median, so a bonus month does not count as the salary."""
    v = [x for x in values if x]
    return median(v) if v else None
