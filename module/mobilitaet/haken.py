"""Beiträge des Moduls Mobilität zum Kern (siehe wissen/module.py): Leitstand-Seite, Tool im MCP «wissen», Programmprüfung.
Zahlungen zu Leasing und Versicherung kommen vom Modul Finanzen, wenn es an ist (module.angebot("zahlungen"))."""
import os

import mobilitaet as MO
import module as M

HIER = os.path.dirname(os.path.abspath(__file__))


def api(was, q, db):
    if was == "uebersicht":
        return MO.uebersicht(db, M.angebot("zahlungen"))
    return None


def einstieg():
    return {"Auto, Leasing, Fahrzeugversicherung, Ladekosten": "fahrzeuge(); Live-Daten des Autos über den MCP «tesla» (kostet je Abfrage)"}


def wissen_tools(mcp, db):
    @mcp.tool()
    def fahrzeuge() -> dict:
        """Noras Fahrzeuge aus dem Knowledge Graph mit allem, was daran hängt: Leasing oder Kauf, Versicherung, Werkstatt, Bussen,
        Abos – je mit Zeitstatus (läuft, endet bald, früher), wichtigsten Eigenschaften (Kennzeichen, Rate, Police …), offenen
        Fristen und, wenn die Finanz-App läuft, den Zahlungen dazu. Für «was kostet mich das Auto?», «wann endet das Leasing?»,
        «welche Versicherung hat das Auto?». Live-Daten (Akku, Ladeverlauf) liefert der MCP «tesla»."""
        return MO.uebersicht(db(), M.angebot("zahlungen"))


def programme(e):
    return [("Tesla-Zugang", "Fahrzeugdaten (freiwillig)", MO.tesla_eingerichtet(),
             f"{os.path.expanduser('~/.local/share/wissen/venv/bin/python')} {HIER}/anschluesse/tesla_api.py --einrichten")]
