"""Swiss QR bills for the plan: which payment slip belongs to which bill, and what was marked as paid.

Slips come from filed PDFs (module/finanzen/scheine.py calls scan()). The QR code itself is read, never the printed text: it
holds account, amount and reference (Swiss Payment Standards, "SPC"). A slip belongs to the plan item whose match pattern fits
the creditor. Each code is used once: slips are consumed in order of their due date by the bookings the bank data shows, or
when you mark them as paid. Landlords and telecoms often use one reference for every month; such a slip is offered again
(standing), then without the text of the old month, and without the amount if that changes from bill to bill.

Marked as paid ≠ debited: until the booking shows up in the bank data, planner.overview keeps the amount off the balance.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

from . import config, db

SCHEMA = """
CREATE TABLE IF NOT EXISTS pay_slips (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id   INTEGER NOT NULL,
    payload   TEXT NOT NULL,             -- content of the QR code, lines joined with \\n
    path      TEXT NOT NULL,             -- document, relative to the filing folder
    page      INTEGER NOT NULL,
    issued    TEXT,                      -- date of the document (file name)
    due       TEXT,
    standing  INTEGER,                   -- 1 = same slip every month, 0 = never, NULL = decide from the references
    added_at  TEXT NOT NULL,
    UNIQUE (item_id, payload)
);
CREATE TABLE IF NOT EXISTS slips_seen (path TEXT PRIMARY KEY, mtime REAL NOT NULL);
CREATE TABLE IF NOT EXISTS bill_payments (
    item_id  INTEGER NOT NULL,
    cycle    TEXT NOT NULL,              -- budget month YYYY-MM (planner.Cycle.label)
    slip_id  INTEGER,
    amount   REAL NOT NULL,
    paid_on  TEXT NOT NULL,
    PRIMARY KEY (item_id, cycle)
);
"""
PRINTED = re.compile(r"zahlteil|payment part|section paiement|sezione pagamento", re.I)
MONTH_NAMES = {n[:3]: i % 12 + 1 for i, n in enumerate("jan feb mär apr mai jun jul aug sep okt nov dez jan feb mar apr may jun jul aug sep oct nov dec".split())}
DATE = r"(\d{1,2})\.? ?(\d{1,2}|[a-zä]{3,9})[. ] ?(\d{4})"
DUE = re.compile(r"(?:zahlbar bis|zahlen bis|bezahlen bis|fällig(?:keit)?|due (?:date|on)|payable by|payable jusqu)[^\S\n]*\D{0,30}?" + DATE, re.I)
DUE_ROW = re.compile("^" + DATE + r" .*\d\.\d\d\s*$", re.I | re.M)      # table «due date · description · amount»: date and heading apart in the text
STANDING = re.compile(r"letztmals|erstmals zahlen|dauerauftrag einrichten|standing order", re.I)     # one slip for all instalments
MAX_PAGES = 40
OFF_PLAN = 0.35      # a slip further off the planned amount is another bill of the same creditor (excess, reminder, fee)
STALE_DAYS = 45      # an unused slip due longer ago than this before the salary cycle is no longer offered


def init(conn) -> None:
    conn.executescript(SCHEMA)


# ---------------------------------------------------------------- the code itself
def _iban_ok(iban: str) -> bool:
    if not re.fullmatch(r"(CH|LI)\d{2}[0-9A-Z]{17}", iban):
        return False
    return int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 == 1


def _qrr_ok(ref: str) -> bool:
    if not re.fullmatch(r"\d{27}", ref):
        return False
    carry = 0
    for c in ref[:-1]:
        carry = (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)[(carry + int(c)) % 10]
    return (10 - carry) % 10 == int(ref[-1])


def parse(text: str) -> dict | None:
    """Fields of a Swiss QR bill, None for any other or damaged code."""
    x = [z.strip() for z in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    if len(x) < 31 or x[0] != "SPC" or not x[1].startswith("02") or x[30] != "EPD" or not _iban_ok(x[3]):
        return None
    if x[19] not in ("CHF", "EUR") or (x[27] == "QRR" and not _qrr_ok(x[28])):
        return None
    try:
        amount = round(float(x[18]), 2) if x[18] else None
    except ValueError:
        return None
    return {"payload": "\n".join(x), "iban": x[3], "creditor": x[5], "amount": amount, "currency": x[19],
            "debtor": x[21], "reference": x[28], "message": x[29]}


def for_owner(debtor: str, owners: list[str] | None = None) -> bool:
    """Slips of other family members stay out: first and last name of an account owner must be on the slip (or no name at all)."""
    words = lambda s: re.findall(r"\w+", s.lower())  # noqa: E731
    names = [words(o) for o in (config.OWNER_NAMES if owners is None else owners) if words(o)]
    there = set(words(debtor))
    return not there or not names or any({n[0], n[-1]} <= there for n in names)


def _due(text: str) -> str | None:
    rows = DUE_ROW.findall(text) if re.search(r"fälligkeit|due date", text, re.I) else []
    for d, m, y in DUE.findall(text) + rows:
        try:
            return date(int(y), int(m) if m.isdigit() else MONTH_NAMES[m[:3].lower()], int(d)).isoformat()
        except (KeyError, ValueError):
            continue
    return None


def read_pdf(path: Path) -> list[dict]:
    """Swiss QR bills in a PDF: parse() fields plus page, due date and whether it is meant for every month."""
    import pypdfium2
    import zxingcpp
    out = []
    pdf = pypdfium2.PdfDocument(path)
    try:
        for n in range(min(len(pdf), MAX_PAGES)):
            text = pdf[n].get_textpage().get_text_range()
            if len(text.strip()) > 40 and not PRINTED.search(text):
                continue
            image = pdf[n].render(scale=300 / 72).to_pil().convert("L")
            for code in zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode):
                slip = parse(code.text)
                if slip:
                    out.append({**slip, "page": n + 1, "due": _due(text), "standing": 1 if STANDING.search(text) else None})
    finally:
        pdf.close()
    return out


# ---------------------------------------------------------------- filed documents
def scan(conn, root: str, paths: list[str], again: bool = False) -> dict:
    """Read PDFs that are new or changed since the last look; store the slips that belong to a plan item."""
    init(conn)
    seen = dict(conn.execute("SELECT path, mtime FROM slips_seen").fetchall())
    items = [(i["id"], i["name"], re.compile(i["match"], re.I)) for i in
             conn.execute("SELECT id, name, match FROM plan_items WHERE active = 1 AND kind IN ('monthly','periodic','saving') AND match <> ''")]
    stored, errors, looked = [], [], 0
    for p in paths:
        try:
            mtime = (Path(root) / p).stat().st_mtime
            if seen.get(p) == mtime and not again:
                continue
            looked += 1
            found = read_pdf(Path(root) / p)
        except Exception as e:  # damaged or locked PDF: do not stop the others; looked at again when the file changes
            errors.append(f"{p}: {type(e).__name__}")
            found = []
        m = re.match(r"\d{4}-\d{2}-\d{2}", Path(p).name)
        for s in found:
            item = next(((i, name) for i, name, rx in items if rx.search(s["creditor"])), None)
            if not item or not for_owner(s["debtor"]):
                continue
            cur = conn.execute("""INSERT INTO pay_slips (item_id, payload, path, page, issued, due, standing, added_at)
                                  VALUES (?,?,?,?,?,?,?,?) ON CONFLICT (item_id, payload) DO UPDATE SET path = excluded.path, page = excluded.page,
                                  issued = excluded.issued, due = excluded.due, standing = COALESCE(standing, excluded.standing)
                                  WHERE excluded.issued > COALESCE(issued, '')""",
                               (item[0], s["payload"], p, s["page"], m[0] if m else None, s["due"], s["standing"], db.now_iso()))
            if cur.rowcount:
                stored.append({"item": item[1], "path": p, "page": s["page"], "due": s["due"]})
        try:
            conn.execute("INSERT OR REPLACE INTO slips_seen VALUES (?, ?)", (p, (Path(root) / p).stat().st_mtime))
        except OSError:
            pass
        conn.commit()       # reading a PDF takes a moment: never keep the database locked for the pages meanwhile
    return {"looked": looked, "stored": stored, "errors": errors}


# ---------------------------------------------------------------- which slip is next
def _order(s: dict) -> tuple:
    return (s["due"] or s["issued"] or "", s["page"], s["id"])


def _fill_in(s: dict, amount: float) -> dict:
    lines = s["payload"].split("\n")
    lines[18] = f"{amount:.2f}"
    return {**s, **parse("\n".join(lines))}


def pick(slips: list[dict], bookings: list[tuple[str, float]], marked: set[int], cycle_start: date, planned: float = 0,
         currency: str = "CHF") -> dict | None:
    """The slip to pay next, or None. slips: rows of one plan item; bookings: (date, amount) seen by the bank;
    planned: amount in the plan (0 = any)."""
    slips = sorted(({**s, **parse(s["payload"])} for s in slips), key=_order)
    if planned:
        slips = [s for s in slips if s["amount"] is None or abs(s["amount"] - planned) <= OFF_PLAN * planned]
        # one slip for every month with an open amount (e.g. pension account): you decide the amount, so the plan fills it in
        slips = [_fill_in(s, planned) if s["standing"] and s["amount"] is None and s["currency"] == currency else s for s in slips]
    if not slips:
        return None
    free, last_used = sorted(bookings), -1
    for n, s in enumerate(slips):
        hit = next((b for b in free if b[0] >= (s["issued"] or "") and s["amount"] is not None and abs(b[1] - s["amount"]) < 0.01), None)
        if hit:
            free.remove(hit)
        if hit or s["id"] in marked:
            last_used = n
    ibans = {s["iban"] for s in slips}
    oldest = (cycle_start - timedelta(days=STALE_DAYS)).isoformat()
    for s in slips[last_used + 1:]:
        if (s["due"] or s["issued"] or "") >= oldest:
            earlier = {x["iban"] for x in slips if _order(x) < _order(s)}
            return {**s, "reused": False, "new_account": bool(earlier) and s["iban"] not in earlier}
    s = slips[-1]
    same = [x for x in slips if x["reference"] and (x["reference"], x["iban"]) == (s["reference"], s["iban"])]
    if s["standing"] == 0 or not (s["standing"] or len(same) > 1):
        return None
    lines = s["payload"].split("\n")[:31]
    if len({x["amount"] for x in same}) > 1 and not (planned and s["amount"] and abs(s["amount"] - planned) < 0.01):
        lines[18] = ""   # the amount varies; the latest one is only kept when the plan says the same
    lines[29] = ""       # text of the old month; the reference is what the creditor books by
    return {**s, **parse("\n".join(lines)), "reused": True, "new_account": len(ibans) > 1 and len(same) == 1}


def for_item(conn, item_id: int, bookings: list[tuple[str, float]], cycle_start: date, planned: float = 0,
             currency: str = "CHF") -> dict | None:
    rows = [dict(r) for r in conn.execute("SELECT * FROM pay_slips WHERE item_id = ?", (item_id,))]
    issued = {r["id"]: r["issued"] or "" for r in rows}      # a later bill with exactly the same code is open again
    marked = {s for s, day in conn.execute("SELECT slip_id, paid_on FROM bill_payments WHERE item_id = ?", (item_id,)) if s in issued and day >= issued[s]}
    return pick(rows, bookings, marked, cycle_start, planned, currency)


def public(slip: dict | None) -> dict | None:
    """What the page needs."""
    keys = ("id", "creditor", "iban", "amount", "currency", "reference", "message", "due", "reused", "new_account", "page", "payload")
    return slip and {**{k: slip[k] for k in keys}, "file": Path(slip["path"]).name}


# ---------------------------------------------------------------- paid or not
def payments(conn, cycle: str) -> dict[int, dict]:
    return {r["item_id"]: dict(r) for r in conn.execute("SELECT * FROM bill_payments WHERE cycle = ?", (cycle,))}


def set_paid(conn, item_id: int, cycle: str, paid: bool, amount: float = 0, slip_id: int | None = None, today: date | None = None) -> None:
    if paid:
        conn.execute("INSERT OR REPLACE INTO bill_payments VALUES (?,?,?,?,?)",
                     (item_id, cycle, slip_id, round(amount, 2), (today or date.today()).isoformat()))
    else:
        conn.execute("DELETE FROM bill_payments WHERE item_id = ? AND cycle = ?", (item_id, cycle))


# ---------------------------------------------------------------- drawing
def svg(payload: str) -> str:
    """Swiss QR code: error correction M, Swiss cross of 7 mm in the middle of 46 mm. Always black on white, also in dark mode."""
    import segno
    rows = [bytes(r) for r in segno.make(payload, error="m", mode="byte", encoding="utf-8", boost_error=False, micro=False).matrix]
    n, q = len(rows), 4
    path = "".join(f"M{x + q},{y + q}h1v1h-1z" for y, row in enumerate(rows) for x, bit in enumerate(row) if bit)
    mm, mid = n / 46, n / 2 + q
    box = lambda w, h, c: f'<rect x="{mid - w * mm / 2:.3f}" y="{mid - h * mm / 2:.3f}" width="{w * mm:.3f}" height="{h * mm:.3f}" fill="{c}"/>'  # noqa: E731
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n + 2 * q} {n + 2 * q}" shape-rendering="crispEdges">'
            f'<rect width="100%" height="100%" fill="#fff"/><path d="{path}" fill="#000"/>'
            + box(7, 7, "#fff") + box(6, 6, "#000") + box(3.9, 1.17, "#fff") + box(1.17, 3.9, "#fff") + "</svg>")


def run(job: dict) -> dict:
    """One job from the filing run (CLI `slips`): {"root", "paths", "again"}."""
    from . import backup, planner
    db.init()
    with db.connect() as conn:
        planner.init(conn)
        out = scan(conn, job["root"], job["paths"], bool(job.get("again")))
    if out["stored"]:
        backup.backup()
    return out
