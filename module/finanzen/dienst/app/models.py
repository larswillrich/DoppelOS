"""Bank-agnostic data model every connector produces."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class Account:
    id: str
    bank: str
    currency: str | None = None
    iban: str | None = None
    name: str | None = None


@dataclass
class Transaction:
    id: str
    booking_date: str
    amount: float  # signed
    currency: str
    value_date: str | None = None
    counterparty: str | None = None
    description: str | None = None
    reference: str | None = None
    status: str = "BOOKED"
    counterparty_iban: str | None = None  # other side's account, tells apart transfers to own accounts


@dataclass
class Balance:
    date: str
    type: str
    amount: float
    currency: str
    only_if_missing: bool = False  # weaker evidence (e.g. an opening balance): never replaces a balance already stored for that day


@dataclass
class ParsedStatement:
    account: Account
    transactions: list[Transaction] = field(default_factory=list)
    balances: list[Balance] = field(default_factory=list)


def stable_id(*parts: object) -> str:
    """Deterministic id from the fields that identify a booking."""
    raw = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]
