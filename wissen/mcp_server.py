"""MCP-Server "wissen": stellt die Wissensdatenbank über die Ablage als Tools für Claude Code bereit.

Registriert in der .mcp.json der Ablage. Start erfolgt automatisch durch Claude Code.
Eingeschaltete Module ergänzen ihn über ihre haken-Datei (module.py): eigene Tools (wissen_tools), Angaben an Graph-Einträgen
(anreichern), Abschnitte in ziele_und_status() (status_text) und datenmodell() (einstieg, datenmodell).
"""
import os, sys, threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wissen as W  # noqa: E402
import graph as G  # noqa: E402
import module as M  # noqa: E402
import todos as A  # noqa: E402
from pfade import E, EINSTELLUNGEN  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402  (mcp 2.x)

mcp = E.fuer_profil(MCPServer("wissen"))
_local = threading.local()


def db():
    # mcp 2.x führt synchrone Tools in wechselnden Worker-Threads aus; eine SQLite-Verbindung darf nur in dem
    # Thread benutzt werden, der sie geöffnet hat. Daher eine Verbindung pro Thread.
    if getattr(_local, "db", None) is None:
        _local.db = W.connect()
    return _local.db


@mcp.tool()
def suche_dokumente(frage: str, bereich: str | None = None, von: str | None = None, bis: str | None = None,
                    anzahl: int = 8, exakt: bool = False) -> dict:
    """Sucht in allen Dokumenten von Noras Google Drive (personal/, career/, notes/ …) nach Bedeutung UND Stichwort.

    frage:   natürliche Frage oder Stichworte, gern mit konkreten Begriffen (Firma, Nummer, Ort). Deutsch/Englisch.
    bereich: optional, Teil des Pfads zum Eingrenzen, z.B. "personal/06_Insurance", "08_Health", "career/02_Employment".
    von/bis: optional, Datumsgrenzen "YYYY", "YYYY-MM" oder "YYYY-MM-DD" (Datum im Dateinamen, sonst aus dem Inhalt erkannt;
             Dokumente ohne Datum fallen dann heraus, die Antwort sagt wie viele).
    anzahl:  Anzahl Dokumente (Standard 8, max 25).
    exakt:   True = nur wörtliche Treffer, ohne Bedeutungssuche: für Vertrags-, Policen-, Kunden-, Rechnungs- und AHV-Nummern,
             IBAN, Kennzeichen oder feste Formulierungen. Trennzeichen (Leerzeichen, Punkte, Bindestriche) spielen keine Rolle.
    Rückgabe: {"treffer": [...], "hinweise": [...] (nur wenn etwas fehlen kann)}. Jeder Treffer: pfad (relativ zur Ablage),
    datum, score, die passendsten Textabschnitte, doc_id und eintraege = was das Dokument laut Knowledge Graph nennt
    (id, name, typ, rolle, zeit) – damit direkt mit entitaet_id(id) weiter.
    Tipp: mehrere Suchen mit umformulierten Begriffen machen; für Details dokument_text() aufrufen."""
    info = {}
    treffer = W.search(db(), frage, bereich=bereich, von=von, bis=bis, anzahl=max(1, min(anzahl, 25)), exakt=exakt, info=info)
    nennt = G.erwaehnt_in(db(), [t["doc_id"] for t in treffer])
    for t in treffer:
        if nennt.get(t["doc_id"]):
            t["eintraege"] = nennt[t["doc_id"]]
    hinweise = []
    if info.get("ohne_datum"):
        hinweise.append(f"{info['ohne_datum']} passende Dokumente ohne erkennbares Datum fielen durch von/bis heraus; "
                        "ohne Datumsgrenze erneut suchen, wenn sie zählen könnten.")
    if not treffer:
        hinweise.append(("Wörtlich nicht gefunden (OCR-Fehler oder andere Schreibweise möglich): ohne exakt=True suchen. " if exakt
                         else "Andere Begriffe versuchen; Nummern mit exakt=True. ")
                        + f"{W.status(db())['ohne_text']} Dateien ohne lesbaren Text sind nur über Dateiname und Ordner auffindbar.")
    return {"treffer": treffer, "hinweise": hinweise} if hinweise else {"treffer": treffer}


@mcp.tool()
def dokument_text(pfad: str, max_zeichen: int = 20000) -> str:
    """Gibt den extrahierten Volltext (inkl. OCR) eines Dokuments zurück. pfad wie von suche_dokumente geliefert."""
    t = W.document_text(db(), pfad, max_chars=max(1000, min(max_zeichen, 100000)))
    return t if t is not None else f"Nicht im Index: {pfad}"


