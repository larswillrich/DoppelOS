"""Spending categories and analyses on top of the flow categories in categories.py.

Every real flow (external/family/savings, never `internal`) gets a spending category from
  1. your own choice per merchant (table merchant_categories, set in the UI), else
  2. the generic rules below (first match wins), else
  3. "other".
Credits from a merchant in a spending category are refunds and reduce that category (insurance refunds, returns).

Rules only contain generic words and big chains. Shops only you go to belong in DATA_DIR/merchant_rules.json (see
`_with_own`); your landlord or a person you pay regularly is assigned once in the UI and stored in the database.
"""

from __future__ import annotations

import json
import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import date

from . import config
from .categories import INVEST as _INVEST_TEXT

# key -> (label, kind). kind: fixed = hard to change short-term, variable = everyday choices,
# saving = money that stays yours (pension, investments), transfer = family, income = salary etc.
CATEGORIES: dict[str, tuple[str, str]] = {
    "housing":       ("Housing", "fixed"),
    "utilities":     ("Utilities & telecom", "fixed"),
    "insurance":     ("Insurance", "fixed"),
    "taxes":         ("Taxes & authorities", "fixed"),
    "subscriptions": ("Subscriptions & digital", "fixed"),
    "bank_fees":     ("Bank fees", "fixed"),
    "groceries":     ("Groceries", "variable"),
    "restaurants":   ("Restaurants, cafés & bars", "variable"),
    "transport":     ("Transport", "variable"),
    "travel":        ("Travel", "variable"),
    "shopping":      ("Shopping", "variable"),
    "health":        ("Health & body care", "variable"),
    "leisure":       ("Sport & leisure", "variable"),
    "credit_card":   ("Credit card bill (not itemised)", "variable"),
    "cash":          ("Cash", "variable"),
    "people":        ("Payments to people", "variable"),
    "other":         ("Other / not assigned", "variable"),
    "family":        ("Family", "transfer"),
    "pension":       ("Pension & 3a", "saving"),
    "deposit":       ("Rental deposit", "saving"),
    "investments":   ("Investments", "saving"),
    "income":        ("Income", "income"),
}

