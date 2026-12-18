"""Beiträge des Moduls Gesundheit zum Kern (siehe wissen/module.py): Leitstand-API und lokale Dateien.

GET  /api/gesundheit/uebersicht|reihen|signale|plan     POST /api/gesundheit/plan     GET /modul-datei/gesundheit?name=…
Daten liegen nur in der eigenen lokalen Datenbank (gesundheit.py), nie im Drive.
"""
import gesundheit
import gesundheitsplan
import gesundheitssignale


def api(was, q, db):
    return {"uebersicht": gesundheit.uebersicht, "reihen": gesundheit.reihen, "signale": gesundheitssignale.signale,
            "plan": gesundheitsplan.plan}.get(was, lambda: None)()


def api_post(was, d):
    if was != "plan":
        return None
    try:
        gesundheitsplan.aendern(d)
    except gesundheit.Datenfehler as e:
        raise ValueError(str(e)) from None
    return gesundheitsplan.plan()


def datei(q):
    """Aufnahmen neben der Gesundheitsdatenbank, nie aus dem Drive."""
    return gesundheit.lokale_datei(q.get("name", ""))
