"""MCP-Server "finanzen": die Finanz-App PersonalAccountManager als Tools für Claude.

Start (stdio): <projekt>/.venv/bin/python <projekt>/app/mcp_server.py
Registriert in der .mcp.json der Ablage (Einstellungen → MCP-Server). Nutzt dieselbe Logik wie die Web-App
(Finance Manager, Analyse, Tesla-Check); alles läuft lokal auf der SQLite-Datenbank.
"""
from __future__ import annotations

import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)  # .env, static files and relative paths resolve as in the web app

from mcp.server.mcpserver import MCPServer  # noqa: E402  (mcp 2.x)

from app import config, db, main as M, planner, spending, sync  # noqa: E402

mcp = MCPServer("finanzen")
db.init()


def _r(x, n=2):
    return round(x, n) if isinstance(x, (int, float)) else x


# ---------------------------------------------------------------- Überblick & Tagesplan
@mcp.tool()
def heute() -> dict:
    """Tagesplan aus dem Finance Manager: Stand des Lohnkontos (Bank oder selbst eingetragen), was diesen Monat noch
    davon abgeht, Jahresreserve, Sicherheitspolster und vor allem: wie viel JETZT aufs Alltagskonto überwiesen werden kann
    (und wie viel nach dem Gehalt). Dazu Status Gehalt, Überweisungen Lohnkonto→Alltagskonto und zum Kreditkonto.
    «konten» nennt, welche Bank hinter Lohnkonto und Alltagskonto steht."""
    p = M.plan()
    t, b = p["today"], p["budget"]
    sal = next((i for i in p["items"] if i["active"] and i["kind"] == "income"), None)
    return {
        "datum": t["date"],
        "konten": {"lohnkonto": p["roles"]["main"], "alltagskonto": p["roles"]["spending"]},
        "lohnkonto_stand": t["main_balance"], "stand_vom": t["main_balance_date"],
        "quelle": "selbst eingetragen" if t["balance_source"] == "manual" else "Bankdaten",
        "jetzt_aufs_alltagskonto": _r(max(t["transferable_now"] or 0, 0)),
        "nach_gehalt_aufs_alltagskonto": t["transferable_after_salary"],
        "lohnkonto_zu_kurz_um": _r(-t["transferable_now"]) if (t["transferable_now"] or 0) < 0 else 0,
        "noch_abgehend_diesen_monat": [{"posten": x["name"], "betrag": x["amount"], "tag_ca": x["day"]} for x in t["open_bills"]],
        "summe_noch_abgehend": t["open_total"],
        "jahresreserve_auf_lohnkonto": t["reserve_now"], "sicherheitspolster": t["buffer"],
        "gehalt": {"betrag": sal["amount"] if sal else None, "eingegangen": bool(sal and sal["paid_this_month"]),
                   "erwartet_um_tag": t["salary_day"]},
        "diesen_monat_aufs_alltagskonto_ueberwiesen": t["moved_to_spending"],
        "kreditkonto_eur": {"name": b["loan_account"], "geplant": t["loan_plan_eur"], "erledigt": t["loan_done_eur"]},
        "monatlich_frei_auf_alltagskonto": b["free_on_spending"],
    }


@mcp.tool()
def monatsplan() -> dict:
    """Der Monatsplan (Finance Manager): wohin das Gehalt jeden Monat fliesst – Fixkosten vom Lohnkonto, Jahresreserve, Betrag
    aufs Alltagskonto, Kreditkonto (EUR), Steuerrücklage, Unterstützung, frei verfügbarer Rest – plus Fixkosten je Kategorie und
    alle Plan-Posten mit Planwert, letzter echter Buchung und Abgleich-Status (ok/differs/no bank data)."""
    p = M.plan()
    items = [{"id": i["id"], "posten": i["name"], "art": i["kind"], "bereich": i["section"], "konto": i["account"],
              "betrag": i["amount"], "waehrung": i["currency"], "monate": i["months"] or "monatlich", "aktiv": bool(i["active"]),
              "letzte_buchung": (i["actual"] or {}).get("last_amount"), "am": (i["actual"] or {}).get("last_date"),
              "status": i["status"], "notiz": i["note"]} for i in p["items"]]
    return {"budget": p["budget"], "konten": p["roles"], "kurs_basis_pro_eur": p["settings"].get("eur_chf"),
            "fixkosten_je_kategorie": [{"kategorie": g["label"], "pro_monat": g["amount"]} for g in p["groups"]["groups"]],
            "frei_pro_monat": p["groups"]["free"], "posten": items}