_RULES: list[tuple[str, str]] = [
    # order matters: more specific before generic
    ("credit_card", r"objection to ubs within 30 days"),
    ("bank_fees", r"interest calculation|service prices|plan fee|kontof(ü|ue)hrung|geb(ü|ue)hr|\bfees?\b"),
    ("cash", r"^cash at\b|cash deposit|bancomat|geldautomat|\batm\b|cash withdrawal"),
    ("salary", r"salary|\blohn\b|gehalt|payroll"),
    ("travel", r"booking\.c|\bbooking\b|bkg\*|rentalcars|\bhotel|airbnb|expedia|trip\.com|opodo|edreams|kiwi\.com"
               r"|swiss ?air|swissintair|\bklm\b|lufthansa|easyjet|ryanair|wizz|emirates|etihad|condor|eurowings"
               r"|getyourguide|airlines?\b|united air|enterprise (car|rent)|duty (free|paid)|marriott|hyatt|hilton|\bibis"
               r"|accor|novotel|motel one|hostel"),
    ("transport", r"\bsbb\b|\bcff\b|\bzvv\b|\bvbz\b|\baral\b|\beni\b|\bdb vertrieb|deutsche bahn|\buber\s*\*\s*trip|blablacar"
                  r"|\bbolt\b|taxi|tankstelle|socar|migrol\b|\bavia\b|\bshell\b|\besso\b|\bbp\b|parking|parkhaus|park(uhr|ing)"
                  r"|mobility|\bsixt\b|hertz|europcar|\bavis\b|free2move|flixbus|\btcs\b|postauto|e-?scooter|lime\*"),
    ("restaurants", r"coop.*rest\.?\b|restaurant|\brest\.?\b|gastro|\bpub\b|\bbar\b|caf(e|é)\b|kaffee|coffee|starbucks|mcdonald"
                    r"|burger|d(ö|oe)ner|kebab|pizza|sushi|thai|bistro|b(ä|ae|a)ckerei|brezelk(ö|o)nig|mensa|uber ?eats"
                    r"|just ?eat|uber\s*\*\s*eats|restaur|deliveroo|wolt|lieferando|kebap|grill|take ?-?away|ramen|\bpho\b|bier"
                    r"|brauerei|taverne|caff(e|è)|gelat|donut|bakery|confiserie|spr(ü|u)ngli|ristorante|trattoria|osteria"
                    r"|steakhouse|\bdeli\b|subway|kfc|five guys|vapiano"),
    ("groceries", r"\bcoop\b|coop-|migros|\bmig\b|migrolino|denner|\baldi\b|\blidl\b|\bspar\b|\bvolg\b|\bavec\b|rewe|edeka"
                  r"|carrefour|globus delica|k kiosk|kiosk|supermarket|landi\b"),
    ("insurance", r"versicherung|assurance|insurance|sanitas|atupri|\bcss\b|helsana|swica|visana|concordia|\bkpt\b|sympany"
                  r"|vivao|groupe mutuel|helvetia|mobiliar|\baxa\b|allianz|generali|baloise|smile\.direct|touring club"),
    ("taxes", r"steuer|\bkanton\b|gemeinde|strassenverkehrsamt|gericht|bundesamt|\bsva\b|\bahv\b|stadt .*(amt|verwaltung)"
              r"|^stadt \w+\s*(\||$)|polizei"),
    ("pension", r"vorsorge|pensionskasse|freiz(ü|ue)gigkeit"),
    ("investments", r"swissquote|interactive brokers|degiro|trade republic|saxo|postfinance e-?trading|neon invest"),
    ("utilities", r"sunrise|swisscom|\bsalt\b|wingo|yallo|quickline|init7|\bupc\b|serafe|versorgung|\bewz\b|energie|elektrizit"
                  r"|wasserversorgung|\bgas\b|rundfunk"),
    ("housing", r"immobilien|liegenschaft|verwaltung|\bmiete\b|wohnung|hausverwaltung|r(é|e)gie|flatfox|homegate"
                r"|swiss marketplace group"),
    ("subscriptions", r"uber\s*\*\s*one|openai|chatgpt|anthropic|claude\.ai|netflix|spotify|disney|apple\.com/bill|itunes|google\b"
                      r"|youtube|1password|microsoft|adobe|dropbox|icloud|prime video|amazon prime|audible|notion|github|linkedin"),
    ("health", r"apotheke|pharma|drogerie|amavita|sun ?store|\barzt|zahnarzt|praxis|osteopath|physio|spital|klinik|clinic"
               r"|hospital|medbase|coiffeur|friseur|barber|cosmetic|hair|kosmetik|massage|optik|fielmann"),
    ("leisure", r"\bfit\b|fitness|\bgym\b|mcfit|kieser|kino|cinema|path(é|e)|festival|ticketcorner|eventim|museum|tickets?\b"
                r"|\bzoo\b|\bski|bergbahn|seilbahn|steam|playstation|nintendo|events?\b"),
    ("shopping", r"ikea|media ?markt|digitec|galaxus|amazon|amzn|zalando|decathlon|h&m|\bzara\b|apple\.com|apple store|manor"
                 r"|jelmoli|globus|interdiscount|\bfust\b|brack|uniqlo|ochsner|bauhaus|hornbach|jumbo|obi\b|do it|dm-|\bdm\b"
                 r"|müller|mueller|tchibo|post ch|blume|flowers|florist|shoes|\bups\b"),
]


# Second pass, only for text no rule above matched: broad words that are reliable for small card payments
# (motorway stops, parking, foreign transit, bakeries, kiosks …) but too broad to override the precise rules.
_FALLBACK: list[tuple[str, str]] = [
    ("travel", r"airport|flughafen|\bgate\b|duty|souvenir|onboard|sporthotel|laundromat"),
    ("transport", r"rastst(ä|ae|a)tte|rastanlage|raststation|autohof|tank|service station|contipark|easypark|parkraum|verkehrs"
                  r"|s-bahn|autoroute|railway|db automat|db fernverkehr|\bmetro\b"),
    ("restaurants", r"d(ö|o)ner|falafel|pizz|kitchen|food|snack|cafeter|kaffe|coffe|roaster|ice cream|b(ä|ae|a)cker|boulangerie"
                    r"|patisserie|nordsee|mc ?donald|chicken|tavern|\bbar\b|drinks|bistro|catering|sushi|asia|caf(é|e)"
                    r"|toogoodtog|eat\b"),
    ("groceries", r"sp(ä|ae|a)ti|\bmart\b|market|markthalle|hofladen|fruit|epicerie"),
    ("health", r"rossmann|\bapo\b"),
    ("leisure", r"theater|theatre|entertainment|verein|bahn\b|klub"),
    ("shopping", r"copy|print|schuh|fachmarkt"),
]


