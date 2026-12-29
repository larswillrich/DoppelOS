"""Swiss QR slips on the plan page. All accounts, names and references are invented."""
from datetime import date

import pytest

from app import planner as P
from app import slips as S
from tests.test_planner import _db

IBAN = "CH9300762011623852957"


OTHER = next(x for x in (f"CH{n:02d}{IBAN[4:-1]}8" for n in range(2, 99)) if S._iban_ok(x))       # another valid account


def _ref(n):
    body = f"{n:026d}"
    return next(body + str(c) for c in range(10) if S._qrr_ok(body + str(c)))


def _code(amount="2000.00", ref=1, message="", creditor="Landlord AG", iban=IBAN, debtor="Nora Muster"):
    return "\r\n".join(["SPC", "0200", "1", iban, "S", creditor, "Weg", "1", "8000", "Zürich", "CH", *[""] * 7, amount, "CHF",
                        "S", debtor, "Weg", "2", "8000", "Zürich", "CH", "QRR", _ref(ref), message, "EPD", "//S1/11/261101"])


def _slip(id, issued=None, due=None, standing=None, page=1, **kw):
    return {"id": id, "payload": S.parse(_code(**kw))["payload"], "path": "a/x.pdf", "page": page, "issued": issued, "due": due, "standing": standing}


START = date(2026, 11, 24)


def test_parse_accepts_only_intact_codes():
    s = S.parse(_code())
    assert (s["iban"], s["creditor"], s["amount"], s["debtor"]) == (IBAN, "Landlord AG", 2000.0, "Nora Muster")
    assert S.parse(_code(amount=""))["amount"] is None
    assert S.parse("https://example.org") is None
    assert S.parse(_code(iban=IBAN[:-1] + "8")) is None
    assert S.parse(_code().replace(_ref(1), _ref(1)[:-1] + str((int(_ref(1)[-1]) + 1) % 10))) is None


def test_only_slips_of_the_owner():
    assert S.for_owner("Muster Nora-Lena", ["Nora Muster"]) and S.for_owner("", ["Nora Muster"])
    assert not S.for_owner("Ben Muster", ["Nora Muster"])


def test_due_date_from_the_text():
    assert S._due("Zahlbar bis 01.12.2026.") == "2026-12-01"
    assert S._due("Fälligkeit Beschreibung Betrag\n19.12.2026 Rate") == "2026-12-19"
    assert S._due("Fälligkeit Beschreibung Betrag\nMuster AG\nZeitraum: 19.04.2026 - 18.04.2027\n19.12.2026 Rate 9 69.00\nTotal") == "2026-12-19"
    assert S._due("Zahlbar bis 27. November 2026") == "2026-11-27" and S._due("Due on 3 May 2027") == "2027-05-03"
    assert S._due("Rechnung vom 05.11.2026") is None


def test_instalments_are_used_up_in_order():
    slips = [_slip(n, "2026-09-01", f"2026-{8 + n:02d}-19", page=n, ref=n, amount="69.00") for n in range(1, 5)]
    paid = [("2026-09-28", 69.0), ("2026-10-26", 69.0)]
    assert S.pick(slips, paid, set(), START)["id"] == 3
    assert S.pick(slips, paid, {3}, START)["id"] == 4
    assert S.pick(slips, paid + [("2026-12-01", 69.0)], {3}, START)["id"] == 4      # the booking of a marked slip uses up no second one
    assert S.pick(slips, paid, {4}, START) is None


def test_old_slips_are_not_offered_again():
    assert S.pick([_slip(1, "2026-08-01", "2026-09-01")], [], set(), START) is None


def test_same_reference_every_month_is_reused_without_the_old_month():
    slips = [_slip(n, "2025-01-05", page=n, message=f"Rent {n}.2025") for n in (1, 2)]
    s = S.pick(slips, [], set(), START)
    assert s["reused"] and s["amount"] == 2000 and s["message"] == "" and "//S1" not in s["payload"] and S.parse(s["payload"])
    slips = [_slip(1, "2026-09-05", amount="50.80"), _slip(2, "2026-10-05", amount="44.90")]
    assert S.pick(slips, [("2026-10-09", 44.9)], set(), START)["amount"] is None    # differs from bill to bill
    assert S.pick(slips, [("2026-10-09", 44.9)], set(), START, planned=44.9)["amount"] == 44.9     # the plan says the same
    assert S.pick([_slip(1, "2025-01-05", standing=1)], [], set(), START)["reused"]
    assert S.pick([_slip(1, "2025-01-05")], [], set(), START) is None