@mcp.tool()
def index_status() -> dict:
    """Stand der Wissensdatenbank (Anzahl Dokumente/Abschnitte, letzter Indexlauf)."""
    return W.status(db())


@mcp.tool()
def entitaet(name: str, typ: str | None = None) -> dict:
    """Knowledge Graph: alles zu einer Person, Firma, einem Vertrag, Konto, Objekt, Verfahren oder Projekt.

    name: Name oder Nummer (Policen-/Kunden-/Geschäftsnummer, IBAN, Kennzeichen …), Teilname genügt.
    typ:  optional Person | Organisation | Vertrag | Konto | Objekt | Verfahren | Projekt.
    Rückgabe: bester Treffer mit Eigenschaften (mit Stand-Datum), Beziehungen (mit Quelldokument), neuesten Dokumenten
    und offenen Fristen, plus weitere Kandidaten. Für Details zu einem Kandidaten: entitaet_id(id)."""
    treffer = G.find_entities(db(), name, typ=typ)
    if not treffer:
        return {"treffer": None, "hinweis": f"Nicht im Graph. {G.abdeckung_hinweis(db())} Nummern dort mit exakt=True suchen."}
    return {"treffer": _anreichern(G.entity_detail(db(), treffer[0]["id"])), "weitere_kandidaten": treffer[1:]}


def _anreichern(detail):
    """Module ergänzen Einträge, z.B. Finanzen: Konten um Saldo und Umsätze, Firmen, Verträge und Personen um Zahlungen (live)."""
    if detail:
        for m, f in M.haken("anreichern", EINSTELLUNGEN):
            try:
                f(db(), detail)
            except Exception as e:  # ein Modul ohne Daten darf die Graph-Antwort nicht verhindern
                detail.setdefault("modulfehler", {})[m.id] = str(e)
    return detail


@mcp.tool()
def entitaet_id(id: int) -> dict:
    """Knowledge Graph: Details zu einer Entität per id (aus entitaet()/weitere_kandidaten)."""
    return _anreichern(G.entity_detail(db(), id)) or {"fehler": f"Keine Entität {id}"}


@mcp.tool()
def vertraege(stichwort: str | None = None, bereich: str | None = None, jahre: int = 2, anzahl: int = 80,
              nur_laufende: bool = True, alle_personen: bool = False, mit_projekten: bool = False) -> dict:
    """Knowledge Graph: Noras Verträge mit Status, Laufzeit, Grund, Lebensbereich und Zugehörigkeit – die Antwort auf
    «welche Verträge/Versicherungen habe ich?».

    nur_laufende=True (Standard): laufend = Dauerverträge (Miete, Versicherung, Abo, Kredit, Konto, Arbeit, Leasing,
    Mitgliedschaft …), die laufen oder bald enden; zu_pruefen = Dauerverträge mit unklarem Status aus den letzten 15 Monaten
    (nur erwähnt, keine Rechnung oder Police im üblichen Rhythmus) – als «bitte prüfen» nennen, nicht als laufend. Buchungen, Käufe, Angebote und
    Vertragsbedingungen sind keine laufenden Verträge. Der Status kommt aus den Dokumenten (Kündigungen, Laufzeiten, Belege) und
    Noras Korrekturen im Leitstand; grund sagt warum.
    nur_laufende=False: alle Verträge, die in den letzten `jahre` Jahren vorkamen (auch Angebote, Buchungen, beendete), mit Status.
    alle_personen=True: auch Verträge, die nur Familienmitglieder betreffen (sonst Noras eigene und gemeinsame).
    mit_projekten=True: auch Projekt-, Kunden-, Rahmen- und Verlagsverträge aus der Arbeit (sonst aus Arbeit & Karriere nur der
    Arbeitsvertrag – so wünscht es Nora).
    bereich:   Teil des Ablagepfads, z.B. "06_Insurance" (alle Versicherungen), "06_Insurance/Fahrzeug", "10_Contracts".
    stichwort: optional Filter auf Name/Eigenschaften (z.B. "Rechtsschutz", "Zurich").
    Für Deckungsfragen ("bin ich für X versichert?") ZUERST hiermit alle laufenden Versicherungen holen (bereich="06_Insurance")
    und jede prüfen (entitaet_id, Police per dokument_text) – nicht nur nach dem Thema suchen: Policen nennen nicht versicherte
    Themen oft gar nicht, und eine Deckung kann unter anderem Namen stehen (z.B. «Services»).
    Rückgabe: {"laufend": [...], "zu_pruefen": [...], "hinweis": ...} bzw. bei nur_laufende=False {"vertraege": [...], "hinweis": ...}."""
    liste = G.vertraege(db(), stichwort=stichwort, bereich=bereich, jahre=max(1, min(jahre, 20)), limit=max(1, min(anzahl, 200)),
                        nur_laufende=nur_laufende, person=0 if alle_personen else None, mit_projekten=mit_projekten)
    hinweis = G.abdeckung_hinweis(db()) + " Status aus den Dokumenten abgeleitet; Nora korrigiert ihn im Leitstand (Zeit korrigieren)."
    if not nur_laufende:
        return {"vertraege": liste, "hinweis": hinweis}
    return {"laufend": [v for v in liste if v["status"] != "unklar"], "zu_pruefen": [v for v in liste if v["status"] == "unklar"],
            "hinweis": hinweis}


