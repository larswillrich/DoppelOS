"""ISO 20022 camt.053 (Bank-to-Customer Statement) parser.

Works namespace-agnostically, so camt.053.001.02/.04 (Swiss SPS) and .08+ all parse.
Most Swiss and many European banks deliver statements in this format (e-banking download or bLink/EBICS).
"""

from __future__ import annotations

import io
import zipfile
from collections import Counter
from xml.etree import ElementTree as ET

from ..models import Account, Balance, ParsedStatement, Transaction, stable_id

def _bank(acct: ET.Element | None) -> str:
    """Bank of the account as the statement names it (servicer name, else BIC), «Bank» when it says nothing."""
    for path in ("Svcr/FinInstnId/Nm", "Svcr/FinInstnId/BIC", "Svcr/FinInstnId/BICFI"):
        v = _text(acct, path)
        if v:
            return v.strip()
    return "Bank"


def _strip_ns(root: ET.Element) -> ET.Element:
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _text(el: ET.Element | None, path: str) -> str | None:
    if el is None:
        return None
    found = el.find(path)
    if found is None or found.text is None:
        return None
    return found.text.strip() or None


def _date(el: ET.Element | None, path: str) -> str | None:
    """camt dates come as <Dt> or <DtTm>; normalise to YYYY-MM-DD."""
    if el is None:
        return None
    node = el.find(path)
    if node is None:
        return None
    v = _text(node, "Dt") or _text(node, "DtTm")
    return v[:10] if v else None


def _signed(amount_el: ET.Element | None, indicator: str | None) -> float:
    value = float(amount_el.text) if amount_el is not None and amount_el.text else 0.0
    return -value if indicator == "DBIT" else value


def _party_name(tx: ET.Element, side: str) -> str | None:
    # v2/v4: RltdPties/Cdtr/Nm  — v8+: RltdPties/Cdtr/Pty/Nm
    return _text(tx, f"RltdPties/{side}/Nm") or _text(tx, f"RltdPties/{side}/Pty/Nm")


def looks_like_camt053(data: bytes) -> bool:
    head = data[:4000]
    return b"camt.053" in head or b"BkToCstmrStmt" in head


def parse(data: bytes) -> list[ParsedStatement]:
    root = _strip_ns(ET.fromstring(data))
    statements: list[ParsedStatement] = []

    for stmt in root.iter("Stmt"):
        acct = stmt.find("Acct")
        iban = _text(acct, "Id/IBAN")
        other_id = _text(acct, "Id/Othr/Id")
        ccy = _text(acct, "Ccy")
        account_id = iban or other_id or "UNKNOWN"
        bank = _bank(acct)
        account = Account(
            id=account_id,
            bank=bank,
            currency=ccy,
            iban=iban,
            name=_text(acct, "Nm") or f"{bank} {ccy or ''}".strip(),
        )

        balances: list[Balance] = []
        for bal in stmt.findall("Bal"):
            btype = _text(bal, "Tp/CdOrPrtry/Cd") or _text(bal, "Tp/CdOrPrtry/Prtry") or "UNKN"
            amt = bal.find("Amt")
            balances.append(
                Balance(
                    date=_date(bal, "Dt") or "",
                    type=btype,
                    amount=_signed(amt, _text(bal, "CdtDbtInd")),
                    currency=(amt.get("Ccy") if amt is not None else None) or ccy or "",
                )
            )

        txs: list[Transaction] = []
        seen: Counter[tuple] = Counter()
        for ntry in stmt.findall("Ntry"):
            status = _text(ntry, "Sts/Cd") or _text(ntry, "Sts") or "BOOK"
            if status not in ("BOOK", "BOOKED"):
                continue  # only definitively booked entries
            n_ind = _text(ntry, "CdtDbtInd")
            n_amt = ntry.find("Amt")
            n_ccy = (n_amt.get("Ccy") if n_amt is not None else None) or ccy or ""
            booking = _date(ntry, "BookgDt") or _date(ntry, "ValDt") or ""
            value = _date(ntry, "ValDt")
            entry_ref = _text(ntry, "AcctSvcrRef")
            entry_info = _text(ntry, "AddtlNtryInf")

            details = ntry.findall("NtryDtls/TxDtls")
            # Split collective bookings (e.g. bulk payments) into their parts when
            # every part carries its own amount; otherwise keep the entry whole.
            split = len(details) > 1 and all(d.find("Amt") is not None for d in details)
            parts = details if split else [details[0] if details else None]

            for i, d in enumerate(parts):
                if split:
                    amount = _signed(d.find("Amt"), _text(d, "CdtDbtInd") or n_ind)
                    t_ccy = d.find("Amt").get("Ccy") or n_ccy
                else:
                    amount = _signed(n_amt, n_ind)
                    t_ccy = n_ccy
                counterparty = None
                remittance = None
                ref = None
                tx_ref = None
                if d is not None:
                    side = "Cdtr" if amount < 0 else "Dbtr"
                    counterparty = _party_name(d, side) or _party_name(d, "Cdtr") or _party_name(d, "Dbtr")
                    ustrd = [u.text.strip() for u in d.findall("RmtInf/Ustrd") if u.text]
                    remittance = " ".join(ustrd) or None
                    ref = _text(d, "RmtInf/Strd/CdtrRefInf/Ref") or _text(d, "Refs/EndToEndId")
                    tx_ref = _text(d, "Refs/AcctSvcrRef")
                    if ref == "NOTPROVIDED":
                        ref = None
                description = " · ".join(x for x in (remittance, entry_info) if x) or None

                if tx_ref or entry_ref:
                    tid = stable_id(account_id, tx_ref or entry_ref, i if split else "")
                else:
                    key = (booking, amount, counterparty, description)
                    seen[key] += 1
                    tid = stable_id(account_id, *key, seen[key])

                txs.append(
                    Transaction(
                        id=tid,
                        booking_date=booking,
                        value_date=value,
                        amount=amount,
                        currency=t_ccy,
                        counterparty=counterparty,
                        description=description,
                        reference=ref,
                    )
                )

        statements.append(ParsedStatement(account=account, transactions=txs, balances=balances))
    return statements


def parse_file(data: bytes) -> list[ParsedStatement]:
    """Accept a single XML or a ZIP of XMLs (UBS often bundles daily files)."""
    if data[:2] == b"PK":
        out: list[ParsedStatement] = []
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for name in sorted(zf.namelist()):
                if name.lower().endswith(".xml"):
                    inner = zf.read(name)
                    if looks_like_camt053(inner):
                        out.extend(parse(inner))
        return out
    return parse(data)
