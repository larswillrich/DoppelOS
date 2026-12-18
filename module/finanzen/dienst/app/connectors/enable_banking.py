"""Enable Banking — licensed AIS aggregator (PSD2) for many European banks; the bank is set in .env
(ENABLE_BANKING_ASPSP_NAME / _COUNTRY). Built and tested with Revolut, whose pockets and balances need extra care.

Flow (one-time, then valid up to ~180 days):
  1. start_auth()      -> URL the user opens to log in at the bank and consent
  2. callback(code)    -> creates a session holding the authorised account uids
  3. fetch(session)    -> balances + transactions for every account (on each sync)

Docs: https://enablebanking.com/docs/api/reference/
"""

from __future__ import annotations

import re

import json
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import jwt

from .. import config
from ..models import Account, Balance, ParsedStatement, Transaction, stable_id

API = "https://api.enablebanking.com"
BANK = config.ENABLE_BANKING_ASPSP_NAME or "Bank"
_PREFIX = re.sub(r"[^a-z0-9]+", "-", BANK.lower()).strip("-") or "bank"      # account ids: «<bank>:current:EUR» …


class NotConfigured(RuntimeError):
    pass


def is_configured() -> bool:
    return bool(config.ENABLE_BANKING_APP_ID and config.ENABLE_BANKING_KEY_PATH)


def _token() -> str:
    if not is_configured():
        raise NotConfigured("Set ENABLE_BANKING_APP_ID and ENABLE_BANKING_KEY_PATH in .env")
    key = Path(config.ENABLE_BANKING_KEY_PATH).expanduser().read_text()
    iat = int(time.time())
    return jwt.encode(
        {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": iat, "exp": iat + 3600},
        key,
        algorithm="RS256",
        headers={"kid": config.ENABLE_BANKING_APP_ID},
    )


def _client() -> httpx.Client:
    return httpx.Client(base_url=API, headers={"Authorization": f"Bearer {_token()}"}, timeout=30)


def list_aspsps(country: str) -> list[dict]:
    with _client() as c:
        r = c.get("/aspsps", params={"country": country})
        r.raise_for_status()
        return r.json().get("aspsps", [])


def start_auth(state: str | None = None) -> dict:
    valid_until = (datetime.now(timezone.utc) + timedelta(days=180)).isoformat()
    body = {
        "access": {"valid_until": valid_until},
        "aspsp": {"name": config.ENABLE_BANKING_ASPSP_NAME, "country": config.ENABLE_BANKING_ASPSP_COUNTRY},
        "state": state or str(uuid.uuid4()),
        "redirect_url": config.ENABLE_BANKING_REDIRECT_URL,
        "psu_type": "personal",
    }
    with _client() as c:
        r = c.post("/auth", json=body)
        r.raise_for_status()
        return r.json()  # {"url": ..., "authorization_id": ...}


def create_session(code: str) -> dict:
    with _client() as c:
        r = c.post("/sessions", json={"code": code})
        r.raise_for_status()
        return r.json()  # {"session_id", "accounts": [...], "access": {"valid_until"}}


def _archive(name: str, payload: object) -> None:
    d = config.ARCHIVE_DIR / "enablebanking" / date.today().isoformat()
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False))


def _tx_from_api(t: dict, acc_id: str) -> Transaction | None:
    if t.get("status") not in (None, "BOOK"):
        return None
    amt = float(t["transaction_amount"]["amount"])
    if t.get("credit_debit_indicator") == "DBIT":
        amt = -abs(amt)
    party = (t.get("creditor") if amt < 0 else t.get("debtor")) or {}
    party_acc = (t.get("creditor_account") if amt < 0 else t.get("debtor_account")) or {}
    remit = " ".join(t.get("remittance_information") or []) or None
    # Exchanges only say "Exchanged to CHF"; the source currency is in exchange_rate. Keep it when it is crypto,
    # so selling crypto can be told apart from an ordinary EUR→CHF exchange.
    src = (t.get("exchange_rate") or {}).get("unit_currency")
    if remit and remit.startswith("Exchanged to") and src and not is_fiat(src) \
            and src != t["transaction_amount"]["currency"]:
        remit = f"{remit} (from {src})"
    ext_id = t.get("entry_reference") or t.get("transaction_id")
    booking = t.get("booking_date") or t.get("value_date") or t.get("transaction_date")
    return Transaction(
        id=stable_id(acc_id, ext_id) if ext_id else stable_id(acc_id, booking, amt, remit),
        booking_date=booking,
        value_date=t.get("value_date"),
        amount=amt,
        currency=t["transaction_amount"]["currency"],
        counterparty=party.get("name") or remit,
        description=remit,
        reference=t.get("reference_number"),
        counterparty_iban=(party_acc.get("iban") or "").replace(" ", "") or None,
    )


def is_fiat(code: str) -> bool:
    from ..categories import FIAT_CODES
    return code.upper() in FIAT_CODES