def _with_own() -> tuple[list, list]:
    """Built-in rules plus your own from DATA_DIR/merchant_rules.json, which stays on your computer:
    {"rules": {"travel": ["regex", …]}, "fallback": {"leisure": ["regex", …]}}. They join the built-in category."""
    path = config.DATA_DIR / "merchant_rules.json"
    own = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    out = []
    for name, base in (("rules", _RULES), ("fallback", _FALLBACK)):
        extra = own.get(name, {})
        if unknown := set(extra) - set(CATEGORIES) - {"salary"}:
            raise ValueError(f"{path}: unknown category {', '.join(sorted(unknown))}")
        keys = [k for k, _ in base] + [k for k in extra if k not in dict(base)]
        out.append([(k, re.compile("|".join(([dict(base)[k]] if k in dict(base) else []) + extra.get(k, [])), re.I)) for k in keys])
    return out[0], out[1]


_COMPILED, _FALLBACK_COMPILED = _with_own()

LOW_SPEND = 20.0  # "small purchase" threshold for the latte-factor analysis


def merchant_key(counterparty: str | None, description: str | None = None) -> str:
    """Stable grouping key: lower-case, without store numbers / booking references ("Coop-4120 Musterdorf" and
    "Coop-4120 MUSTERDORF" -> "coop musterdorf", "Easyjet 000k1abc2d" -> "easyjet")."""
    text = (counterparty or description or "?").lower()
    text = re.sub(r"[^\w&*.+/ ]+", " ", text)
    tokens = [t for t in text.split() if not re.search(r"\d", t)]
    return " ".join(tokens).strip(" .*") or text.strip() or "?"


def rule_category(counterparty: str | None, description: str | None, amount: float) -> str:
    text = f"{counterparty or ''} | {description or ''}"
    for key, rx in _COMPILED:
        if rx.search(text):
            if key == "salary":
                return "income" if amount > 0 else "other"
            return key
    if amount > 0:
        return "income"
    for key, rx in _FALLBACK_COMPILED:
        if rx.search(text):
            return key
    return "other"


def overrides(conn: sqlite3.Connection) -> dict[str, str]:
    conn.execute("CREATE TABLE IF NOT EXISTS merchant_categories (merchant TEXT PRIMARY KEY, category TEXT NOT NULL)")
    return {r[0]: r[1] for r in conn.execute("SELECT merchant, category FROM merchant_categories")}


def set_override(conn: sqlite3.Connection, merchant: str, category: str | None) -> None:
    overrides(conn)  # ensures the table
    if category:
        if category not in CATEGORIES:
            raise ValueError(f"unknown category {category!r}")
        conn.execute("INSERT OR REPLACE INTO merchant_categories VALUES (?, ?)", (merchant, category))
    else:
        conn.execute("DELETE FROM merchant_categories WHERE merchant = ?", (merchant,))


def classify(rows: list[dict], own: dict[str, str]) -> list[dict]:
    """Add merchant + spend_category to every row (rows: transactions with category != 'internal')."""
    for r in rows:
        r["merchant"] = merchant_key(r["counterparty"], r["description"])
        if r["merchant"] in own:
            r["spend_category"] = own[r["merchant"]]
        elif r["category"] == "family":
            r["spend_category"] = "family"
        elif r["category"] == "savings":
            text = [r["counterparty"] or "", r["description"] or ""]
            r["spend_category"] = "investments" if any(_INVEST_TEXT.search(t) for t in text) else "pension"
        else:
            r["spend_category"] = rule_category(r["counterparty"], r["description"], r["amount"])
    return rows


# ---------------------------------------------------------------- analyses
def _months(d_from: str, d_to: str) -> float:
    days = (date.fromisoformat(d_to) - date.fromisoformat(d_from)).days + 1
    return max(days / 30.44, 1.0)


_PERIODS = [("monthly", 30.44, 26, 36), ("quarterly", 91.3, 80, 100), ("half-yearly", 182.6, 170, 195),
            ("yearly", 365.25, 340, 390)]


