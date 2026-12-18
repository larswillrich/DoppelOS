"""UBS "Account transactions" PDF export (Digital Banking → Account → Transactions → PDF).

The PDF has a real text layer (not a scan). pdftotext -layout turns it into stable columns:

    Trade date
    Booking date   Description              Debit      Credit   Value date      Balance
    23.10.2026     THE CAPITAL MARKETS ...             12,052.95 23.10.2026   11,591.05
    23.10.2026     SARL
                   salary payment

Every row carries the running balance, so the parse is self-checking: newer balance must equal
older balance + amount, and the footer "Turnover … (N transactions …)" must match.
Requires poppler's `pdftotext` (brew install poppler).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

from ..models import Account, Balance, ParsedStatement, Transaction, stable_id

BANK = "UBS"
NUM = r"-?\d{1,3}(?:[,'’]\d{3})*\.\d{2}"
DATE = r"\d{2}\.\d{2}\.\d{4}"

ROW = re.compile(
    rf"^\s*(?P<trade>{DATE})\s+(?P<desc>.*?)\s+(?P<amt>{NUM})\s+(?:(?P<val>{DATE})\s+)?(?P<bal>{NUM})\s*$"
)
BOOKING = re.compile(rf"^\s*(?P<book>{DATE})(?:\s+(?P<rest>.*))?$")
IBAN = re.compile(r"IBAN\s+(CH[0-9A-Z ]{15,30}?)\s{2,}")
HEADER_BAL = re.compile(rf"^\s*(?P<name>\S.*?)\s{{2,}}(?P<ccy>[A-Z]{{3}})\s+(?P<amt>{NUM})\s*$")
TURNOVER = re.compile(rf"Turnover\s+(?P<debit>{NUM})\s+(?P<credit>{NUM})")
TX_COUNT = re.compile(r"\((?P<n>\d+)\s+transactions")
NOISE = re.compile(
    r"(UBS Switzerland AG|PO Box, CH-|www\.ubs\.com|For all your questions|Displayed in Assets online"
    r"|^\s*ab\s*$|Closing balance|Opening balance)"
)


def _num(s: str) -> float:
    return float(re.sub(r"[,'’]", "", s))


def _iso(d: str) -> str:
    dd, mm, yyyy = d.split(".")
    return f"{yyyy}-{mm}-{dd}"


def pdf_to_text(data: bytes) -> str:
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("pdftotext not found — install with: brew install poppler")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        return subprocess.run([exe, "-layout", f.name, "-"], capture_output=True, check=True, text=True).stdout


def looks_like_ubs_transactions(text: str) -> bool:
    return "UBS Switzerland AG" in text and "Account transactions" in text and "IBAN CH" in text


@dataclass
class _Row:
    trade: str
    booking: str | None
    value: str | None
    amount: float
    balance: float
    name_parts: list[str]
    info_parts: list[str]


def _rows(text: str) -> list[_Row]:
    """Parsed rows, newest first (as printed)."""
    lines = text.splitlines()
    rows: list[_Row] = []
    cur: _Row | None = None
    expect_booking = False
    started = False
    for line in lines:
        if not started:
            started = line.strip().startswith("Booking date")
            continue
        if line.strip().startswith("Turnover"):
            break
        m = ROW.match(line)  # before the noise filter: UBS fee rows have "UBS Switzerland AG" as payee
        if not m and (NOISE.search(line) or "This printout is for information" in line):
            continue
        if m:
            cur = _Row(_iso(m["trade"]), None, _iso(m["val"]) if m["val"] else None,
                       _num(m["amt"]), _num(m["bal"]), [m["desc"].strip()], [])
            rows.append(cur)
            expect_booking = True
            continue
        if cur is None or not line.strip():
            expect_booking = False
            continue
        b = BOOKING.match(line) if expect_booking else None
        if b:
            cur.booking = _iso(b["book"])
            if b["rest"]:
                cur.name_parts.append(b["rest"].strip())
            expect_booking = False
        else:
            cur.info_parts.append(line.strip())
    return rows


def parse_text(text: str) -> list[ParsedStatement]:
    m = IBAN.search(text)
    if not m:
        return []
    iban = m.group(1).replace(" ", "")
    name, ccy = None, "CHF"
    for line in text.splitlines():
        h = HEADER_BAL.match(line)
        if h and not line.strip().startswith(("Turnover", "Closing", "Opening")):
            name, ccy = h["name"].strip(), h["ccy"]
            break

    account = Account(id=iban, bank=BANK, currency=ccy, iban=iban, name=f"UBS {name}" if name else f"UBS {ccy}")
    rows = _rows(text)

    txs: list[Transaction] = []
    day_balance: dict[str, float] = {}
    for r in rows:
        booking = r.booking or r.trade
        # trade date + amount + balance-after uniquely identifies a booking, also across overlapping exports
        txs.append(
            Transaction(
                id=stable_id(iban, r.trade, f"{r.amount:.2f}", f"{r.balance:.2f}"),
                booking_date=booking,
                value_date=r.value,
                amount=r.amount,
                currency=ccy,
                counterparty=" ".join(p for p in r.name_parts if p) or None,
                description="; ".join(p.rstrip(";").strip() for p in r.info_parts) or None,
            )
        )
        day_balance.setdefault(r.trade, r.balance)  # rows are newest-first → first seen = end of day

    balances = [Balance(d, "CLBD", b, ccy) for d, b in day_balance.items()]
    return [ParsedStatement(account=account, transactions=txs, balances=balances)]


def check(text: str) -> dict:
    """Self-check against the running balance and the footer totals."""
    rows = _rows(text)
    chain_errors = [
        (newer.trade, newer.amount)
        for newer, older in zip(rows, rows[1:])
        if abs(older.balance + newer.amount - newer.balance) > 0.005
    ]
    out = {"rows": len(rows), "balance_chain_errors": len(chain_errors)}
    if (t := TURNOVER.search(text)) and (n := TX_COUNT.search(text)):
        debit = round(sum(r.amount for r in rows if r.amount < 0), 2)
        credit = round(sum(r.amount for r in rows if r.amount > 0), 2)
        out.update(
            expected_rows=int(n["n"]),
            totals_match=abs(debit - _num(t["debit"])) < 0.005 and abs(credit - _num(t["credit"])) < 0.005,
        )
    out["ok"] = out["balance_chain_errors"] == 0 and out.get("expected_rows", len(rows)) == len(rows) \
        and out.get("totals_match", True)
    return out