@mcp.tool()
def prognose_lohnkonto() -> dict:
    """Prognose des Lohnkonto-Stands Tag für Tag bis Ende nächsten Monats: alle erwarteten Eingänge (Gehalt) und
    Abbuchungen mit Datum, tiefster Stand und Stand am Monatsende."""
    f = M.plan()["forecast"]
    pts = f["points"]
    if not pts:
        return {"hinweis": "kein Kontostand des Lohnkontos vorhanden"}
    low = min(pts, key=lambda p: p["balance"])
    return {"von": f["start"], "bis": f["end"], "ereignisse": f["events"],
            "tiefster_stand": {"datum": low["date"], "betrag": low["balance"]}, "stand_ende": pts[-1]["balance"]}


@mcp.tool()
def jahreszahlungen() -> list[dict]:
    """Jährliche und quartalsweise Zahlungen der nächsten 12 Monate (aus der Reserve auf dem Lohnkonto bezahlt), je Monat."""
    return M.plan()["calendar"]


@mcp.tool()
def pruefergebnisse() -> dict:
    """Was beim Abgleich von Excel-Plan, Bankdaten und Dokumenten aufgefallen ist, plus wiederkehrende Zahlungen,
    die noch nicht im Plan stehen."""
    p = M.plan()
    return {"befunde": p["sheet_findings"], "nicht_im_plan": p["not_in_plan"]}


# ---------------------------------------------------------------- Konten & Buchungen
@mcp.tool()
def konten() -> list[dict]:
    """Alle Konten (je Bank und Währung, auch Unterkonten wie Savings/Taxes) mit aktuellem Saldo, Stand-Datum
    und Anzahl Buchungen. Leere Konten (Saldo 0) werden weggelassen."""
    return [{"id": a["id"], "bank": a["bank"], "name": a["name"], "waehrung": a["currency"], "saldo": a["balance"],
             "stand": a["balance_date"], "buchungen": a["tx_count"], "erste": a["first_tx"], "letzte": a["last_tx"]}
            for a in M.accounts() if a["balance"] is None or abs(a["balance"] or 0) > 0.004]


@mcp.tool()
def buchungen(suche: str | None = None, konto: str | None = None, von: str | None = None, bis: str | None = None,
              anzahl: int = 50) -> dict:
    """Buchungen durchsuchen, neueste zuerst. suche: Text in Gegenpartei/Beschreibung/Referenz. konto: Konto-ID(s),
    kommagetrennt (siehe konten()). von/bis: YYYY-MM-DD. Betrag: + Eingang, − Ausgang. Kategorie: external/internal/family/savings."""
    r = M.transactions(account=konto, date_from=von, date_to=bis, q=suche, limit=max(1, min(anzahl, 500)), offset=0)
    return {"gesamt": r["total"], "buchungen": [
        {"datum": t["booking_date"], "betrag": t["amount"], "waehrung": t["currency"], "gegenpartei": t["counterparty"],
         "text": t["description"], "konto": f'{t["bank"]} {t["account_name"] or ""}'.strip(), "kategorie": t["category"]}
        for t in r["items"]]}


@mcp.tool()
def monatsuebersicht(waehrung: str = config.BASE_CURRENCY, von: str | None = None, bis: str | None = None) -> list[dict]:
    """Einnahmen, Ausgaben und Gespartes je Monat (ohne Umbuchungen zwischen eigenen Konten)."""
    return [r for r in M.monthly(date_from=von, date_to=bis) if r["currency"] == waehrung]


# ---------------------------------------------------------------- Analyse
@mcp.tool()
def ausgabenanalyse(von: str | None = None, bis: str | None = None, waehrung: str = config.BASE_CURRENCY) -> dict:
    """Ausgaben nach Kategorie (Wohnen, Restaurants, Reisen …) mit Anteil und Ø pro Monat, grösste Händler,
    Fix- vs. variable Kosten, Sparquote, Kleinbeträge und erkannte Abos/wiederkehrende Zahlungen."""
    a = M.analysis(date_from=von, date_to=bis, currency=waehrung)
    if a.get("empty"):
        return {"hinweis": "keine Buchungen"}
    return {"zeitraum": a["period"], "summen": a["totals"], "fix_variabel_sparen": a["kinds"],
            "kategorien": [{k: c[k] for k in ("label", "net", "per_month", "share", "count")} for c in a["categories"]],
            "top_haendler": a["merchants"][:15], "wiederkehrend": [r for r in a["recurring"] if r["active"]],
            "kleinbetraege": {k: a["small_purchases"][k] for k in ("threshold", "count", "total", "per_year")}}


@mcp.tool()
def frei_verfuegbar_vs_ausgaben(monate: int = 6) -> dict:
    """Vergleicht das monatlich frei verfügbare Geld (Finance Manager) mit dem, was in den letzten Monaten tatsächlich
    frei ausgegeben wurde (Konsum ohne Fixkosten) und mit den Krypto-Käufen."""
    with db.connect() as conn:
        ctx = spending.free_vs_spending(conn)
    free = ctx["free_per_month"]
    return {"frei_pro_monat": free, "monate": [
        {"monat": m["month"], "konsum": m["spending"], "krypto": m["invest"],
         "rest_nach_konsum": _r(free - m["spending"]), "rest_nach_konsum_und_krypto": _r(free - m["spending"] - m["invest"])}
        for m in ctx["spending_by_month"][-monate:]],
        "durchschnitt_konsum": ctx["avg_spending"], "durchschnitt_krypto": ctx["avg_invest"]}