def recurring(rows: list[dict], data_end: str) -> list[dict]:
    """Payments that repeat at a regular interval with a similar amount: subscriptions, insurance, rent, plans."""
    by_m: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r["amount"] < 0 and r["spend_category"] not in ("credit_card", "cash", "income"):
            by_m[r["merchant"]].append(r)
    end = date.fromisoformat(data_end)
    out = []
    for m, txs in by_m.items():
        txs.sort(key=lambda r: r["booking_date"])
        # several bookings on one day (split payments) count as one
        per_day: dict[str, float] = defaultdict(float)
        for t in txs:
            per_day[t["booking_date"]] += -t["amount"]
        days = sorted(per_day)
        if len(days) < 3:
            continue
        ds = [date.fromisoformat(d) for d in days]
        gaps = [(b - a).days for a, b in zip(ds, ds[1:])]
        med = statistics.median(gaps)
        period = next((p for p in _PERIODS if p[2] <= med <= p[3]), None)
        if not period:
            continue
        name, plen, lo, hi = period
        regular = sum(lo * 0.8 <= g <= hi * 1.2 for g in gaps) / len(gaps)
        amounts = [per_day[d] for d in days]
        typical = statistics.median(amounts)
        spread = statistics.median(abs(a - typical) for a in amounts) / typical if typical else 1
        fixed_kind = CATEGORIES.get(txs[0]["spend_category"], ("", ""))[1] == "fixed"
        if regular < 0.7 or (spread > 0.15 and not fixed_kind):
            continue
        last = ds[-1]
        active = (end - last).days <= plen * 1.5
        recent = statistics.median(amounts[-2:])
        first = statistics.median(amounts[:2])
        out.append({
            "merchant": m,
            "name": Counter(t["counterparty"] or t["description"] or m for t in txs).most_common(1)[0][0],
            "category": txs[-1]["spend_category"],
            "interval": name,
            "amount": round(recent, 2),
            "annual": round(recent * 365.25 / plen, 2),
            "count": len(days),
            "first": days[0], "last": days[-1],
            "active": active,
            "price_change": round((recent - first) / first * 100, 1) if first and (recent - first) / first > 0.05 else None,
        })
    out.sort(key=lambda r: (not r["active"], -r["annual"]))
    return out