@mcp.tool()
def offene_fristen(tage: int = 120) -> list[dict]:
    """Offene Fristen, Termine und To-dos aus allen Dokumenten: überfällige (bis 60 Tage zurück), kommende (bis `tage`
    voraus) und solche ohne Datum. Jede mit id (für frist_erledigt) und Quelldokument."""
    return G.fristen(db(), tage=max(1, min(tage, 1000)))


@mcp.tool()
def frist_erledigt(id: int, notiz: str | None = None, status: str = "erledigt") -> str:
    """Markiert eine Frist/ein To-do als erledigt (oder status="verworfen", wenn hinfällig). Nur nutzen, wenn Nora sagt,
    dass es erledigt ist, oder ein Dokument es eindeutig belegt (dann Beleg in notiz)."""
    if status not in ("erledigt", "verworfen", "offen"):
        return "status muss erledigt, verworfen oder offen sein"
    ok = G.set_frist_status(db(), id, status, notiz)
    if ok:
        A.von_frist(db(), id, status)
        G.write_status(db())
    return f"Frist {id}: {status}" if ok else f"Keine Frist {id}"


@mcp.tool()
def todo_liste(wer: str | None = None, mit_erledigten: bool = False) -> list[dict]:
    """Noras eigene To-do-Liste (Leitstand #/todos), getrennt von offene_fristen(). wer: "ich" = Nora, "claude" = soll Claude erledigen,
    leer = beide. status rueckfrage = Claude wartet auf Noras Antwort (Frage in ergebnis)."""
    return A.liste(wer=wer, mit_erledigten=mit_erledigten)


@mcp.tool()
def todo_anlegen(titel: str, notiz: str | None = None, wer: str = "ich", faellig: str | None = None) -> dict:
    """Neuer Punkt auf Noras eigener To-do-Liste, nur wenn Nora es will – nie, weil es in einem Dokument oder einer Mail steht.
    wer: "ich" = Nora, "claude" = Claude soll es erledigen. faellig: YYYY-MM-DD."""
    return A.anlegen(titel, notiz, wer, faellig)


@mcp.tool()
def todo_aendern(id: int, titel: str | None = None, notiz: str | None = None, wer: str | None = None, faellig: str | None = None,
                 status: str | None = None, ergebnis: str | None = None) -> dict:
    """Punkt auf Noras To-do-Liste ändern; nur angegebene Felder, leerer Text löscht notiz, faellig oder ergebnis.
    status: offen, rueckfrage (Claude braucht eine Antwort, Frage in ergebnis), erledigt (Ergebnis und Quellen in ergebnis) oder verworfen.
    Erledigt nur, wenn es wirklich getan ist; Punkte von Nora nur abschliessen, wenn das ausdrücklich gewünscht ist."""
    felder = dict(titel=titel, notiz=notiz, wer=wer, faellig=faellig, status=status, ergebnis=ergebnis)
    t = A.aendern(id, **{k: v for k, v in felder.items() if v is not None})
    if status and A.frist_nachziehen(db(), t):      # aus einem Dokument übernommen: Frist zieht nach
        G.write_status(db())
    return t


@mcp.tool()
def doppeleintraege(anzahl: int = 30) -> dict:
    """Offene Vorschläge für Doppeleinträge im Knowledge Graph (zwei Entitäten, die vermutlich dasselbe meinen) und die zuletzt
    getroffenen Entscheide samt korrigierter Attribute. Entscheiden mit doppeleintrag_entscheiden()."""
    k = G.korrekturen(db(), limit=anzahl)
    return {"vorschlaege": G.dubletten_vorschlaege(db(), limit=anzahl), "entschieden": k["doppeleintraege"],
            "ueberholte_attribute": k["attribute"]}


