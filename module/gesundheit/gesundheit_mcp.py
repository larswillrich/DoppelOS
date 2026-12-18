"""MCP-Server "gesundheit": Gesundheitsdaten von Nora lesen, erfassen, korrigieren und Apple-Health-Exporte einlesen.

Logik in gesundheitspflege.py, Daten nur lokal (gesundheit.py). Schreibende Tools fragen in Claude Code vorher nach
(permissions.ask in ~/.claude/settings.json). Die Modelle der Ablage haben keinen Zugriff auf diesen Server.
"""
import functools, os, sys

sys.path.insert(0, os.path.join(os.path.abspath(__file__).rsplit(os.sep + "module" + os.sep, 1)[0], "wissen"))   # Kern
import module as _module  # noqa: E402
_module.einhaengen(alle_module=True)   # Ordner der Module, z.B. anschluesse/
import gesundheitspflege as G  # noqa: E402
import gesundheitsplan as P  # noqa: E402
from gesundheit import Datenfehler  # noqa: E402
from pfade import E  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402  (mcp 2.x)
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

mcp = E.fuer_profil(MCPServer("gesundheit", instructions=E.persoenlich(        # kurz halten: mehr als rund 2000 Zeichen kürzen Clients
    "Gesundheitsdaten von Nora (nicht der Familie): Labor, Blutdruck, Gewicht, Schlaf, Körpermasse, Diagnosen, Medikamente, Untersuchungen, Impfungen, Plan. "
    "Bei JEDER Frage zur Gesundheit zuerst diesen Server nutzen: ueberblick, werte, eintraege, plan, sonst sql; danach Dokumente im MCP 'wissen'. Datum und Quelle nennen. "
    "Nennt Nora etwas Neues, hier erfassen: Messung werte_eintragen; Diagnose, Medikament, Arztbesuch, Beschwerden eintrag_anlegen oder Bestehendes ändern (vorher suchen); "
    "Termine und Erledigtes plan_aktion. Nur was Nora sagt oder ein Dokument belegt, nichts schätzen. "
    "Neuer Apple-Health-Export: apple_health_importieren. Fehler: rueckgaengig. Keine Werte in Dateien im Drive.")))


def werkzeug(f):
    """Tool, dessen erwartete Fehler (Datenfehler) beim Modell ankommen; sonst zeigt mcp 2.x nur «Error executing tool»."""
    @functools.wraps(f)
    def g(*a, **k):
        try:
            return f(*a, **k)
        except Datenfehler as e:
            raise ToolError(str(e)) from None
    return mcp.tool()(g)


# ---------- Lesen ----------
@werkzeug
def ueberblick() -> dict:
    """Einstieg: heutiger Stand mit Alter der Daten, Hinweisen, jüngsten Geräte- und Laborwerten, Diagnosen, Medikamenten, Offenem und nächsten Planpunkten."""
    return G.ueberblick()


@werkzeug
def werte(suche: str = "", von: str = "", bis: str = "", buendelung: str = "auto") -> dict:
    """Messwerte im Verlauf, aus Befunden (Einzelwerte mit id, Referenz, Quelle) und von Geräten (Median, Minimum, Maximum).
    suche: Name, Gruppe oder Schlüssel, Komma = oder, z.B. "Blutdruck", "Ferritin, Hämoglobin", "Körpermasse". von/bis: JJJJ-MM-TT, JJJJ-MM oder JJJJ. suche oder von ist nötig.
    buendelung der Gerätewerte: auto, einzeln, woche, monat, jahr."""
    return G.werte(suche, von, bis, buendelung)


@werkzeug
def eintraege(suche: str = "", art: str = "") -> list[dict]:
    """Akte: Diagnosen, Medikamente, Eingriffe, Untersuchungen, Impfungen, Offenes, je mit id und Quelle.
    art: diagnose, medikament, eingriff, untersuchung, impfung, tracker, offen; leer = alle. suche: Komma = oder."""
    return G.eintraege(suche, art)


@werkzeug
def plan() -> dict:
    """Gesundheitsplan: Termine, To-dos und wiederkehrende Messungen mit Stand (ueberfaellig, jetzt, bald, spaeter, erledigt) und Schritten."""
    return P.plan()


@werkzeug
def datenmodell() -> dict:
    """Alle Messgrössen mit Schlüssel und erlaubten Einheiten, Arten, Körperbereiche, Felder und Tabellen. Vor dem Erfassen oder vor sql ansehen."""
    return G.datenmodell()


@werkzeug
def sql(abfrage: str, hoechstens: int = 500) -> dict:
    """Freie Auswertung: eine SELECT-Abfrage (SQLite), nur lesend. Tabellen: messwerte, geraetewerte, eintraege, quellen, plan … (Aufbau: datenmodell)."""
    return G.sql(abfrage, hoechstens)


@werkzeug
def aenderungen(anzahl: int = 20) -> list[dict]:
    """Protokoll der letzten Änderungen mit Nummer für rueckgaengig."""
    return G.aenderungen(anzahl)