def analyse(rows: list[dict], d_from: str, d_to: str, recurring_rows: list[dict], data_end: str) -> dict:
    months = _months(d_from, d_to)
    cats: dict[str, dict] = {}
    merchants: dict[str, dict] = {}
    monthly: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    small = defaultdict(lambda: [0, 0.0])
    for r in rows:
        c = cats.setdefault(r["spend_category"], {"spent": 0.0, "refunds": 0.0, "count": 0, "merchants": defaultdict(float)})
        if r["amount"] < 0:
            c["spent"] += -r["amount"]; c["count"] += 1
            if -r["amount"] < LOW_SPEND and CATEGORIES[r["spend_category"]][1] == "variable":
                small[r["spend_category"]][0] += 1; small[r["spend_category"]][1] += -r["amount"]
        else:
            c["refunds"] += r["amount"]
        c["merchants"][r["merchant"]] += -r["amount"]
        monthly[r["booking_date"][:7]][r["spend_category"]] += -r["amount"]
        mm = merchants.setdefault(r["merchant"], {"merchant": r["merchant"], "net": 0.0, "count": 0, "names": Counter(),
                                                  "category": r["spend_category"]})
        mm["net"] += -r["amount"]; mm["count"] += 1
        mm["names"][r["counterparty"] or r["description"] or r["merchant"]] += 1

    def kind(k):
        return CATEGORIES[k][1]

    spending_keys = [k for k in cats if kind(k) in ("fixed", "variable", "transfer")]
    total_spent = sum(max(cats[k]["spent"] - cats[k]["refunds"], 0) for k in spending_keys)
    income = sum(cats[k]["refunds"] - cats[k]["spent"] for k in cats if kind(k) == "income")
    saved = sum(cats[k]["spent"] - cats[k]["refunds"] for k in cats if kind(k) == "saving")

    cat_list = []
    for k, c in cats.items():
        if kind(k) == "income":
            continue
        net = c["spent"] - c["refunds"]
        top = sorted(c["merchants"].items(), key=lambda x: -x[1])[:5]
        cat_list.append({
            "key": k, "label": CATEGORIES[k][0], "kind": kind(k),
            "spent": round(c["spent"], 2), "refunds": round(c["refunds"], 2), "net": round(net, 2),
            "per_month": round(net / months, 2), "count": c["count"],
            "share": round(net / total_spent * 100, 1) if total_spent and kind(k) != "saving" and net > 0 else None,
            "top": [{"merchant": m, "net": round(v, 2)} for m, v in top if v > 0],
        })
    cat_list.sort(key=lambda c: -c["net"])

    merch_list = sorted(
        ({"merchant": m["merchant"], "name": m["names"].most_common(1)[0][0], "net": round(m["net"], 2),
          "count": m["count"], "category": m["category"], "per_month": round(m["net"] / months, 2)}
         for m in merchants.values() if m["net"] > 0 and kind(m["category"]) != "income"),
        key=lambda m: -m["net"])

    by_kind = defaultdict(float)
    for c in cat_list:
        by_kind[c["kind"]] += max(c["net"], 0)

    month_keys = sorted(monthly)
    return {
        "period": {"from": d_from, "to": d_to, "months": round(months, 1)},
        "totals": {
            "income": round(income, 2), "spending": round(total_spent, 2), "saved": round(saved, 2),
            "spending_per_month": round(total_spent / months, 2), "income_per_month": round(income / months, 2),
            "savings_rate": round((income - total_spent) / income * 100, 1) if income > 0 else None,
        },
        "kinds": {k: round(v, 2) for k, v in by_kind.items()},
        "categories": cat_list,
        "merchants": merch_list[:30],
        "unassigned": [m for m in merch_list if m["category"] == "other"][:25],
        "small_purchases": {
            "threshold": LOW_SPEND,
            "count": sum(v[0] for v in small.values()),
            "total": round(sum(v[1] for v in small.values()), 2),
            "per_year": round(sum(v[1] for v in small.values()) / months * 12, 2),
            "by_category": sorted(({"key": k, "label": CATEGORIES[k][0], "count": v[0], "total": round(v[1], 2)}
                                   for k, v in small.items()), key=lambda x: -x["total"]),
        },
        "monthly": [{"month": m, **{k: round(v, 2) for k, v in monthly[m].items()}} for m in month_keys],
        "recurring": recurring(recurring_rows, data_end),
        "category_defs": [{"key": k, "label": v[0], "kind": v[1]} for k, v in CATEGORIES.items()],
    }


# ---------------------------------------------------------------- free money vs. what was really spent
_RATE_EUR = 0.93
_FIXED_SPEND = {"housing", "insurance", "utilities", "subscriptions", "bank_fees", "credit_card", "taxes", "pension",
                "deposit", "income", "family"}


def free_vs_spending(conn, today: date | None = None, months_back: int = 6) -> dict:
    """The plan's free amount per month next to what was really spent on non-fixed things (and on investments)
    in the last complete months."""
    from . import planner
    today = today or date.today()
    plan = planner.overview(conn, today)
    y, m, months = today.year, today.month, []
    for _ in range(months_back):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        months.append(f"{y}-{m:02d}")
    months.sort()
    rows = [dict(r) for r in conn.execute(
        """SELECT id, booking_date, amount, currency, counterparty, description,
                  COALESCE(category,'external') AS category FROM transactions
           WHERE booking_date >= ? AND booking_date < ? AND COALESCE(category,'external') != 'internal'""",
        (months[0] + "-01", today.strftime("%Y-%m") + "-01"))]
    rows = classify(rows, overrides(conn))
    var, inv = defaultdict(float), defaultdict(float)
    for r in rows:
        rate = {"CHF": 1.0, "EUR": _RATE_EUR}.get(r["currency"])
        if rate is None:
            continue
        v, mo, c = -r["amount"] * rate, r["booking_date"][:7], r["spend_category"]
        if c == "investments":
            inv[mo] += v
        elif c not in _FIXED_SPEND:
            var[mo] += v
    n = len(months)
    return {
        "free_per_month": plan["budget"]["free_on_spending"],
        "avg_spending": round(sum(var[mo] for mo in months) / n, 2),
        "avg_invest": round(sum(inv[mo] for mo in months) / n, 2),
        "spending_by_month": [{"month": mo, "spending": round(var[mo], 2), "invest": round(inv[mo], 2)} for mo in months],
    }
