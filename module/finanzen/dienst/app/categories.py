"""Classify transactions so money moved between your own accounts doesn't count as income or spending.

  internal  between your own accounts/pockets, currency exchanges, top-ups, investment-account transfers,
            and bank reversals of such a transfer – not income/spending
  savings   money put aside outside the tracked accounts (pillar 3a, rental deposit, Revolut stocks and crypto …)
            – shown as "saved"
  family    transfers with family members (FAMILY_NAMES) – counts as normal income/spending, just labelled
  external  everything else (salary, rent, shopping …)

Names and own savings patterns come from .env (OWNER_NAMES, FAMILY_NAMES, SAVINGS_PATTERNS) so no personal data
lives in the code.
"""

from __future__ import annotations

import re

from . import config

# Provider patterns for moves between own accounts (Revolut pockets/currencies, UBS→Revolut top-ups, …)
_GENERIC = [
    r"^(To|From) [A-Z]{3}\b",            # Revolut pocket / currency account ("To CHF MB:…", "From EUR")
    r"^Exchanged (to|from)\b",           # Revolut currency + crypto exchange
    r"^Top-Up by\b",                     # Revolut top-up from a linked card/bank
    r"^Revolut\*\*",                     # the same top-up as seen on the card-issuing bank
    r"^Revolut Bank UAB$",               # transfer from Revolut arriving at another own bank
    r"^To investment account\b",         # Revolut → own investment account
    r"\bpocket\b|^Transfer (to|from) (savings|vault)",
    r"^Revolut[\s*-]*\d{4}\b",             # top-up as some banks print it ("REVOLUT 1234", "Revolut**1234* Dublin")
    r"\bAuszahlung \w*kredit\b",          # loan paid out to you: borrowed, not earned
]
# Own statement readers (connectors/own_layouts.py) name the other side reliably: there the owner's or family's name in the
# remittance text only says whom a bill is for (rent, club fee, insurance), so names count in the counterparty alone.
_NAMED = "own_layout:"


# Money moved into or out of investments: Revolut stock account, crypto bought or sold inside Revolut (an exchange
# into / out of anything that is not a fiat currency) and outside brokers / crypto exchanges. Counted as "savings"
# (put aside, still yours; a sale is a negative saving), never as an own transfer or as spending.
_FIAT = ("CHF|EUR|USD|GBP|AED|CZK|HUF|PLN|TRY|RUB|JPY|CNY|SEK|NOK|DKK|CAD|AUD|NZD|SGD|HKD|THB|MXN|BRL|ZAR|ILS|INR"
         "|RON|BGN|ISK|KRW|IDR|MYR|PHP|SAR|QAR|KWD|EGP|MAD|UAH|RSD|GEL|VND|TWD|CLP|COP|PEN|ARS|UYU")
FIAT_CODES = set(_FIAT.split("|"))
_INVEST = [
    r"^(To|From) investment account\b",                         # Revolut stocks
    rf"^Exchanged to (?!(?:{_FIAT})\b)[A-Z0-9]{{2,10}}\b",        # Revolut: buy crypto
    rf"^Exchanged to [A-Z]{{3}} \(from (?!(?:{_FIAT})\b)[A-Z0-9]{{2,10}}\)",  # Revolut: sell crypto
    r"\bbinance\b", r"^cb payments\b", r"\bcoinbase\b", r"\bmercuryo\b", r"\bkraken\b", r"\bbitpanda\b",
    r"\bswissquote\b", r"interactive brokers", r"\bdegiro\b", r"trade republic", r"\bscalable capital\b",
    r"^centi$",
    r"^Effekten\b",                                             # German banks: securities bought or sold, on the clearing account
]
INVEST = re.compile("|".join(f"(?:{p})" for p in _INVEST), re.I)

# Pillar 3a / private pension providers. Extend per person via SAVINGS_PATTERNS (regexes, separated by ";;").
_SAVINGS = [
    r"\b3a\b", r"s(ä|ae)ule 3", r"pillar 3", r"\bVIAC\b", r"\bfrankly\b", r"\bfinpension\b",
    r"\bselma\b", r"Vorsorgekonto", r"Vorsorgestiftung 3",
    # Some providers' deposits show only the foundation's name on the bank statement (no "3a" in the text)
    r"\bTerzo Vorsorgestiftung\b",
]

# A credit can only be a reversal if it comes from a bank or says so (not from a person paying you back by chance)
_REVERSAL_SOURCE = re.compile(r"\b(UBS|Revolut|PostFinance|bank|return(ed)?|reversal|r(ü|ue)ckbuchung|retour)\b", re.I)


def _name_pattern(names: list[str]) -> str | None:
    """Match each full name as "First Last", "Last First", "Last, First" and the bank-abbreviated "First L"
    (Revolut shows "From Erika M"). Double first names may be joined by space or hyphen. Case-insensitive."""
    alts = []
    for n in names:
        raw = [p for p in re.split(r"[\s,-]+", n.strip()) if p]
        if len(raw) < 2:
            continue
        parts = [re.escape(p) for p in raw]
        first, last = r"[\s-]+".join(parts[:-1]), parts[-1]
        alts += [rf"\b{first}\s+{last}\b", rf"\b{last},?\s+{first}\b", rf"\b{first}\s+{re.escape(raw[-1][0])}\b(?!\w)"]
    return "|".join(alts) or None


def _compile(patterns: list[str | None]) -> re.Pattern | None:
    ps = [p for p in patterns if p]
    return re.compile("|".join(f"(?:{p})" for p in ps), re.I) if ps else None


GENERIC = _compile(_GENERIC)
INTERNAL = _compile(_GENERIC + [_name_pattern(config.OWNER_NAMES)])
SAVINGS = _compile(_SAVINGS + config.SAVINGS_PATTERNS)
FAMILY = _compile([_name_pattern(config.FAMILY_NAMES)] + config.FAMILY_PATTERNS)


def categorize(counterparty: str | None, description: str | None = None, source: str | None = None) -> str:
    text = [counterparty or "", description or ""]
    if any(INVEST.search(t) for t in text):
        return "savings"
    if (source or "").startswith(_NAMED):
        if GENERIC.search(text[1]):
            return "internal"
        text = text[:1]
    if INTERNAL and any(INTERNAL.search(t) for t in text):
        return "internal"
    if SAVINGS and any(SAVINGS.search(t) for t in text):
        return "savings"
    if FAMILY and any(FAMILY.search(t) for t in text):
        return "family"
    return "external"


def reversals(rows: list[dict], days: int = 7) -> set[str]:
    """Ids of credits that undo an own transfer: same account, same amount, within `days` after an internal debit
    (e.g. a payment to yourself that the bank sent back). Each debit cancels at most one credit."""
    from datetime import date
    debits: dict[tuple, list] = {}
    for r in rows:
        if r["category"] == "internal" and r["amount"] < 0:
            debits.setdefault((r["account_id"], round(-r["amount"], 2)), []).append(r)
    out = set()
    for r in rows:
        if r["amount"] <= 0 or r["category"] == "internal":
            continue
        if not _REVERSAL_SOURCE.search(f'{r["counterparty"] or ""} {r["description"] or ""}'):
            continue
        cands = debits.get((r["account_id"], round(r["amount"], 2)), [])
        for d in cands:
            gap = (date.fromisoformat(r["booking_date"]) - date.fromisoformat(d["booking_date"])).days
            if 0 <= gap <= days:
                out.add(r["id"]); cands.remove(d)
                break
    return out