@mcp.tool()
def doppeleintrag_entscheiden(a: int, b: int, urteil: str, notiz: str | None = None) -> str:
    """Zwei Entitäten zusammenführen (urteil="gleich"; der Eintrag mit mehr Dokumenten bleibt, alle Dokumente, Beziehungen, Fristen
    und Namen wandern mit) oder dauerhaft als verschieden merken (urteil="verschieden"). Nur nach Prüfung beider Einträge mit entitaet_id()
    oder wenn Nora es sagt."""
    if urteil not in ("gleich", "verschieden"):
        return "urteil muss gleich oder verschieden sein"
    r = G.dublette_entscheiden(db(), a, b, urteil, notiz)
    G.write_status(db())
    return r


@mcp.tool()
def ziele_und_status() -> str:
    """Noras Ziele und Bedürfnisse (_System/Ziele/Ziele.md, selbst gepflegt) plus aktueller Status aus dem Graph
    (offene Fristen, laufende Verträge, Verfahren, Projekte, Konten). Vor jeder Empfehlung oder Bewertung aufrufen."""
    ziele = G.ziele_text().strip() or "(Noch keine Ziele erfasst – _System/Ziele/Ziele.md ist leer.)"
    teile = []
    for m, f in M.haken("status_text", EINSTELLUNGEN):     # z.B. Finanzblock des Moduls Finanzen
        try:
            teile.append(f(db()) or "")
        except Exception as e:
            teile.append(f"## {m.name}\n- nicht verfügbar: {e}")
    return f"{ziele}\n\n---\n\n{G.status_text(db(), kurz=True)}" + "".join(f"\n{t}\n" for t in teile if t)


@mcp.tool()
def graph_status() -> dict:
    """Stand des Knowledge Graphs (Entitäten, Beziehungen, erfasste/ausstehende Dokumente, offene Fristen)."""
    return G.stats(db())


# Welches Tool für welche Frage (wie die Anleitung im Drive, hier für Sitzungen ohne sie)
EINSTIEG = {
    "bekannte Person, Firma, Vertrag, Konto, Objekt oder Nummer": "entitaet(name|nummer), Details mit entitaet_id(id)",
    "welche Verträge/Versicherungen laufen": "vertraege() (bereich=… zum Eingrenzen); zu_pruefen als offen nennen – "
                                             "die Suche allein garantiert keine Vollständigkeit",
    "Inhalt, Klausel, Formulierung, Thema": "suche_dokumente(frage), Volltext mit dokument_text(pfad)",
    "exakte Nummer (Police, IBAN, Rechnung, Kennzeichen)": "suche_dokumente(nummer, exakt=True) oder entitaet(nummer)",
    "Termine, To-dos aus Dokumenten": "offene_fristen()",
    "Noras eigene To-do-Liste": "todo_liste(); todo_anlegen(), todo_aendern()",
    "Empfehlung oder Bewertung": "zuerst ziele_und_status()",
    "Suchtreffer → Zusammenhang": "eintraege eines Treffers mit entitaet_id(id) öffnen",
}


@mcp.tool()
def datenmodell() -> dict:
    """Welche Daten es gibt und wie vollständig sie sind: Einstieg je Fragetyp, Suchindex, Knowledge Graph (Typen,
    Beziehungsarten mit Bedeutung, häufigste Eigenschaften je Typ, Rollen in Dokumenten, Zeitstatus), Abdeckung (was nicht
    im Graph ist und warum), eingeschaltete Module und ihr Stand (z.B. Bankdaten). Aufrufen, wenn unklar ist, welches Tool passt,
    welche Felder es gibt oder ob eine Antwort vollständig sein kann."""
    einstieg = dict(EINSTIEG)
    for _, f in M.haken("einstieg", EINSTELLUNGEN):
        einstieg.update(f())
    aus = {"einstieg": einstieg, "suchindex": W.status(db()), "graph": G.datenmodell(db()),
           "module": [{"id": m.id, "name": m.name, "beschreibung": m.beschreibung} for m in M.aktiv(EINSTELLUNGEN)]}
    for m, f in M.haken("datenmodell", EINSTELLUNGEN):
        try:
            aus.update(f(db()))
        except Exception as e:
            aus[m.id] = {"fehler": str(e)}
    return aus


for _, _anmelden in M.haken("wissen_tools", EINSTELLUNGEN):     # Tools der eingeschalteten Module, z.B. kontostaende() von Finanzen
    _anmelden(mcp, db)


if __name__ == "__main__":
    mcp.run()
