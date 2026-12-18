"""Revolut personal account statement export (CSV) parser.

Fallback / backfill path when the API aggregator is not (yet) connected.
Header: Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance
"""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict

from ..models import Account, Balance, ParsedStatement, Transaction, stable_id

BANK = "Revolut"
REQUIRED = {"Started Date", "Description", "Amount", "Currency", "State"}


def looks_like_revolut_csv(data: bytes) -> bool:
    first = data.lstrip(b"\xef\xbb\xbf").split(b"\n", 1)[0].decode("utf-8", "ignore")
    return all(col in first for col in REQUIRED)


def _f(v: str | None) -> float:
    return float(v) if v not in (None, "") else 0.0


def parse(data: bytes) -> list[ParsedStatement]:
    text = data.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))

    by_account: dict[str, ParsedStatement] = {}
    seen: Counter[tuple] = Counter()
    last_balance: dict[str, dict[str, Balance]] = defaultdict(dict)

    for r in rows:
        if (r.get("State") or "").upper() != "COMPLETED":
            continue  # skip PENDING / REVERTED / DECLINED
        ccy = r["Currency"]
        product = (r.get("Product") or "Current").strip()
        acc_id = f"revolut:{product.lower()}:{ccy}"
        st = by_account.setdefault(
            acc_id,
            ParsedStatement(account=Account(id=acc_id, bank=BANK, currency=ccy, name=f"Revolut {product} {ccy}")),
        )
        completed = (r.get("Completed Date") or r["Started Date"])[:10]
        amount = round(_f(r["Amount"]) - _f(r.get("Fee")), 2)  # net effect incl. fee
        key = (acc_id, r["Started Date"], r["Amount"], r.get("Fee"), r["Description"])
        seen[key] += 1
        st.transactions.append(
            Transaction(
                id=stable_id(*key, seen[key]),
                booking_date=completed,
                value_date=r["Started Date"][:10],
                amount=amount,
                currency=ccy,
                counterparty=r["Description"] or None,
                description=(r.get("Type") or "").replace("_", " ").title() or None,
            )
        )
        if r.get("Balance"):
            # keep the last row per day as that day's closing balance
            last_balance[acc_id][completed] = Balance(completed, "CLBD", _f(r["Balance"]), ccy)

    for acc_id, st in by_account.items():
        st.balances = list(last_balance[acc_id].values())
    return list(by_account.values())
