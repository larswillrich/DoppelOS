"""Beiträge des Moduls Karriere zum Kern (siehe wissen/module.py): Leitstand-Seite und Tools im MCP «wissen».
Den Lohnverlauf bietet das Modul Finanzen an (module.angebot("lohnverlauf")); ohne es fehlt nur dieser Teil."""
import karriere as K
import module as M


def api(was, q, db):
    if was == "uebersicht":
        return K.uebersicht(db, M.angebot("lohnverlauf"))
    return None


def einstieg():
    return {"Bewerbungen, Recruiter, Lebenslauf, Lohnentwicklung": "karriere_uebersicht()"}


def wissen_tools(mcp, db):
    @mcp.tool()
    def karriere_uebersicht() -> dict:
        """Noras Karriere auf einen Blick: laufender Arbeitsvertrag (Lohn, Kündigungsfrist, Fristen), Bewerbungen der letzten
        zwei Jahre mit Stand, Stelle, Gehaltsvorstellung und Phase (offen | zusage | abgeschlossen), Recruiter mit letztem Kontakt,
        Lebenslauf (Arbeit und Ausbildung) und – wenn die Finanz-App Lohndaten hat – Lohn und Bonus je Jahr.
        Stand und Phase kommen aus den Dokumenten; für Details entitaet_id(id) und suche_dokumente()."""
        return K.uebersicht(db(), M.angebot("lohnverlauf"))