@mcp.tool()
def vermoegen() -> dict:
    """Vermögen: Nettovermögen, Aufteilung (Bankkonten, Säule 3a, Wertschriften, Krypto, übriges Geld, Kautionen,
    Schulden) und jede Position mit Wert, Stichtag und Quelle. Werte älter als 45 Tage sind als 'veraltet' markiert."""
    d = M.wealth_get()
    return {"summen": d["totals"], "aufteilung": {g["label"]: g["amount"] for g in d["groups"]},
            "hinweis": "Steuer-Pockets zählen zum Vermögen, gehören aber dem Steueramt: 'net_free' ist das Nettovermögen ohne sie.",
            "bankkonten": [{"konto": b["name"], "betrag": b["chf"], "waehrung": config.BASE_CURRENCY, "stand": b["date"],
                            "zweckgebunden_steuern": b["group"] == "taxes"} for b in d["bank"]],
            "positionen": [{"position": a["name"], "art": a["kind"], "wert": a["value"], "waehrung": a["value_currency"],
                            "gezaehlt": a["chf"], "anteil_prozent": a["share"], "stand": a["date"], "quelle": a["source"],
                            "veraltet": a["stale"], "titel": a["holdings"]} for a in d["assets"]],
            "ohne_wert": d["missing"]}


# ---------------------------------------------------------------- Aktionen (schreibend)
def _sichern() -> None:
    """Jede Änderung sofort ins Drive sichern (BACKUP_PATH); ein Fehler dabei bricht die Aktion nicht ab."""
    try:
        from app import backup
        backup.backup()
    except Exception:
        pass


@mcp.tool()
def kontostand_eintragen(betrag: float, datum: str | None = None, gehalt_schon_drin: bool = True,
                         bereits_abgebucht: list[int] | None = None) -> dict:
    """Trägt den exakten Stand des Lohnkontos ein (z.B. nach dem Gehaltseingang). bereits_abgebucht: IDs der Plan-Posten, die
    schon vom Konto weg sind, aber noch nicht in den Bankdaten stehen (IDs aus heute()/monatsplan()). Gilt, bis neuere
    Bankdaten kommen. Gibt den neuen Tagesplan zurück. Nur aufrufen, wenn die Person den Kontostand nennt."""
    M.plan_balance({"amount": betrag, "date": datum or date.today().isoformat(), "salary_in": gehalt_schon_drin,
                    "paid_ids": bereits_abgebucht or []})
    _sichern()
    return heute()


@mcp.tool()
def kontostand_zuruecksetzen() -> dict:
    """Verwirft den selbst eingetragenen Stand des Lohnkontos; danach gelten wieder die Bankdaten."""
    M.plan_balance_clear()
    _sichern()
    return heute()


@mcp.tool()
def plan_posten_aendern(id: int, betrag: float | None = None, aktiv: bool | None = None, notiz: str | None = None) -> dict:
    """Ändert einen Plan-Posten im Finance Manager (Betrag, an/aus, Notiz). id aus monatsplan(). Nur auf ausdrücklichen Wunsch."""
    body = {"id": id}
    if betrag is not None:
        body["amount"] = betrag
    if aktiv is not None:
        body["active"] = aktiv
    if notiz is not None:
        body["note"] = notiz
    M.plan_item(body)
    _sichern()
    return {"ok": True, "budget": M.plan()["budget"]}


@mcp.tool()
def haendler_kategorie_setzen(haendler: str, kategorie: str) -> dict:
    """Ordnet einen Händler (Schlüssel aus ausgabenanalyse().top_haendler[].merchant) dauerhaft einer Kategorie zu.
    Kategorien: housing, utilities, insurance, taxes, subscriptions, bank_fees, groceries, restaurants, transport, travel,
    shopping, health, leisure, credit_card, cash, people, other, family, pension, deposit, investments."""
    with db.connect() as conn:
        spending.set_override(conn, haendler, kategorie)
    _sichern()
    return {"ok": True}


@mcp.tool()
def synchronisieren() -> dict:
    """Holt neue Daten: liest neue Kontoauszüge (camt.053, UBS-PDF, Revolut-CSV) aus den überwachten Ordnern und neue
    Buchungen über die Bankschnittstelle (Enable Banking). Wie der Knopf 'Sync all'."""
    r = sync.run()
    return {"neue_buchungen": r["new_transactions"], "dateien": r["files"], "schnittstellen": r["apis"], "backup": r.get("backup")}


if __name__ == "__main__":
    mcp.run()
