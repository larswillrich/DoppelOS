"""Your own readers for the PDF statements of other banks: every *.py in DATA_DIR/statement_layouts. They stay on your computer.

A reader offers three functions on the text of the PDF (pdftotext -layout):

    recognises(text) -> bool                    is this a statement of that bank?
    parse(text) -> list[ParsedStatement]        accounts, bookings, balances (app.models); raise ValueError if it does not add up
    check(text) -> dict                         result of the self-check, shown after the import

`counterparty` must be the other side of the booking and nothing else: for these statements the owner's and family's names are
looked up there only (categories.py), because the remittance text often just says whom a bill is for.
"""

from __future__ import annotations

import importlib.util

from .. import config

KIND = "own_layout:"        # source of the bookings: "own_layout:<file name>"


def load() -> list[tuple[str, object]]:
    out = []
    for f in sorted((config.DATA_DIR / "statement_layouts").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"statement_layout_{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out.append((KIND + f.stem, mod))
    return out
