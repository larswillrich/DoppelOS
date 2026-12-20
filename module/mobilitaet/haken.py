"""Beiträge des Moduls Mobilität zum Kern (siehe wissen/module.py): Leitstand-Seite, Tool im MCP «wissen», Programmprüfung.
Zahlungen zu Leasing und Versicherung kommen vom Modul Finanzen, wenn es an ist (module.angebot("zahlungen"))."""
import os

import kilometer as K
import mobilitaet as MO
import module as M

HIER = os.path.dirname(os.path.abspath(__file__))


def api(was, q, db):
    if was == "uebersicht":
        return MO.uebersicht(db, M.angebot("zahlungen"))
    if was == "kilometer":
        return {"plaene": MO.kilometerplaene(db)}
    return None


def api_post(was, d):
    """POST /api/mobilitaet/kilometer: {aktion: "stand", fahrzeug: "id:…", km, zeit?} | {aktion: "loeschen", fahrzeug, zeit, quelle}
    | {aktion: "sommer", prozent} | {aktion: "tesla", erzwingen?}. Tesla wird höchstens alle 20 Stunden von selbst gefragt."""
    if was != "kilometer":
        return None
    a = d.get("aktion")
    if a == "stand":
        return K.stand_speichern(str(d["fahrzeug"]), d["km"], "hand", d.get("zeit") or None, d.get("notiz"))
    if a == "loeschen":
        return {"geloescht": K.stand_loeschen(str(d["fahrzeug"]), d["zeit"], d["quelle"])}
    if a == "sommer":
        p = int(d.get("prozent", K.SOMMER_STANDARD))
        if not 0 <= p <= 60:
            raise ValueError("Prozent zwischen 0 und 60")
        K.wert_setzen("sommer_weniger", p)
        return {"sommer_weniger": p}
    if a == "tesla":
        return K.tesla_auffrischen(bool(d.get("erzwingen")))
    raise ValueError("unbekannte Aktion")


def einstieg():
    return {"Auto, Leasing, Fahrzeugversicherung, Ladekosten": "fahrzeuge(); Live-Daten des Autos über den MCP «tesla» (kostet je Abfrage)",
            "Kilometer-Kontingent, Leasing-Kilometer, Mehrkilometer": "kilometerplan(); Stand eintragen mit kilometerstand_eintragen()"}


def wissen_tools(mcp, db):
    @mcp.tool()
    def fahrzeuge() -> dict:
        """Noras Fahrzeuge aus dem Knowledge Graph mit allem, was daran hängt: Leasing oder Kauf, Versicherung, Werkstatt, Bussen,
        Abos – je mit Zeitstatus (läuft, endet bald, früher), wichtigsten Eigenschaften (Kennzeichen, Rate, Police …), offenen
        Fristen und, wenn die Finanz-App läuft, den Zahlungen dazu. Für «was kostet mich das Auto?», «wann endet das Leasing?»,
        «welche Versicherung hat das Auto?». Live-Daten (Akku, Ladeverlauf) liefert der MCP «tesla»."""
        return MO.uebersicht(db(), M.angebot("zahlungen"))

    @mcp.tool()
    def kilometerplan() -> dict:
        """Kilometer-Kontingent geleaster Fahrzeuge: Kontingent und Laufzeit laut Leasingvertrag, gefahrene Kilometer seit Beginn,
        erlaubt bis zum letzten Stand (mit weniger Fahrten im Sommer), Puffer (+ = Reserve), Prognose zum Vertragsende mit
        Mehrkilometerkosten und Empfehlung pro Monat. Stände kommen vom Tesla (höchstens täglich), von Hand und aus dem Vertrag.
        Für «reichen meine Kilometer?», «wie viel darf ich noch fahren?». Neuen Stand von Hand: kilometerstand_eintragen."""
        K.tesla_auffrischen()
        return {"plaene": [{k: v for k, v in p.items() if k not in ("kurve", "punkte")} for p in MO.kilometerplaene(db())]}

    @mcp.tool()
    def kilometerstand_eintragen(fahrzeug_id: int, km: float, datum: str = "") -> dict:
        """Kilometerstand eines Fahrzeugs (Graph-id aus fahrzeuge()) von Hand speichern, z.B. vom Tacho oder einer Werkstattrechnung.
        datum: JJJJ-MM-TT oder leer für jetzt."""
        return K.stand_speichern(f"id:{int(fahrzeug_id)}", km, "hand", datum or None)


def programme(e):
    return [("Tesla-Zugang", "Fahrzeugdaten (freiwillig)", MO.tesla_eingerichtet(),
             f"{os.path.expanduser('~/.local/share/wissen/venv/bin/python')} {HIER}/anschluesse/tesla_api.py --einrichten")]