def test_open_amount_of_a_slip_for_every_month_comes_from_the_plan():
    slips = [_slip(1, "2026-11-12", standing=1, amount="")]
    s = S.pick(slips, [("2026-11-16", 900.0)], set(), START, planned=600.5)
    assert s["amount"] == 600.5 and not s["reused"] and S.parse(s["payload"])["amount"] == 600.5
    for paid, marked in (([("2026-12-05", 600.5)], set()), ([], {1})):      # next month: the same slip again
        s = S.pick(slips, paid, marked, START, planned=600.5)
        assert s["amount"] == 600.5 and s["reused"]
    assert S.pick(slips, [], set(), START)["amount"] is None and S.pick(slips, [], set(), START, planned=600.5, currency="EUR")["amount"] is None
    assert S.pick([_slip(1, "2026-11-12", amount="")], [], set(), START, planned=600.5)["amount"] is None       # an ordinary bill: type it in


def test_other_bills_of_the_same_creditor_are_left_out():
    slips = [_slip(1, "2026-11-20", ref=1), _slip(2, "2026-11-25", ref=2, amount="54.60")]
    assert S.pick(slips, [("2026-11-26", 2000.0)], set(), START, planned=2000) is None
    assert S.pick(slips, [], set(), START, planned=2000)["id"] == 1


def test_same_code_on_a_later_bill_is_open_again():
    conn = _db()
    S.set_paid(conn, 2, "2026-11", True, 50, 1, today=date(2026, 11, 3))
    add = "INSERT OR REPLACE INTO pay_slips (id, item_id, payload, path, page, issued, added_at) VALUES (1, 2, ?, 'x.pdf', 1, ?, '')"
    conn.execute(add, (S.parse(_code(amount="50.00"))["payload"], "2026-11-01"))
    assert S.for_item(conn, 2, [], START) is None
    conn.execute(add, (S.parse(_code(amount="50.00"))["payload"], "2026-12-01"))
    assert S.for_item(conn, 2, [], START)["id"] == 1


def test_other_account_is_pointed_out():
    slips = [_slip(1, "2026-10-20", ref=1), _slip(2, "2026-11-20", ref=2, iban=OTHER)]
    s = S.pick(slips, [("2026-10-26", 2000.0)], set(), START)
    assert s["id"] == 2 and s["new_account"]


def test_marked_as_paid_changes_the_bill_but_not_what_is_free():
    conn, day = _db(), date(2026, 11, 27)
    rent = conn.execute("SELECT id FROM plan_items WHERE name = 'Rent'").fetchone()[0]
    before = P.overview(conn, day)["today"]
    S.set_paid(conn, rent, "2026-12", True, 2000, None, today=day)
    o = P.overview(conn, day)
    t = o["today"]
    assert [b["name"] for b in t["open_bills"]] == ["Phone"] and t["pending_total"] == 2000
    assert t["transferable_now"] == before["transferable_now"] and t["main_balance"] == before["main_balance"]
    assert o["forecast"]["points"][0]["balance"] == 3000
    # debited: the booking takes over, nothing is taken off twice
    conn.execute("""INSERT INTO transactions (id, account_id, booking_date, amount, currency, counterparty) VALUES ('9','U','2026-11-28',-2000,'CHF','Landlord AG')""")
    conn.execute("INSERT INTO balances VALUES ('U', '2026-11-28', 'CLBD', 3000, 'CHF')")
    t = P.overview(conn, date(2026, 11, 28))["today"]
    assert t["pending_total"] == 0 and t["transferable_now"] == before["transferable_now"]
    S.set_paid(conn, rent, "2026-12", False)
    assert not S.payments(conn, "2026-12")


def test_scan_reads_the_code_from_a_pdf(tmp_path, monkeypatch):
    Image = pytest.importorskip("PIL.Image")
    import segno
    monkeypatch.setattr(S.config, "OWNER_NAMES", ["Nora Muster"])
    qr = segno.make(S.parse(_code())["payload"], error="m", boost_error=False)
    n, m = len(qr.matrix), 6
    img = Image.new("L", (n * m + 200, n * m + 200), 255)
    for y, row in enumerate(qr.matrix):
        for x, bit in enumerate(row):
            if bit:
                img.paste(0, (100 + x * m, 100 + y * m, 100 + (x + 1) * m, 100 + (y + 1) * m))
    img.save(tmp_path / "2026-11-20_Rent.pdf", resolution=150)
    conn = _db()
    out = S.scan(conn, str(tmp_path), ["2026-11-20_Rent.pdf"])
    assert [s["item"] for s in out["stored"]] == ["Rent"] and not out["errors"]
    assert S.scan(conn, str(tmp_path), ["2026-11-20_Rent.pdf"])["looked"] == 0
    b = next(b for b in P.overview(conn, date(2026, 11, 27))["today"]["main_bills_this_month"] if b["name"] == "Rent")
    assert b["slip"]["amount"] == 2000 and S.svg(b["slip"]["payload"]).startswith("<svg")
