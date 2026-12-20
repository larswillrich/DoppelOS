"""MCP-Server "tesla": Zustand und Ladeverlauf des eigenen Autos, nur lesend (Zugang aus tesla_api.py).

Registriert nur für den Drive-Ordner. Tesla rechnet Abfragen einzeln ab (monatlich 10 USD Nachlass): keine Abfragen in Schleifen.
"""
import datetime, os, re, sys

sys.path.insert(0, os.path.join(os.path.abspath(__file__).rsplit(os.sep + "module" + os.sep, 1)[0], "wissen"))   # Kern
import module as _module  # noqa: E402
_module.einhaengen(alle_module=True)   # Ordner der Module, z.B. anschluesse/
import tesla_api as T  # noqa: E402
import kilometer as K  # noqa: E402
from pfade import E, EINGANG  # noqa: E402
from dateien import frei  # noqa: E402
from pfade import DRIVE  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402  (mcp 2.x)

mcp = E.fuer_profil(MCPServer("tesla", instructions=E.persoenlich("Tesla von Nora, nur lesend. Tesla rechnet jede Abfrage ab: sparsam nutzen, nie in Schleifen. "
                "Verträge, Leasing und Versicherung zum Auto stehen im MCP 'wissen'.")))
t = T.Tesla()
MEILE = 1.609344


def _vin(vin):
    if not vin:
        autos = t.holen("/api/1/vehicles").get("response") or []
        if len(autos) != 1:
            raise ValueError(f"{len(autos)} Fahrzeuge im Konto, bitte vin angeben (siehe fahrzeuge)")
        vin = autos[0]["vin"]
    if not re.fullmatch(r"[A-Z0-9]{17}", vin):
        raise ValueError("Ungültige Fahrgestellnummer")
    return vin


def _km(x):
    return None if x is None else round(x * MEILE, 1)


def _status(d):
    """Auswahl aus der Tesla-Antwort, Meilen in Kilometer. Fehlende Angaben fallen weg."""
    lade, klima, auto = (d.get(k) or {} for k in ("charge_state", "climate_state", "vehicle_state"))
    stand = max((x.get("timestamp") or 0 for x in (lade, klima, auto)), default=0)
    out = {"stand": datetime.datetime.fromtimestamp(stand / 1000).isoformat(timespec="minutes") if stand else None,
           "akku_prozent": lade.get("battery_level"), "reichweite_km": _km(lade.get("battery_range")),
           "ladegrenze_prozent": lade.get("charge_limit_soc"), "ladezustand": lade.get("charging_state"),
           "ladeleistung_kw": lade.get("charger_power"), "minuten_bis_voll": lade.get("minutes_to_full_charge"),
           "zuletzt_geladen_kwh": lade.get("charge_energy_added"), "kilometerstand": _km(auto.get("odometer")),
           "verriegelt": auto.get("locked"), "software": auto.get("car_version"),
           "innen_grad": klima.get("inside_temp"), "aussen_grad": klima.get("outside_temp"),
           "reifendruck_bar": {k[-2:]: round(v, 2) for k, v in auto.items() if re.fullmatch(r"tpms_pressure_[fr][lr]", k) and v} or None}
    return {k: v for k, v in out.items() if v is not None}


@mcp.tool()
def fahrzeuge() -> list[dict]:
    """Fahrzeuge im Tesla-Konto mit Fahrgestellnummer, Name und Zustand (online, asleep, offline)."""
    return [{"vin": x.get("vin"), "name": x.get("display_name"), "zustand": x.get("state")}
            for x in t.holen("/api/1/vehicles").get("response") or []]


@mcp.tool()
def fahrzeugstatus(vin: str = "", live: bool = False) -> dict:
    """Akku, Reichweite, Kilometerstand, Laden, Klima, Reifendruck. Standard sind die zuletzt gemeldeten Werte (weckt das Auto nicht,
    Uhrzeit in "stand", immer mitnennen). Den Kilometerstand liefert Tesla nur mit live=True: fragt das Auto direkt, teurer und nur
    möglich, wenn es wach ist (z.B. während oder kurz nach einer Fahrt oder beim Laden)."""
    vin = _vin(vin)
    try:
        if live:
            d = t.holen(f"/api/1/vehicles/{vin}/vehicle_data", {"endpoints": "charge_state;climate_state;vehicle_state"})
        else:
            d = t.holen(f"/api/1/vehicles/{vin}/vehicle_data_cached")
    except T.TeslaFehler as e:
        if live and e.code == 408:
            raise ValueError("Das Auto schläft oder ist offline. Ohne live=True die zuletzt gemeldeten Werte abrufen.") from None
        if not live and e.code in (404, 412):
            raise ValueError("Keine gespeicherten Werte vorhanden. Mit live=True versuchen.") from None
        raise
    s = _status(d.get("response") or {})
    if s.get("kilometerstand"):           # für den Kilometerplan (Leitstand → Mobilität), Abfrage ist ohnehin bezahlt
        try:
            K.stand_speichern(f"vin:{vin}", s["kilometerstand"], "tesla")
        except Exception:
            pass
    if "kilometerstand" not in s:
        s["hinweis"] = "Kilometerstand nur mit live=True, wenn das Auto wach ist"
    return s


@mcp.tool()
def ladeverlauf(seite: int = 1, anzahl: int = 20) -> dict:
    """Ladevorgänge, die Tesla abrechnet (Supercharger), mit Ort, Zeit, Kosten und Rechnungs-IDs wie von Tesla geliefert.
    Laden an der eigenen Wallbox ist darin in der Regel nicht enthalten."""
    return t.holen("/api/1/dx/charging/history", {"pageNo": max(1, seite), "pageSize": max(1, min(anzahl, 50))})


@mcp.tool()
def laderechnung_ablegen(rechnung_id: str) -> str:
    """Holt eine Laderechnung als PDF nach Input/ (die nächste Ablage sortiert sie ein). rechnung_id aus ladeverlauf (contentId)."""
    if not re.fullmatch(r"[\w-]{1,100}", rechnung_id):
        raise ValueError("Ungültige Rechnungs-ID")
    pdf = t.holen(f"/api/1/dx/charging/invoice/{rechnung_id}", roh=True)
    if not pdf.startswith(b"%PDF"):
        raise ValueError("Tesla hat kein PDF geliefert")
    os.makedirs(os.path.join(DRIVE, EINGANG), exist_ok=True)
    p = frei(os.path.join(DRIVE, EINGANG, f"Tesla_Laderechnung_{rechnung_id}.pdf"))
    with open(p, "wb") as f:
        f.write(pdf)
    return os.path.relpath(p, DRIVE)


if __name__ == "__main__":
    mcp.run()
