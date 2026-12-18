"""Beiträge des Moduls Finanzen zum Kern (siehe wissen/module.py): Tools im MCP «wissen», Zahlungen an Graph-Einträgen,
Finanzblock in ziele_und_status(), Programmprüfung und Grundeinstellungen der Finanz-App. Liest die Datenbank der Finanz-App
nur (finanzen.py); schreiben kann nur der Dienst selbst (dienst/, MCP «finanzen»)."""
import json, os

import finanzen as F
from pfade import E

DIENST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dienst")


def anreichern(db, detail):
    """Konto-Einträge um Saldo und Umsätze, Firmen, Verträge und Personen um Zahlungen ergänzen (live)."""
    try:
        z = F.zahlungen_fuer_entitaet(db, detail["id"])
        if z:
            detail["finanzdaten"] = z
    except Exception as e:  # Finanz-DB fehlt oder ist gesperrt: Graph-Antwort trotzdem liefern
        detail["finanzdaten_fehler"] = str(e)


def status_text(db):
    try:
        return F.status_text(db)
    except Exception as e:
        return f"## Finanzen\n- nicht verfügbar: {e}"


def _bankstand():
    try:
        return F.daten_stand()
    except Exception as e:  # Finanz-DB fehlt oder ist gesperrt: Antwort trotzdem liefern
        return {"fehler": str(e)}


def einstieg():
    return {"Beträge, Ausgaben, Verlauf, Abos": "umsaetze(), monatsuebersicht(), wiederkehrende_zahlungen(), kontostaende()"}


def datenmodell(db):
    return {"bankdaten": _bankstand()}


def wissen_tools(mcp, db):
    @mcp.tool()
    def kontostaende(mit_null: bool = False) -> list[dict]:
        """Aktuelle Salden aller Bankkonten und Pockets aus Noras lokaler Finanz-App, mit Stand-Datum
        und zugehöriger Konto-Entität im Graph. mit_null=True zeigt auch leere Konten. Quelle: Finanz-App (Bank-API/Auszüge)."""
        return F.kontostaende(db(), mit_null=mit_null)

    @mcp.tool()
    def umsaetze(suche: str | None = None, konto: str | None = None, von: str | None = None, bis: str | None = None,
                 min_betrag: float | None = None, max_betrag: float | None = None, nur_extern: bool = False,
                 anzahl: int = 50) -> dict:
        """Kontoumsätze durchsuchen (alle Konten inkl. Pockets), neueste zuerst, mit Summe je Währung.

        suche:      Wörter in Empfänger/Auftraggeber oder Verwendungszweck (alle müssen vorkommen), z.B. "Krankenkasse", "Miete".
        konto:      Teil von Konto-ID, Kontoname oder Bank, z.B. "Savings", "Taxes 2026".
        von/bis:    "YYYY-MM-DD" oder "YYYY-MM". min_betrag/max_betrag: Betragsgrenzen (absolut).
        nur_extern: True blendet Umbuchungen zwischen eigenen Konten/Pockets, Währungswechsel und Familienüberweisungen aus.
        Jeder Umsatz hat kategorie = extern | intern | familie. Betrag: + Eingang, − Ausgang.
        daten_stand: letzte Buchung und letzter Abgleich je Bank – jüngere Umsätze fehlen noch."""
        return {**F.umsaetze(suche, konto, von, bis, min_betrag, max_betrag, nur_extern, max(1, min(anzahl, 500))), "daten_stand": _bankstand()}

    @mcp.tool()
    def monatsuebersicht(monate: int = 12, waehrung: str = "") -> dict:
        """Einnahmen, Ausgaben und Saldo je Monat über alle Konten (ohne interne Umbuchungen; Familienüberweisungen separat)
        plus grösste Ausgaben nach Empfänger. Für Fragen zu Budget, Sparquote, Ausgabenentwicklung.
        daten_stand: letzte Buchung und letzter Abgleich je Bank (der laufende Monat ist erst bis dahin gefüllt)."""
        return {**F.monatsuebersicht(max(1, min(monate, 36)), waehrung), "daten_stand": _bankstand()}

    @mcp.tool()
    def wiederkehrende_zahlungen(monate: int = 13) -> dict:
        """Regelmässige Zahlungen (Prämien, Abos, Miete, Vorsorge …) mit typischem Betrag, Rhythmus, Hochrechnung pro Jahr und
        passender Graph-Entität (Vertrag/Organisation). Damit Prämien gegen Policen abgleichen oder vergessene Abos finden;
        die Graph-Zuordnung läuft über den Namen und ist ein Vorschlag.
        Rückgabe: {"zahlungen": [...], "daten_stand": letzte Buchung und letzter Abgleich je Bank}."""
        return {"zahlungen": F.wiederkehrende(db(), monate=max(3, min(monate, 36))), "daten_stand": _bankstand()}


def programme(e):
    ok = os.access(DIENST + "/.venv/bin/python", os.X_OK) and os.path.exists(DIENST + "/.env")
    return [("Finanz-App", "Konten und Ausgaben", ok,
             "Schritt „Finanzen“ einschalten und „Fehlendes anlegen“, dann den Bankzugang in module/finanzen/dienst/.env eintragen")]


def anlegen(e):
    """Grundeinstellungen der Finanz-App, wenn der Schritt «Finanzen abgleichen» an ist; Bankzugang und Muster trägt man danach dort ein."""
    ziel, muster = os.path.join(DIENST, ".env"), os.path.join(DIENST, ".env.example")
    if not e["schritte"]["finanzen"] or os.path.exists(ziel) or not os.path.exists(muster):
        return []
    with open(muster, encoding="utf-8") as f:
        text = f.read()
    sicherung = os.path.join(E.voll(e["ablage"]["ordner"]), "_System/Finanzen/finance-backup.sqlite")
    for k, v in {"BACKUP_PATH": sicherung, "OWNER_NAMES": e["profil"]["name"], "FAMILY_NAMES": ",".join(e["profil"]["haushalt"])}.items():
        text = text.replace(f"\n{k}=\n", f"\n{k}={json.dumps(v, ensure_ascii=False) if v else ''}\n")
    with open(os.open(ziel, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    return ["module/finanzen/dienst/.env"]


ANGEBOTE = {"lohnverlauf": F.lohnverlauf, "zahlungen": F.zahlungen_fuer_entitaet}