def account_from_api(a: dict) -> dict:
    """Reduce an Enable Banking account object (session or /details) to what we store."""
    return {
        "uid": a["uid"],
        "iban": (a.get("account_id") or {}).get("iban"),
        "currency": a.get("currency"),
        "name": a.get("name") or a.get("product"),
        "cash_account_type": a.get("cash_account_type"),  # CACC = current, SVGS = savings/pocket
        "pocket": a.get("details"),                        # pocket name as set in the Revolut app
        # Revolut's own pocket id: stays the same across consents, unlike the per-session uid
        "pocket_id": ((a.get("account_id") or {}).get("other") or {}).get("identification"),
    }


def is_pocket(a: dict) -> bool:
    """Revolut pockets/vaults come back as separate savings accounts without an IBAN."""
    if a.get("cash_account_type"):
        return a["cash_account_type"] != "CACC"
    return not a.get("iban")


def account_key(a: dict) -> str:
    if is_pocket(a):
        return f"{_PREFIX}:pocket:{a.get('pocket_id') or a['uid']}"
    # Current accounts: same id scheme as the CSV importer, so both paths land on one account
    # per currency (Revolut exposes one IBAN for all currency accounts).
    return f"{_PREFIX}:current:{a['currency']}" if a.get("currency") else f"{_PREFIX}:{a['uid']}"


def account_label(a: dict) -> str:
    if is_pocket(a):
        return a.get("pocket") or f"Pocket {a.get('currency') or ''}".strip()
    return a.get("name") or f"{BANK} {a.get('currency') or ''}".strip()


def enrich(accounts: list[dict]) -> bool:
    """Fill in account type and pocket name for accounts stored before these were kept.
    Fetched once and then persisted by the caller (PSD2 limits unattended calls per day)."""
    missing = [a for a in accounts if "cash_account_type" not in a or (is_pocket(a) and "pocket_id" not in a)]
    if not missing:
        return False
    with _client() as c:
        for a in missing:
            r = c.get(f"/accounts/{a['uid']}/details")
            r.raise_for_status()
            d = account_from_api(r.json())
            a["cash_account_type"] = d["cash_account_type"]
            a["pocket"] = d["pocket"]
            a["pocket_id"] = d["pocket_id"]
    return True


def statement_from_json(a: dict, balances_json: dict, tx_pages: list[dict]) -> ParsedStatement:
    """Build a statement from raw API responses (live or from the archive)."""
    acc_id = account_key(a)
    account = Account(id=acc_id, bank=BANK, currency=a.get("currency"), iban=a.get("iban"),
                      name=account_label(a))
    balances = [
        Balance(
            date=(b.get("reference_date") or date.today().isoformat())[:10],
            type=b.get("balance_type", "UNKN"),
            amount=float(b["balance_amount"]["amount"]),
            currency=b["balance_amount"]["currency"],
        )
        for b in balances_json.get("balances", [])
    ]
    txs = [t for page in tx_pages for t in (_tx_from_api(x, acc_id) for x in page.get("transactions", [])) if t]
    # Revolut only reports the *available* balance (ITAV), which already deducts pending card payments that we
    # don't store as bookings. Keep the booked balance as well (XBKD) so the balance history can be rebuilt
    # exactly from the bookings. The account tiles keep showing the available balance.
    pending = sum(_signed(x) for page in tx_pages for x in page.get("transactions", []) if x.get("status") == "PDNG")
    if balances and not any(b.type in ("CLBD", "ITBD", "closingBooked", "interimBooked") for b in balances):
        avail = next((b for b in balances if b.type in ("ITAV", "interimAvailable")), balances[0])
        balances.append(Balance(date=avail.date, type="XBKD", amount=round(avail.amount - pending, 2),
                                currency=avail.currency))
    return ParsedStatement(account=account, transactions=txs, balances=balances)


def _signed(t: dict) -> float:
    amt = abs(float(t["transaction_amount"]["amount"]))
    return -amt if t.get("credit_debit_indicator") == "DBIT" else amt


def fetch(account_uids: list[dict], since: dict[str, str | None]) -> list[ParsedStatement]:
    """account_uids: stored account dicts (see account_from_api).
    since: account_key -> first booking date to fetch (None = full initial history)."""
    initial = (date.today() - timedelta(days=config.INITIAL_HISTORY_DAYS)).isoformat()
    out: list[ParsedStatement] = []
    with _client() as c:
        for a in account_uids:
            uid = a["uid"]
            date_from = since.get(account_key(a)) or initial

            stamp = datetime.now().strftime("%H%M%S")  # keep every sync's raw responses
            r = c.get(f"/accounts/{uid}/balances")
            r.raise_for_status()
            bal_json = r.json()
            _archive(f"{uid}-{stamp}-balances", bal_json)

            pages: list[dict] = []
            params: dict = {"date_from": date_from}
            while True:
                r = c.get(f"/accounts/{uid}/transactions", params=params)
                r.raise_for_status()
                body = r.json()
                _archive(f"{uid}-{stamp}-transactions-{len(pages)}", body)
                pages.append(body)
                key = body.get("continuation_key")
                if not key:
                    break
                params = {"date_from": date_from, "continuation_key": key}

            out.append(statement_from_json(a, bal_json, pages))
    return out