# ---------- Schreiben ----------
@werkzeug
def werte_eintragen(zeit: str, werte: list[dict], quelle: dict | None = None) -> dict:
    """Trägt Messwerte eines Zeitpunkts ein (JJJJ-MM-TT oder JJJJ-MM-TTThh:mm). Schon vorhandene gleiche Werte werden übersprungen.
    werte: [{groesse (Schlüssel aus datenmodell), wert, einheit, referenz ("0.7-1.2", "≤115"), markierung (hoch|tief, nur wenn der Befund es so kennzeichnet), notiz}].
    Wert und Einheit so, wie sie im Befund stehen; umgerechnet wird automatisch. Blutdruck: rr_sys und rr_dia (mmHg), puls (/min).
    quelle: leer = Angabe von Nora heute. Für Dokumente {pfad (relativ zur Ablage) oder url (Gmail), titel, datum, geprueft: "original" (am Original geprüft) oder "text"}; eine bekannte Quelle wird ergänzt."""
    return G.werte_eintragen(zeit, werte, quelle)


@werkzeug
def wert_aendern(id: int, felder: dict) -> dict:
    """Korrigiert einen Messwert (id aus werte). felder: zeit, wert, einheit, referenz, markierung, notiz; nur die geänderten angeben."""
    return G.wert_aendern(id, felder)


@werkzeug
def eintrag_anlegen(eintrag: dict, quelle: dict | None = None) -> dict:
    """Legt einen Akteneintrag an. eintrag: {art, titel, von, bis (JJJJ, JJJJ-MM oder JJJJ-MM-TT), status (z.B. aktuell, beendet), details, gueltig_bis (Rezept), bereich, auffaellig, vertraulich,
    erklaert (Messgrössen mit Komma, deren Abweichung die Diagnose erklärt)}. Vorher mit eintraege prüfen, ob es ihn schon gibt. Beschwerden und offene Fragen: art "offen". quelle wie bei werte_eintragen."""
    return G.eintrag_anlegen(eintrag, quelle)


@werkzeug
def eintrag_aendern(id: int, felder: dict) -> dict:
    """Ändert einen Akteneintrag (id aus eintraege), z.B. ein Medikament beenden: {status: "beendet", bis: "2026-12-01"}. Nur die geänderten Felder angeben; "" leert ein Feld."""
    return G.eintrag_aendern(id, felder)


@werkzeug
def loeschen(was: str, id: int) -> dict:
    """Löscht einen wert, eintrag oder eine quelle (samt allen Werten und Einträgen daraus). Nur für falsch Erfasstes; Beendetes mit eintrag_aendern abschliessen."""
    return G.loeschen(was, id)


@werkzeug
def messgroesse_anlegen(schluessel: str, name: str, gruppe: str, einheit: str) -> dict:
    """Legt eine Messgrösse an, die es im datenmodell noch nicht gibt (z.B. ein neuer Laborwert). Bestehende Gruppe verwenden, wo sie passt."""
    return G.groesse_anlegen(schluessel, name, gruppe, einheit)


@werkzeug
def messung_ausschliessen(zeit: str, grund: str) -> dict:
    """Entfernt eine Gerätemessung (Zeitpunkt genau wie in werte) dauerhaft, auch aus späteren Exporten, z.B. weil eine andere Person gemessen hat."""
    return G.ausschliessen(zeit, grund)


@werkzeug
def plan_aktion(schluessel: str, was: str, schritt: str = "", datum: str = "") -> dict:
    """Planpunkt bearbeiten (schluessel aus plan). was: erledigt, zurueck (letztes Erledigen), termin (mit datum JJJJ-MM-TT), schritt_an / schritt_aus (mit dem genauen Text in schritt), loeschen."""
    return G.plan_aktion(schluessel, was, schritt, datum)


@werkzeug
def plan_speichern(punkt: dict) -> dict:
    """Legt einen Planpunkt an oder ändert die angegebenen Felder. punkt: {schluessel, titel, art (arzt|messen|geraet|daten), faellig (JJJJ-MM-TT), warum, bereich,
    schritte [Text, …], dauer (Tage), intervall ("3m" Monate, "7t" Tage), messung ("blutdruck"), fehlt [Text, …]}."""
    return G.plan_speichern(punkt)


@werkzeug
def apple_health_importieren(datei: str = "", trotzdem: bool = False) -> dict:
    """Liest einen vollständigen Apple-Health-Export ein (dauert 10 bis 30 Sekunden) und ersetzt den vorigen; von Hand Erfasstes und Ausschlüsse bleiben.
    Ohne datei: neuestes Export-ZIP in ~/Downloads. Das ZIP wandert danach aus Downloads in den lokalen Ordner neben der Datenbank. Nennt, was neu ist.
    Ältere oder deutlich kleinere Exporte werden abgelehnt; trotzdem=True nur, wenn Nora den kleineren ausdrücklich will."""
    return G.apple_importieren(datei, trotzdem)


@werkzeug
def rueckgaengig(aenderung: int) -> dict:
    """Nimmt eine Änderung zurück (Nummer aus der Antwort oder aus aenderungen). Nicht möglich für Apple-Health-Importe."""
    return G.rueckgaengig(aenderung)


if __name__ == "__main__":
    mcp.run()
