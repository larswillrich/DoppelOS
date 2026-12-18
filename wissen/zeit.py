"""Zeit im Knowledge Graph: Ist ein Eintrag aktuell oder ehemalig, und seit/bis wann? Dazu der Lebenslauf einer Person
(Arbeit, Wohnen, Ausbildung). Bisher sah ein früherer Arbeitgeber aus wie der heutige, eine gekündigte Versicherung wie eine laufende.

g_zeit hält je Entität fest: status ('aktuell' | 'endet_bald' | 'ehemalig' | 'unklar'), von, bis ('YYYY', 'YYYY-MM' oder
'YYYY-MM-DD', so genau wie belegt; bei Laufendem das belegte künftige Ende), grund (kurz, ohne Namen), quelle ('regel' | 'hand').
Die Haushalt-Personen selbst (Hauptperson + graph.familie) haben keine Zeile. Korrekturen von Nora (Leitstand) stehen in
g_zeit_korrektur und gehen jeder Regel vor. Dazu: zeitleiste(db, id) für die Ereignisse eines Eintrags, zeitstrahl(db, person) für
den Gesamtblick über alle Lebensbereiche.

Verträge haben eigene Regeln (_vertrag). Zuerst die Vertragsart (vertragsart): Nur Dauerverträge können «laufen»; Buchungen,
Käufe und Bußgelder sind mit ihrem Termin erledigt, Angebote und Anträge nach 90 Tagen, Bedingungen (AGB) haben keine eigene
Laufzeit. Bei Dauerverträgen, in dieser Reihenfolge: Kündigung (Dokument oder Beziehung) mit dem Ende aus Dokument, Beziehung oder
Eigenschaft – es sei denn, danach kamen weiter Rechnungen oder Policen; Ablösung durch einen Nachfolgevertrag; Verkauf des versicherten Objekts; belegtes Ende einer
Beziehung; Laufzeit mit Ende in der Zukunft; sonst Belege (Rechnung, Police, Auszug, Lohnabrechnung …) im Zahlungsrhythmus
(_fenster). Dossiers, Steuer- und Gerichtsunterlagen zählen nicht als Beleg; nur Erwähntes bleibt «unklar».

Andere Einträge, in dieser Reihenfolge:
1. Beziehungen zu Haushalt-Personen (wer arbeitet dort, wohnt dort, ist versichert …): Ein belegtes Ende (bis) gilt, solange
   frische Belege ohne Ende, die nach dem Ende datiert sind, es nicht deutlich überwiegen (FRISCH_FAKTOR) – Lebensläufe und
   Lohnabrechnungen nennen den heutigen Arbeitgeber laufend, einzelne Fehlangaben eines Enddatums kippen ihn nicht. Ein Ende in
   der Zukunft heißt: läuft noch.
2. Ausdrückliche Endsignale: Kündigung (Beziehung kuendigt) oder Eigenschaften wie gekündigt, beendet, aufgelöst, saldiert, Austritt.
3. Sonst das Alter des letzten Belegs, je Typ (AKTIV_TAGE / ALT_TAGE). Behörden, Gerichte und Personen werden nicht über das
   Alter «ehemalig» – dort heißt lange nichts gehört nur «unklar».
Wohnungen: Einzug, den zwei Dokumente bestätigen, Auszug aus der jüngsten Aussage (Kündigung, Abnahme, Mietschuldenfreiheit gehen
der längeren Laufzeit eines befristeten Vertrags vor); Abrechnungen und Steuerunterlagen zählen dafür nicht. Eine Wohnung endet
mit ihrem gekündigten Mietvertrag. Im Lebenslauf fallen Wohnungen weg, die die Person nur für ein Familienmitglied
mitunterschrieben hat (dort ist nur dieses gemeldet), und eine amtliche Anmeldung anderswo beendet die vorherige Wohnung.
Ohne Modell: Die Signale reichen; ein Modelllauf lohnt sich erst für einzelne widersprüchliche Fälle.
    ~/.local/share/wissen/venv/bin/python wissen/zeit.py                 # alles ableiten
    ~/.local/share/wissen/venv/bin/python wissen/zeit.py --lebenslauf    # zusätzlich den Lebenslauf der Hauptperson zeigen
"""
import collections, datetime, json, os, re, sqlite3, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pakete  # noqa: E402

FRISCH_TAGE = 365          # «frisch» = Belege aus dem letzten Jahr
FRISCH_FAKTOR = 3          # so viel mehr frische offene als frische beendete Belege braucht es, um ein belegtes Ende zu überstimmen
FRISCH_MIN = 3
LAUFEND_TAGE = 540         # ohne Ende: noch aktuell, wenn der letzte Beleg der Beziehung höchstens so alt ist
AKTIV_TAGE = {"Vertrag": 540, "Konto": 540, "Objekt": 540, "Organisation": 540, "Verfahren": 365, "Projekt": 365, "Person": 730}
ALT_TAGE = {"Vertrag": 1095, "Konto": 1460, "Objekt": 1095, "Organisation": 1460, "Verfahren": 730, "Projekt": 730}
BALD_TAGE = 90             # «endet bald»: belegtes Ende innerhalb dieser Frist, oder Kündigung aus dem letzten halben Jahr
NIE_ALT = pakete.nie_ehemalig()       # Bereiche, in denen «lange nichts gehört» nicht «ehemalig» heißt (pakete/themen/)
ENDE = re.compile(r"\b(gekündigt|gekuendigt|beendet|aufgelöst|aufgeloest|saldiert|erloschen|inaktiv|geschlossen|ausgetreten|austritt)\b", re.I)
# Felder und Werte, die Rechte oder Möglichkeiten beschreiben («Kündigungsrecht», «jederzeit kündbar», «ordentliche Kündigung
# ausgeschlossen»), sind kein Ende
_NUR_RECHT = re.compile(r"recht|form der|frist|bedingung|möglich|moeglich|bei verzug|ordentlich|kann|jederzeit|frühestens|"
                        r"fruehestens|kündbar|kuendbar|rückzahlung|rueckzahlung|sofern|falls|\bwenn\b|nicht|bis zur|bis auf|automatisch|"
                        r"ungekündigt|ungekuendigt|offen|verhandelbar|gespräch|gespraech|vorzeitig|früherer|frueherer|option|geplant|"
                        r"erwäg|erwaeg|überleg|ueberleg|anfrage", re.I)
# Ein Feld meldet ein Ende nur, wenn sein Wert damit beginnt («gekündigt», «Status: aufgelöst») oder ein Datum nennt
_ENDE_START = re.compile(r"^\s*(gekündigt|gekuendigt|beendet|aufgelöst|aufgeloest|saldiert|erloschen|inaktiv|geschlossen|ausgetreten)\b", re.I)
# Beziehungsarten, die über das Bestehen einer Beziehung wenig sagen: Sie zählen nur, wenn es keine tragende gibt
# (eine Bewerbung oder ein Kontakt beim früheren Arbeitgeber macht ihn nicht wieder aktuell).
SCHWACH = {"kontaktiert", "bezug", "betrifft", "beteiligt_an", "zahlt_an", "bewirbt_sich_bei", "interessiert_an", "stellt_rechnung_an"}
LEBENSLAUF = {"arbeit": ("arbeitet_bei",), "wohnen": ("wohnt_in", "mietet"), "ausbildung": ("studiert_an",)}

# ---------------------------------------------------------------- Verträge: Art, Belege, Rhythmus
# Nur Dauerverträge (Miete, Versicherung, Abo, Kredit, Konto, Arbeit, Leasing, Mitgliedschaft …) können «laufen». Buchungen,
# Käufe, Aufträge und Bußgelder sind mit ihrem Termin erledigt; Angebote, Anträge und Suchabos sind keine abgeschlossenen
# Verträge; Bedingungen (AGB, Reglemente) und Geheimhaltungsvereinbarungen haben keine eigene Laufzeit.
VERTRAGSARTEN = ("dauer", "einmalig", "angebot", "bedingungen")
_ANGEBOT = re.compile(r"offerte|angebot|\bantrag|vergleich|kostenvoranschlag|bewerbung|anfrage|vorschlag|entwurf|simulation|"
                      r"interessent|suchabo", re.I)
_BEDINGUNGEN = re.compile(r"\bagb\b|bedingungen|reglement|tarifblatt|produktinformation|merkblatt|datenschutz|leistungsbeschreibung|"
                          r"\bavb\b|richtlinie|\bnda\b|geheimhaltung|confidentiality|vertraulichkeit|\bterms\b", re.I)
_MIETWAGEN = re.compile(r"sixt|\bavis\b|alamo|europcar|hertz|enterprise|billiger-mietwagen|autoeurope|mietwagen|mietbuchung|transporter", re.I)
_EINMALIG = re.compile(r"buchung|reservierung|ticket|fahrkarte|\bflug|flight|hotel|airbnb|unterkunft|bestell|kaufvertrag|kaufquittung|"
                       r"\bkauf\b|verkauf|auftr(a|ä)g|rechnung|bu(ß|ss)geld|busse\b|strafbefehl|eintritt|veranstaltung|\bevent|seminar|"
                       r"workshop|kongress|registrierung|umzug|lieferung|reparatur|esim|übernahme|uebernahme|gutschein|spende|"
                       r"erbvertrag|notarvertrag|konvention|verpflichtungserklärung|behandlungsvertrag", re.I)
_DAUER = re.compile(r"versicherung|police|mietvertrag|untermiet|langzeitmiete|\babo\b|abonnement|mitgliedschaft|kredit|darlehen|"
                    r"hypothek|konto|leasing|arbeitsvertrag|anstellung|vorsorge|strom|"
                    r"\bgas\b|internet|mobilfunk|festnetz|hosting|domain|lizenz|subscription|premium|\bplan\b|tarif|depot|sparplan|"
                    r"kreditkarte|mitglied|\bverein\b|krankenkasse|rahmenvertrag|dienstleistungsvertrag|dienstvertrag|mandat|vollmacht|"
                    r"kundenkonto|kundenkarte|account|carsharing|mobility|parkplatz|einstellplatz|garage|garantie|einlagerung|"
                    r"verwahrung|versorgung|verwalter|reinigungsvertrag|wartung|verlagsvertrag|autorenvertrag|agreement|\bsow\b|"
                    r"statement of work|\bmsa\b|weiterleitung|software|spar-vertrag" + "".join("|" + t for t in [pakete.begriffe("dauer")] if t), re.I)
_DAUER_STARK = re.compile(r"versicherung|schutzbrief|\babo\b|abonnement|mitgliedschaft" + "".join("|" + t for t in [pakete.begriffe("dauer_stark")] if t), re.I)
_BUCHUNG = re.compile(r"buchung|\bflug|hotel|reservierung|ticket", re.I)
_KURZZEIT = re.compile(r"\(\s*\d+\s*(tag|tage|stunden)\b|\b\d+\s*tage\b", re.I)          # «Abo (7 Tage)», «eSIM 10 Tage»
_EINMALIG_BEREICH = pakete.vertragsbereiche("einmalig")     # aus pakete/themen/: Verträge dort sind meist Buchungen
_DAUER_BEREICH = pakete.vertragsbereiche("dauer")           # … und dort Dauerverträge
_DAUER_GANZ = pakete.ganze_bereiche("dauer")                # ganzer Bereich («*»), auch Unterkategorien, die es nicht gibt
_REISE_FELDER = {"Hinflug", "Rückflug", "Check-in", "Check-out", "Abflug", "Ankunft", "Reisedatum", "Abreise", "Anreise"}

# Dokumentarten (g_docs.doc_typ): Kündigung, Sekundärquelle (fasst nur zusammen), Beleg (zeigt, dass der Vertrag zu dem Datum
# bestand), vorwärts (Rechnung oder Police für eine neue Periode – kommt so etwas nach einer Kündigung, läuft der Vertrag weiter).
_KUENDIGUNG = re.compile(r"(?<!an)k(ü|ue|u)ndigung|auflösung|aufloesung|vertragsende|vertragsbeendigung|austritt", re.I)
_SEKUNDAER = re.compile(r"dossier|steuer(erkl|übersicht|uebersicht|unterlage|veranlagung|formular|amt)|übersicht|uebersicht|"
                        r"zusammenfassung|notiz|lebenslauf|scheidung|gericht|bonität|bonitaet|betreibung|analyse|präsentation|liste", re.I)
_BELEG = re.compile(r"rechnung|prämie|praemie|beitrag|police|versicherungs|lohn|kontoauszug|depotauszug|abrechnung|ausweis|saldo|"
                    r"mietzins|verlängerung|verlaengerung|zahlung|quittung|vertrag|bestätigung|bestaetigung|kundenkarte|mitglied|"
                    r"bescheinigung|zusage|willkommen", re.I)
_KEIN_BELEG = re.compile(r"(?<!an)k(ü|ue|u)ndigung|offerte|angebot|antrag|mahnung|erinnerung", re.I)
# Kontoauszüge über viele Monate zeigen auch alte Zahlungen: kein Beleg für «läuft nach der Kündigung weiter»
_VORWAERTS = re.compile(r"rechnung|prämie|praemie|beitrag|police|versicherungskarte|lohnabrechnung|verlängerung|verlaengerung", re.I)
_NACHLAUF = re.compile(r"schluss|endabrechnung|endrechnung|nebenkosten|gutschrift|rückerstattung|rueckerstattung|rückzahlung|"
                       r"rueckzahlung", re.I)
# Schreiben nach dem Ende, die nur abwickeln (Abrechnung, Übergabe, Kaution, Beanstandung …): kein Zeichen, dass der Vertrag weiterläuft
_NACHLAUF_TEXT = re.compile(r"abrechnung|nebenkosten|betriebskosten|heizkosten|schluss|rückerstattung|rueckerstattung|gutschrift|"
                            r"rückzahlung|rueckzahlung|übergabe|uebergabe|schlüssel|schluessel|kaution|mietzinshaftung|abmeldung|"
                            r"nachmieter|auszug|beanstand|forderung|mahnung|inkasso|betreibung", re.I)
# Wohnen: Abrechnungen, Steuer-, Zahlungs- und Bewerbungsunterlagen nennen ihren Zeitraum, nicht Ein- oder Auszug
_PERIODE = re.compile(r"abrechnung|nebenkosten|betriebskosten|heizkosten|steuer|veranlagung|lohn|police|prämie|praemie|rechnung|"
                      r"kontoauszug|einzahl|zahlschein|zahlungsaufforderung|offerte|angebot|bewerbung|anfrage|anmeldeformular|"
                      r"bonität|bonitaet|schufa|kredit|mietzins|erhöhung|erhoehung|anpassung", re.I)
# Arbeit: Beginn und Ende nur aus Unterlagen über das Arbeitsverhältnis selbst (Vertrag, Zeugnis, Aufhebung, Lohn, Meldungen
# zur Sozialversicherung). Lebensläufe, Profil-Folien, Kundenangebote, Richtlinien, Vertragsangebote und Entwürfe nennen oft andere
# Zeiträume (Projekte, Gültigkeit, Unterschriftsdatum) und zählen dafür nicht.
_ARBEIT_KERN = re.compile(r"arbeitsvertrag|vertrag\b|zeugnis|aufhebung|kündigung|kuendigung|lohn|gehalt|payslip|salär|salaer|"
                          r"meldebescheinigung|sozialversicherung|personalstammblatt|personalbogen|personalfragebogen|eintritt|"
                          r"austritt|onboarding|welcome|willkommen|bescheinigung|bestätigung|bestaetigung|referenz", re.I)
_ARBEIT_NICHT = re.compile(r"lebenslauf|\bcv\b|präsentation|praesentation|one-?pager|profil|angebot|offerte|richtlinie|policy|"
                           r"handbuch|checkliste|notiz|steuererkl|steuerveranlagung|veranlagung|übersicht|uebersicht|bewerbung|"
                           r"anschreiben|entwurf|vorlage|zeiterfassung|arbeitszeit|finanz", re.I)
_ARBEIT_ENDE = re.compile(r"zeugnis|aufhebung|kündigung|kuendigung|austritt|abmeld|arbeitsbescheinigung|meldebescheinigung", re.I)
# Amtliche Meldung eines Wohnsitzes (E-Mails darüber zählen nicht); Wochenaufenthalt und Nebenwohnsitz beenden keine Wohnung
_MELDUNG = re.compile(r"melde(bestätigung|bestaetigung|bescheinigung)|anmeldebestätigung|anmeldebestaetigung|abmelde|abmeldung|"
                      r"wohnsitz(bestätigung|bestaetigung|bescheinigung)|residence.confirmation|einzugsanzeige|wegzug|zuzug|"
                      r"einwohner(dienste|kontrolle|amt)|bevölkerungsamt|bevoelkerungsamt|wohnungsgeberbe", re.I)
_NEBENWOHNSITZ = re.compile(r"wochenaufenthalt|nebenwohnsitz|zweitwohnsitz|nebenwohnung|zweitwohnung", re.I)
# Mietverträge über die Wohnung selbst (nicht Parkplatz, Kaution, Fahrzeug)
_WOHNUNGSMIETE = re.compile(r"miet(vertrag|verhältnis|verhaeltnis)|untermiet|mietaufhebung", re.I)
_KEINE_WOHNUNGSMIETE = re.compile(r"einstell|parkplatz|garage|motorrad|stellplatz|kaution|spardepot|lager|mietwagen|fahrzeug|\bauto",
                                  re.I)
_DATUM = re.compile(r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})|(\d{4})-(\d{2})-(\d{2})")
_PER = re.compile(r"(?:per|zum|zu|auf|bis|ende|endet|ablauf)\s+(?:den\s+|dem\s+|am\s+)?(\d{1,2}\.\s?\d{1,2}\.\s?\d{4}|\d{4}-\d{2}-\d{2})", re.I)
_LAUFZEIT_FELD = re.compile(r"laufzeit|gültig|gueltig|periode|versicherungsdauer|vertragsdauer|ablauf|zeitraum|schlussrate|"
                            r"letzte rate|vertragsende|enddatum", re.I)
_MONATE = {m: i + 1 for i, m in enumerate(("januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september",
                                            "oktober", "november", "dezember"))}
_MONAT_JAHR = re.compile(r"\b(januar|februar|märz|maerz|april|mai|juni|juli|august|september|oktober|november|dezember)\s+(\d{4})\b", re.I)
_ZYKLUS = [(7, re.compile(r"/\s*woche|wöchentlich|woechentlich|pro woche", re.I)),
           (31, re.compile(r"monats|/\s*monat|monatlich|pro monat|\bmtl", re.I)),          # Monatsrate, -prämie, -gebühr, 2-Monats-Abo
           (92, re.compile(r"quartal", re.I)),
           (365, re.compile(r"jahres|/\s*jahr|jährlich|jaehrlich|pro jahr|p\.\s?a\.", re.I))]  # Jahresprämie, -beitrag, -gebühr
_FENSTER = {7: 62, 31: 90, 92: 200, 365: 430}    # Monatsabo ohne Rechnung seit 3 Monaten: eher beendet als laufend
FENSTER_STANDARD = 430      # ohne erkennbaren Zahlungsrhythmus: gut ein Jahr (Jahresprämie, Jahresrechnung)


def vertragsart(name, bereich=None, unter=None, rolle=None, felder=()):
    """'dauer' | 'einmalig' | 'angebot' | 'bedingungen' für einen Vertrag, aus Name, Lebensbereich, Rolle und Feldern."""
    name = name or ""
    if _ANGEBOT.search(name):
        return "angebot"
    if _BEDINGUNGEN.search(name):
        return "bedingungen"
    if unter == "Wohnungssuche" and not _DAUER.search(name):
        return "angebot"                             # Bewerbungen und Suchen; bezahlte Such-Abos bleiben Dauerverträge
    if ((bereich, unter) == ("Mobilität", "Fahrzeuge") and re.search(r"miet", name, re.I)) or \
            (_MIETWAGEN.search(name) and not re.search(r"leasing|\babo\b", name, re.I)):
        return "einmalig"                            # Mietwagen; Auto-Abos und Leasing laufen
    if _KURZZEIT.search(name):
        return "einmalig"
    if _DAUER_STARK.search(name) and not _BUCHUNG.search(name):
        return "dauer"                               # Reiseversicherung, Halbtax-Abo, Mitgliedschaft auch im Reise- oder Verkehrsbereich
    if (bereich, unter) in _EINMALIG_BEREICH or set(felder or ()) & _REISE_FELDER:
        return "einmalig"
    if rolle in ("Reise", "Buchung", "Kaufvertrag", "Bestellung", "Auftrag", "Ticket", "Kongressanmeldung"):
        return "einmalig"
    if _DAUER.search(name):
        return "dauer"
    if _EINMALIG.search(name):
        return "einmalig"
    if bereich in _DAUER_GANZ or (bereich, unter) in _DAUER_BEREICH:
        return "dauer"
    return "einmalig" if rolle and re.search(r"kauf|bestell|auftrag|buchung|reise|ticket|anmeldung", rolle, re.I) else "dauer"


def _daten(text):
    """Alle Datumsangaben (TT.MM.JJJJ oder JJJJ-MM-TT) in einem Text."""
    out = []
    for m in _DATUM.finditer(str(text or "")):
        try:
            out.append(datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m.group(1)
                       else datetime.date(int(m.group(4)), int(m.group(5)), int(m.group(6))))
        except ValueError:
            pass
    for m in _MONAT_JAHR.finditer(str(text or "")):           # «ca. Januar 2029» → Monatsende
        monat = _MONATE.get(m.group(1).lower().replace("maerz", "märz"))
        out.append(_tag(f"{m.group(2)}-{monat:02d}", ende=True))
    return [d for d in out if d]


def _wert(v):
    return v.get("wert", "") if isinstance(v, dict) else v


def _laufzeit_ende(a):
    """Spätestes Datum aus Feldern wie Laufzeit, Gültigkeit, Periode (Ende der belegten Versicherungs- oder Abo-Periode)."""
    return max((d for k, v in (a or {}).items() if _LAUFZEIT_FELD.search(k) for d in _daten(_wert(v))), default=None)


_PREIS_FELD = re.compile(r"preis|prämie|praemie|beitrag|betrag|rate|kosten|gebühr|gebuehr|miete|mietzins|zahlung|abrechnung|tarif|abo", re.I)


def _fenster(a):
    """Wie lange ohne Beleg ein Dauervertrag noch als laufend gilt, nach dem Zahlungsrhythmus in Preis- und Zahlungsfeldern
    (Tage; der kürzeste genannte Rhythmus gilt, «jährliche Kilometerleistung» in anderen Feldern zählt nicht)."""
    rhythmen = [tage for k, v in (a or {}).items() if _PREIS_FELD.search(k)
                for tage, muster in _ZYKLUS if muster.search(f"{k} {_wert(v)}")]
    return _FENSTER[min(rhythmen)] if rhythmen else FENSTER_STANDARD


def tabelle(db):
    db.execute("""CREATE TABLE IF NOT EXISTS g_zeit(entity_id INTEGER PRIMARY KEY, status TEXT NOT NULL, von TEXT, bis TEXT,
        grund TEXT, quelle TEXT, am TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS g_zeit_korrektur(entity_id INTEGER PRIMARY KEY, status TEXT NOT NULL, von TEXT, bis TEXT,
        notiz TEXT, am TEXT)""")
    if "art" not in {r[1] for r in db.execute("PRAGMA table_info(g_zeit)")}:
        db.execute("ALTER TABLE g_zeit ADD COLUMN art TEXT")          # Vertragsart (nur bei Verträgen)
    # Noras Ergänzungen zum Lebenslauf: Zeiträume, die keine Beziehung im Graph tragen (z.B. Elternhaus vor dem Studium)
    db.execute("""CREATE TABLE IF NOT EXISTS g_lebenslauf_ergaenzung(id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL, art TEXT NOT NULL,
        entity_id INTEGER, name TEXT NOT NULL, von TEXT, bis TEXT, notiz TEXT, am TEXT)""")


def lebenslauf_ergaenzen(db, person_id, art, name, von=None, bis=None, entity_id=None, notiz=None):
    """Einen Zeitraum im Lebenslauf ergänzen (art: arbeit | wohnen | ausbildung; bis None = läuft). Liefert die neue id."""
    if art not in LEBENSLAUF:
        raise ValueError("unbekannte Art")
    tabelle(db)
    cur = db.execute("""INSERT INTO g_lebenslauf_ergaenzung(person_id, art, entity_id, name, von, bis, notiz, am)
                        VALUES(?,?,?,?,?,?,?,date('now'))""", (person_id, art, entity_id, name, _kurz(von), _kurz(bis), (notiz or "")[:300] or None))
    db.commit()
    return cur.lastrowid


def zuordnung(db):
    """{entity_id: {"status", "von", "bis", "grund", "art"}}; art = Vertragsart bei Verträgen. Nur lesend (auch für den Leitstand)."""
    for sql in ("SELECT entity_id, status, von, bis, grund, art FROM g_zeit", "SELECT entity_id, status, von, bis, grund, NULL FROM g_zeit"):
        try:
            return {e: {"status": s, "von": v, "bis": b, "grund": g or "", "art": a} for e, s, v, b, g, a in db.execute(sql)}
        except sqlite3.OperationalError:
            continue
    return {}


# ---------------------------------------------------------------- Daten
def _tag(x, ende=False):
    """'YYYY' / 'YYYY-MM' / 'YYYY-MM-DD…' → datetime.date (Anfang bzw. Ende des Zeitraums); sonst None."""
    m = re.match(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", str(x or "").strip())
    if not m:
        return None
    j, mo, t = int(m.group(1)), m.group(2), m.group(3)
    try:
        if t:
            return datetime.date(j, int(mo), int(t))
        if mo:
            mo = int(mo)
            return (datetime.date(j + mo // 12, mo % 12 + 1, 1) - datetime.timedelta(days=1)) if ende else datetime.date(j, mo, 1)
        return datetime.date(j, 12, 31) if ende else datetime.date(j, 1, 1)
    except ValueError:
        return None


def _kurz(x):
    """Datumsangabe so genau wie belegt, höchstens Tag ('YYYY', 'YYYY-MM', 'YYYY-MM-DD')."""
    m = re.match(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", str(x or "").strip())
    return m.group(0) if m else None


def _lage(db, heute):
    import graph as G
    haupt = db.execute("SELECT id FROM g_entities WHERE name=?", (G.HAUPTPERSON,)).fetchone()
    haushalt = ([haupt[0]] if haupt else []) + [f["id"] for f in G.familie(db)]
    hh = set(haushalt)
    typ = dict(db.execute("SELECT id, typ FROM g_entities"))
    try:
        bereich = dict(db.execute("SELECT entity_id, bereich FROM g_kategorien"))
    except sqlite3.OperationalError:
        bereich = {}
    # Beziehungen zwischen Haushalt-Person und Eintrag: (person, eintrag) → Liste (typ, von, bis, belegdatum, dokumentart);
    # dazu, welche Verträge welche Objekte betreffen (für «Objekt verkauft»)
    paar, objekte = collections.defaultdict(list), collections.defaultdict(set)
    nachfolger, beginn = [], {}
    for s, t, d, von, bis, dat, dtyp, did in db.execute(f"""SELECT r.src, r.typ, r.dst, r.von, r.bis, COALESCE(NULLIF(g.datum,''), dk.date),
            g.doc_typ, r.doc_id FROM g_relations r JOIN docs dk ON dk.id=r.doc_id LEFT JOIN g_docs g ON g.doc_id=r.doc_id WHERE {G.AKTIV}"""):
        if {typ.get(s), typ.get(d)} == {"Vertrag", "Objekt"}:
            v, o = (s, d) if typ.get(s) == "Vertrag" else (d, s)
            objekte[v].add(o)
        if t == "ersetzt" and typ.get(s) == typ.get(d) == "Vertrag":
            nachfolger.append((s, d, _tag(von)))
        if t == "vertragspartner_von" and _tag(von):
            beginn[d] = max(beginn.get(d, _tag(von)), _tag(von))
        if s == d or (s in hh and d in hh):
            continue
        if s in hh and d in typ:
            paar[(s, d)].append((t, von, bis, _tag(dat), dtyp or "", did))
        elif d in hh and s in typ:
            paar[(d, s)].append((t, von, bis, _tag(dat), dtyp or "", did))
    erwaehnt = collections.defaultdict(list)
    for e, dat in db.execute("""SELECT m.entity_id, COALESCE(NULLIF(g.datum,''), d.date) FROM g_mentions m JOIN docs d ON d.id=m.doc_id
            LEFT JOIN g_docs g ON g.doc_id=m.doc_id"""):
        t = _tag(dat)
        if t and t <= heute:
            erwaehnt[e].append(t)
    attrs = {}
    for e, a in db.execute("SELECT id, attrs FROM g_entities WHERE attrs IS NOT NULL AND attrs != '{}'"):
        try:
            attrs[e] = json.loads(a)
        except ValueError:
            pass
    # Verträge: Art, datierte Dokumente mit Art und Zusammenfassung, Verkaufsdatum der Objekte
    namen = dict(db.execute("SELECT id, name FROM g_entities WHERE typ='Vertrag'"))
    try:
        unter = dict(db.execute("SELECT entity_id, unter FROM g_kategorien"))
    except sqlite3.OperationalError:
        unter = {}
    try:
        rolle = dict(db.execute("SELECT entity_id, rolle FROM g_persona"))
    except sqlite3.OperationalError:
        rolle = {}
    art = {e: vertragsart(n, bereich.get(e), unter.get(e), rolle.get(e), (attrs.get(e) or {}).keys()) for e, n in namen.items()}
    dok = collections.defaultdict(list)
    for e, dat, dtyp, zus in db.execute("""SELECT m.entity_id, COALESCE(NULLIF(g.datum,''), d.date), g.doc_typ, g.zusammenfassung
            FROM g_mentions m JOIN g_entities x ON x.id=m.entity_id AND x.typ='Vertrag' JOIN docs d ON d.id=m.doc_id
            LEFT JOIN g_docs g ON g.doc_id=m.doc_id"""):
        t = _tag(dat)
        if t and t <= heute:
            dok[e].append((t, dtyp or "", zus or ""))
    verkauf, mietvertraege = {}, collections.defaultdict(set)
    for v, os_ in objekte.items():
        if art.get(v) == "einmalig" and re.search(r"verkauf", namen.get(v, ""), re.I) and dok.get(v):
            d = min(t for t, _, _ in dok[v])
            for o in os_:
                verkauf[o] = min(verkauf.get(o, d), d)
        if _WOHNUNGSMIETE.search(namen.get(v, "")) and not _KEINE_WOHNUNGSMIETE.search(namen.get(v, "")):
            for o in os_:
                mietvertraege[o].add(v)
    ersetzt = collections.defaultdict(list)
    for neu, alt, ab in nachfolger:              # «neu ersetzt alt» gilt nur für abgeschlossene Verträge und in der richtigen Reihenfolge
        erste = {v: min((t for t, _, _ in dok.get(v, ())), default=None) for v in (neu, alt)}
        ab = ab or beginn.get(neu) or erste[neu]
        if ab and art.get(neu) == "dauer" and erste[neu] and erste[alt] and erste[neu] >= erste[alt]:
            ersetzt[alt].append(ab)
    vt = {"ersetzt": ersetzt, "art": art, "dok": dok, "objekte": objekte, "verkauf": verkauf, "mietvertraege": mietvertraege}
    return haushalt, typ, bereich, paar, erwaehnt, attrs, vt


def _beginn(zeilen, heute):
    """Frühester Beginn, den mindestens zwei Dokumente im selben Monat nennen (davon der genaueste, dann häufigste Wert), sonst
    None. Ein einzelnes Datum, das nicht den Einzug meint (Datum der Vertrags-E-Mail), zählt so nicht."""
    je_monat = collections.defaultdict(list)
    for z in zeilen:
        t = _tag(z[1])
        if t and t <= heute:
            je_monat[t.isoformat()[:7]].append((z[5] if len(z) > 5 else None, _kurz(z[1])))
    for monat in sorted(je_monat):
        l = je_monat[monat]
        if len({d for d, _ in l if d is not None}) >= 2:
            werte = collections.Counter(k for _, k in l)
            return max(werte, key=lambda k: (len(k), werte[k]))
    return None


def _kern(zeilen, art):
    """Zeilen, deren Dokument etwas über Beginn und Ende sagt (wohnen: ohne Abrechnungen und Zahlungsbelege; arbeit: nur
    Unterlagen über das Arbeitsverhältnis, sonst alle)."""
    dt = lambda z: z[4] if len(z) > 4 else ""
    if art == "wohnen":
        return [z for z in zeilen if not _PERIODE.search(dt(z))]
    if art == "arbeit":
        return [z for z in zeilen if _ARBEIT_KERN.search(dt(z)) and not _ARBEIT_NICHT.search(dt(z))] or zeilen
    return zeilen


def _verlauf(zeilen, heute, wohnen=False, art=None):
    """Zeitlicher Stand einer Beziehung aus ihren Zeilen (typ, von, bis, belegdatum[, dokumentart, dokument]):
    (läuft?, von, bis, letzter Beleg, Begründung). Für Wohnungen (wohnen=True oder art="wohnen") und Arbeitgeber (art="arbeit"):
    Beginn, den zwei Dokumente bestätigen (_beginn), und das Ende aus der jüngsten Aussage – eine Kündigung, Abnahme oder
    Mietschuldenfreiheit nach einem befristeten Vertrag gilt, nicht dessen längere Laufzeit; dafür zählen nur die Unterlagen aus
    _kern (keine Abrechnungsperioden, Lebensläufe oder Angebote)."""
    art = art or ("wohnen" if wohnen else None)
    wohnen = bool(art)
    frisch = heute - datetime.timedelta(days=FRISCH_TAGE)
    kern = _kern(zeilen, art)
    vons = [(_tag(z[1]), _kurz(z[1])) for z in kern if _tag(z[1]) and _tag(z[1]) <= heute]     # Beginn in der Zukunft: Tippfehler
    bisse = [(_tag(z[2], ende=True), _kurz(z[2])) for z in kern if _tag(z[2], ende=True)]
    belege = [z[3] for z in zeilen if z[3] and z[3] <= heute]
    letzte = max(belege, default=None)
    von = (_beginn(kern, heute) if wohnen else None) or (min(vons)[1] if vons else (min(belege).isoformat()[:7] if belege else None))
    bis_tag, bis = max(bisse) if bisse else (None, None)
    if wohnen and bisse:
        kandidaten = [z for z in kern if _tag(z[2], ende=True)]
        if art == "arbeit":      # ausdrückliches Ende (Zeugnis, Aufhebung, Austritt, Abmeldung) vor Lohn- und Vertragszeiträumen
            kandidaten = [z for z in kandidaten if _ARBEIT_ENDE.search(z[4]) and not re.search(r"zwischen", z[4], re.I)] or kandidaten
        juengste = max(kandidaten, key=lambda z: (z[3] or datetime.date.min, _tag(z[2], ende=True)))
        bis = _kurz(juengste[2])
        genauer = collections.Counter(k for k in (_kurz(z[2]) for z in kandidaten) if k.startswith(bis) and len(k) > len(bis))
        bis = genauer.most_common(1)[0][0] if genauer else bis
        bis_tag = _tag(bis, ende=True)
    nach_ende = bis_tag + datetime.timedelta(days=30) if bis_tag else None     # Nachläufer kurz nach dem Ende zählen nicht dagegen
    offen_frisch = sum(1 for z in zeilen if not _tag(z[2], ende=True) and z[3] and z[3] >= frisch and (not nach_ende or z[3] > nach_ende))
    ende_frisch = sum(1 for z in zeilen if _tag(z[2], ende=True) and z[3] and z[3] >= frisch)
    neuer_start = bis_tag and any(t > bis_tag for t, _ in vons)
    if bis_tag and bis_tag >= heute:
        return True, von, bis, letzte, "läuft laut Dokument bis " + bis
    if bis_tag and not neuer_start:
        if offen_frisch >= max(FRISCH_MIN, FRISCH_FAKTOR * ende_frisch):
            return True, von, None, letzte, "laufend belegt (zuletzt " + letzte.isoformat()[:7] + ")"
        return False, von, bis, letzte, "Ende laut Dokument " + bis
    if letzte and letzte >= heute - datetime.timedelta(days=LAUFEND_TAGE):
        return True, von, None, letzte, "zuletzt belegt " + letzte.isoformat()[:7]
    return False, von, (letzte.isoformat()[:7] if letzte else None), letzte, ("letzter Beleg " + letzte.isoformat()[:4]) if letzte else "ohne Datum"


def _endsignal(a):
    """Ausdrückliches Ende in den Eigenschaften: (True, Datum oder None, Feldname) oder (False, None, None). Rechte, Möglichkeiten
    und Verneinungen («Kündigungsrecht», «ungekündigt», «Austritt verhandelbar») zählen nicht; ein Ende braucht einen Wert, der
    damit beginnt («gekündigt»), oder ein Datum («gekündigt per 31.03.2026», «Austritt: 2025-06-30»)."""
    for k, v in (a or {}).items():
        wert = str(v.get("wert", "") if isinstance(v, dict) else v)
        if _NUR_RECHT.search(k) or _NUR_RECHT.search(wert):
            continue
        datum = re.search(r"\d{4}-\d{2}(?:-\d{2})?|\d{1,2}\.\d{1,2}\.\d{4}", wert)
        if _ENDE_START.search(wert) or (datum and ENDE.search(f"{k} {wert}")):
            d = datum.group(0) if datum else (v.get("datum") if isinstance(v, dict) else None)
            if datum and "." in d:
                t, m, j = d.split(".")
                d = f"{j}-{int(m):02d}-{int(t):02d}"
            return True, _kurz(d), k
    return False, None, None


def _vertrag(e, paare, erwaehnt, attrs, heute, vt, bereich):
    """(status, von, bis, grund) für einen Vertrag: erst die Art, dann Kündigung, Verkauf, Ende, Laufzeit und Belege."""
    tage = lambda n: datetime.timedelta(days=n)
    art = vt["art"].get(e, "dauer")
    erw = erwaehnt.get(e, [])
    von_dok = min(erw).isoformat()[:7] if erw else None
    letzte = max(erw, default=None)
    a = attrs.get(e) or {}
    if art == "bedingungen":
        return "unklar", von_dok, None, "Vertragsbedingungen, kein eigener Vertrag"
    if art == "angebot":
        if letzte and letzte >= heute - tage(90):
            return "aktuell", von_dok, None, "Angebot oder Antrag, offen"
        return "ehemalig", von_dok, letzte.isoformat()[:7] if letzte else None, "Angebot oder Antrag, nicht abgeschlossen oder erledigt"
    if art == "einmalig":
        termine = list(erw) + [d for v in a.values() for d in _daten(_wert(v)) if heute - tage(3650) <= d <= heute + tage(730)]
        termine += [_tag(z[2], ende=True) for zs in paare for z in zs if _tag(z[2], ende=True)]
        ende = max(termine, default=None)
        if ende and ende >= heute - tage(14):
            return "aktuell", von_dok, ende.isoformat(), "einmalig (Buchung, Kauf, Auftrag), Termin " + ende.isoformat()
        return "ehemalig", von_dok, ende.isoformat()[:7] if ende else None, "einmalig (Buchung, Kauf, Auftrag), erledigt"
    # Dauervertrag
    dok = vt["dok"].get(e, [])
    prim = [[z for z in zs if not _SEKUNDAER.search(z[4] if len(z) > 4 else "")] for zs in paare]
    verlaeufe = [_verlauf([z for z in zs if z[0] not in SCHWACH] or zs, heute) for zs in prim if zs]
    von = min((v[1] for v in verlaeufe if v[1]), key=lambda x: _tag(x) or datetime.date.max, default=von_dok)
    vorwaerts = lambda ab: any(t > ab and _VORWAERTS.search(dt) and not (_NACHLAUF.search(dt) or _KEIN_BELEG.search(dt)) for t, dt, _ in dok)

    def weiter(ab):
        """Läuft der Vertrag nach dem Ende `ab` weiter oder wieder (Kündigung zurückgezogen, Teilkündigung, neu abgeschlossen)?
        Ja bei Rechnungen/Policen danach, oder bei mindestens zwei späteren Schreiben, die keine Nachläufer sind."""
        if vorwaerts(ab + tage(31)):
            return True
        spaeter = [t for t, dt, z in dok if t > ab + tage(90) and not (_KUENDIGUNG.search(dt) or _SEKUNDAER.search(dt) or
                   _NACHLAUF.search(dt) or _NACHLAUF_TEXT.search(f"{dt} {z}") or _KEIN_BELEG.search(dt))]
        return len(spaeter) >= 2
    # 1. Kündigung oder ausdrückliches Ende – außer es kamen danach weiter Rechnungen oder Policen (Teilkündigung, zurückgezogen)
    kdoks = [(t, z) for t, dt, z in dok if _KUENDIGUNG.search(dt)]
    krel = [z[3] for zs in paare for z in zs if z[0] == "kuendigt" and z[3]]
    ende_attr, datum_attr, feld_attr = _endsignal(a)
    if kdoks or krel or ende_attr:
        k = max([t for t, _ in kdoks] + krel, default=None)
        k_enden = [d for t, z in kdoks for m in _PER.finditer(z) for d in _daten(m.group(1)) if t - tage(31) <= d <= t + tage(1100)]
        if datum_attr and _tag(datum_attr, ende=True):
            k_enden.append(_tag(datum_attr, ende=True))
        ref = max(k_enden, default=None) or k          # erst prüfen, ob nach dem gekündigten Ende noch Rechnungen/Policen kamen
        quelle = "gekündigt" if (kdoks or krel) else f"Ende laut Eigenschaft «{feld_attr}»"
        if not (ref and weiter(ref)):
            rel_enden = [_tag(z[2], ende=True) for zs in prim for z in zs
                         if k and _tag(z[2], ende=True) and k - tage(31) <= _tag(z[2], ende=True) <= k + tage(1100)]
            # Das Datum aus der Kündigung gilt; sonst das früheste belegte Ende danach (spätere Daten sind oft andere Fristen)
            ende = max(k_enden) if k_enden else min(rel_enden, default=None)
            if ende and ende > heute:
                return ("endet_bald" if ende <= heute + tage(BALD_TAGE) else "aktuell"), von, ende.isoformat(), \
                    f"{quelle}, endet {ende.isoformat()}"
            if ende:
                return "ehemalig", von, ende.isoformat(), f"{quelle}, Ende {ende.isoformat()}"
            if k and k >= heute - tage(180):
                return "endet_bald", von, None, "gekündigt " + k.isoformat()[:7]
            return "ehemalig", von, k.isoformat()[:7] if k else None, "gekündigt laut Dokument" if k else quelle
    # 2. Durch einen Nachfolgevertrag abgelöst – außer es kamen danach weiter Rechnungen oder Policen
    for ab in vt["ersetzt"].get(e, ()):
        if not vorwaerts(ab + tage(45)):
            if ab > heute:
                return ("endet_bald" if ab <= heute + tage(BALD_TAGE) else "aktuell"), von, ab.isoformat(), "Nachfolgevertrag ab " + ab.isoformat()
            return "ehemalig", von if von and _tag(von) and _tag(von) <= ab else von_dok, ab.isoformat()[:7], "durch Nachfolgevertrag ersetzt " + ab.isoformat()[:7]
    # 2b. Objekt verkauft (Fahrzeug, Wohnung): Versicherung, Garantie und Co. enden mit dem Verkauf
    for o in vt["objekte"].get(e, ()):
        d = vt["verkauf"].get(o)
        if d and d <= heute and (not von_dok or _tag(von_dok) < d) and not vorwaerts(d + tage(45)):
            return "ehemalig", von if von and _tag(von) <= d else von_dok, d.isoformat()[:7], "Objekt verkauft " + d.isoformat()[:7]
    # 3. Belegtes Ende einer Beziehung ohne spätere Rechnungen
    laufend = [v for v in verlaeufe if v[0]]
    if not laufend:
        beendet = [v for v in verlaeufe if v[4].startswith("Ende laut")]
        if beendet:
            b = max(beendet, key=lambda v: _tag(v[2], ende=True) or datetime.date.min)
            if not weiter(_tag(b[2], ende=True) or heute):
                return "ehemalig", von, b[2], b[4]
    # 4. Laufzeit mit Ende in der Zukunft: aus Beziehungen (festes Ende) oder Feldern wie Laufzeit/Gültigkeit (Periode)
    rel_enden = [_tag(v[2], ende=True) for v in laufend if v[2] and _tag(v[2], ende=True) and _tag(v[2], ende=True) >= heute]
    if rel_enden:
        bis = max(rel_enden)
        if bis <= heute + tage(BALD_TAGE):
            return "endet_bald", von, bis.isoformat(), "endet laut Dokument " + bis.isoformat()
        return "aktuell", von, bis.isoformat(), "läuft laut Dokument bis " + bis.isoformat()
    feld = _laufzeit_ende(a)
    if feld and feld >= heute:
        return "aktuell", von, None, "Periode laut Dokument bis " + feld.isoformat()
    # 5. Belege im Zahlungsrhythmus, sonst Nennungen in Unterlagen mit dem Vertragspartner
    fenster = _fenster(a)
    belege = [t for t, dt, _ in dok if _BELEG.search(dt) and not (_KEIN_BELEG.search(dt) or _SEKUNDAER.search(dt))]
    lb = max(belege, default=None)
    if lb and lb >= heute - tage(fenster):
        return "aktuell", von, None, "zuletzt belegt " + lb.isoformat()[:7]
    genannt = max((z[3] for zs in prim for z in zs if z[3] and z[3] <= heute and z[0] not in SCHWACH), default=None)
    if genannt and genannt >= heute - tage(fenster):
        return "aktuell", von, None, "laufend genannt (zuletzt " + genannt.isoformat()[:7] + ")"
    if letzte and letzte >= heute - tage(fenster):
        return "unklar", von, None, "nur erwähnt (zuletzt " + letzte.isoformat()[:7] + "), ohne Rechnung oder Police" + \
            (" seit " + lb.isoformat()[:7] if lb else "")
    if letzte and bereich.get(e) not in NIE_ALT and letzte < heute - tage(ALT_TAGE["Vertrag"]):
        return "ehemalig", von, letzte.isoformat()[:7], "letzter Beleg " + letzte.isoformat()[:4]
    if not letzte:
        return "unklar", None, None, "ohne datierte Belege"
    return "unklar", von, None, "letzter Beleg " + (lb or letzte).isoformat()[:7]


def _urteil(e, typ, bereich, paare, erwaehnt, attrs, heute, vt=None):
    """(status, von, bis, grund) für einen Eintrag."""
    t = typ.get(e)
    if t == "Vertrag" and vt is not None:
        return _vertrag(e, paare, erwaehnt, attrs, heute, vt, bereich)
    wohnung = t == "Objekt" and bereich.get(e) == "Wohnen"
    r = _eintrag(e, t, bereich, paare, erwaehnt, attrs, heute, wohnung)
    return _mietende(e, r, paare, vt, heute) if wohnung and vt else r


def _mietende(e, r, paare, vt, heute):
    """Eine Wohnung endet mit ihrem gekündigten Mietvertrag (oder Noras Korrektur dazu), wenn kein anderer Mietvertrag für sie
    läuft und danach niemand aus dem Haushalt dort neu eingezogen ist. Gilt nur, wo die Beziehungen kein eigenes Ende kennen."""
    if r[0] not in ("aktuell", "unklar") or r[2]:
        return r
    enden = []
    for v in vt.get("mietvertraege", {}).get(e, ()):
        z = vt.get("vertrag_zeile", {}).get(v)
        if not z:
            continue
        if z[0] == "aktuell":
            return r
        if z[0] in ("ehemalig", "endet_bald") and _tag(z[2], ende=True) and (z[3].startswith("gekündigt") or z[4] == "hand"):
            enden.append(_tag(z[2], ende=True))
    if not enden:
        return r
    ende = max(enden)
    if any(_tag(z[1]) and ende < _tag(z[1]) <= heute for zs in paare for z in zs):
        return r
    grund = f"Mietvertrag beendet, Ende {ende.isoformat()}"
    if ende > heute:
        return ("endet_bald" if ende <= heute + datetime.timedelta(days=BALD_TAGE) else "aktuell"), r[1], ende.isoformat(), grund
    return "ehemalig", r[1], ende.isoformat(), grund


def _eintrag(e, t, bereich, paare, erwaehnt, attrs, heute, wohnung=False):
    """(status, von, bis, grund) für einen Eintrag, der kein Vertrag ist (Regeln im Kopf der Datei)."""
    verlaeufe = [_verlauf([z for z in zeilen if z[0] not in SCHWACH] or zeilen, heute, wohnung) for zeilen in paare]
    belege = erwaehnt.get(e, [])
    von_dok = min(belege).isoformat()[:7] if belege else None
    kuendigung = [z for zeilen in paare for z in zeilen if z[0] == "kuendigt"]
    if any(v[0] for v in verlaeufe):
        laufend = [v for v in verlaeufe if v[0]]
        von = min((v[1] for v in laufend if v[1]), default=von_dok)
        enden = [_tag(v[2], ende=True) for v in laufend]
        if all(enden):                           # alles Laufende hat ein belegtes Ende in der Zukunft
            bis = max(laufend, key=lambda v: _tag(v[2], ende=True))[2]
            if max(enden) <= heute + datetime.timedelta(days=BALD_TAGE):
                return "endet_bald", von, bis, "endet laut Dokument " + bis
            return "aktuell", von, bis, "läuft laut Dokument bis " + bis
        frisch = [z[3] for z in kuendigung if z[3] and z[3] >= heute - datetime.timedelta(days=180)]
        if frisch:
            return "endet_bald", von, None, "gekündigt " + max(frisch).isoformat()[:7]
        return "aktuell", von, None, laufend[0][4]
    von_rel = min((v[1] for v in verlaeufe if v[1]), key=lambda x: _tag(x) or datetime.date.max, default=von_dok)
    beendet = [v for v in verlaeufe if v[4].startswith("Ende laut")]
    if beendet:                                  # belegtes Ende der Beziehung zum Haushalt: am genauesten
        bis = max(beendet, key=lambda v: _tag(v[2], ende=True) or datetime.date.min)
        return "ehemalig", von_rel, bis[2], bis[4]
    ende, datum, _ = _endsignal(attrs.get(e))
    if kuendigung or ende:
        k_bis = [z[2] for z in kuendigung if _tag(z[2], ende=True)]       # gekündigt zum … (sonst das Datum der Kündigung)
        d = datum or (max(k_bis, key=lambda x: _tag(x, ende=True)) if k_bis else
                      (max(z[3] for z in kuendigung if z[3]).isoformat() if any(z[3] for z in kuendigung) else None))
        return "ehemalig", von_rel, _kurz(d), "gekündigt laut Dokument" if kuendigung else "Ende laut Eigenschaften"
    if not belege:
        return "unklar", None, None, "ohne datierte Belege"
    letzte = max(belege)
    if t in AKTIV_TAGE and letzte >= heute - datetime.timedelta(days=AKTIV_TAGE[t]):
        return "aktuell", von_dok, None, "zuletzt belegt " + letzte.isoformat()[:7]
    if t in ALT_TAGE and bereich.get(e) not in NIE_ALT and letzte < heute - datetime.timedelta(days=ALT_TAGE[t]):
        return "ehemalig", von_dok, letzte.isoformat()[:7], "letzter Beleg " + letzte.isoformat()[:4]
    return "unklar", von_dok, None, "letzter Beleg " + letzte.isoformat()[:4]


# ---------------------------------------------------------------- Schreiben
def ableiten(db, heute=None):
    """Regeln für alle Einträge; schreibt nur geänderte Zeilen. Liefert ihre Zahl."""
    tabelle(db)
    heute = heute or datetime.date.today()
    haushalt, typ, bereich, paar, erwaehnt, attrs, vt = _lage(db, heute)
    hh = set(haushalt)
    je_eintrag = collections.defaultdict(list)
    for (p, e), zeilen in paar.items():
        je_eintrag[e].append(zeilen)
    alt = {e: (s, v, b, g, q, a) for e, s, v, b, g, q, a in db.execute("SELECT entity_id, status, von, bis, grund, quelle, art FROM g_zeit")}
    korrektur = {e: (s, v, b, n) for e, s, v, b, n in db.execute("SELECT entity_id, status, von, bis, notiz FROM g_zeit_korrektur")}

    def bewerten(e):
        if e in korrektur:                       # Noras Angabe geht vor; fehlende Daten ergänzt die Regel
            s, v, b, n = korrektur[e]
            r = _urteil(e, typ, bereich, je_eintrag.get(e, []), erwaehnt, attrs, heute, vt)
            return (s, v or r[1], b if b or s not in ("ehemalig", "endet_bald") else r[2], "von Hand korrigiert" + (f": {n}" if n else ""),
                    "hand", vt["art"].get(e))
        return (*_urteil(e, typ, bereich, je_eintrag.get(e, []), erwaehnt, attrs, heute, vt), "regel", vt["art"].get(e))
    # Verträge zuerst: eine Wohnung endet mit ihrem gekündigten Mietvertrag (_mietende)
    vt["vertrag_zeile"] = {e: bewerten(e) for e in typ if typ[e] == "Vertrag" and e not in hh}
    neu = []
    for e in typ:
        if e in hh:
            continue
        zeile = vt["vertrag_zeile"].get(e) or bewerten(e)
        if alt.get(e) != zeile:
            neu.append((e, *zeile))
    db.executemany("INSERT OR REPLACE INTO g_zeit(entity_id, status, von, bis, grund, quelle, am, art) VALUES(?,?,?,?,?,?,date('now'),?)", neu)
    db.executemany("DELETE FROM g_zeit WHERE entity_id=?", [(e,) for e in alt if e not in typ or e in hh])
    db.commit()
    return len(neu)


STATUS = ("aktuell", "endet_bald", "ehemalig", "unklar")


def korrigieren(db, eid, status=None, von=None, bis=None, notiz=None):
    """Noras Korrektur für einen Eintrag speichern (status None = Korrektur entfernen, die Regel gilt wieder) und g_zeit
    sofort neu ableiten. Liefert die neue Zeile aus zuordnung()."""
    tabelle(db)
    if status is None:
        db.execute("DELETE FROM g_zeit_korrektur WHERE entity_id=?", (eid,))
    else:
        if status not in STATUS:
            raise ValueError("unbekannter Status")
        db.execute("INSERT OR REPLACE INTO g_zeit_korrektur(entity_id, status, von, bis, notiz, am) VALUES(?,?,?,?,?,date('now'))",
                   (eid, status, _kurz(von), _kurz(bis), (notiz or "").strip()[:200] or None))
    db.commit()
    ableiten(db)
    return zuordnung(db).get(eid)


def einordnen(db, neu=False, parallel=4, modell="haiku", ausgabe=print):
    """Wie ableiten (die Regeln reichen; Parameter für die gemeinsame Schnittstelle der Graph-Module). neu=True schreibt alles neu."""
    tabelle(db)
    if neu:
        db.execute("DELETE FROM g_zeit")
        db.commit()
    n = ableiten(db)
    ausgabe(f"Zeit: {n} Einträge neu bewertet")
    return n


# ---------------------------------------------------------------- Lebenslauf
def _begrenzen(laeuft, von, bis, grund, zt, korrigiert, heute):
    """Die Zeit einer Person in einer Wohnung (bei einem Arbeitgeber …) liegt in der Zeit des Eintrags selbst (g_zeit, mit Noras
    Korrekturen): kein Beginn davor, kein Ende danach. Endet der Eintrag, endet auch ihre Zeit dort; ist ihr eigenes Ende nur der
    letzte Beleg, gilt sein belegtes Ende. Hat Nora den Eintrag als laufend korrigiert, läuft auch ihre Zeit."""
    if not zt:
        return laeuft, von, bis
    if _tag(zt.get("von")) and (not _tag(von) or _tag(von) < _tag(zt["von"])):
        von = zt["von"]
    ende = _tag(zt.get("bis"), ende=True)
    if zt["status"] == "ehemalig":
        if ende and (laeuft or not _tag(bis, ende=True) or _tag(bis, ende=True) > ende or grund.startswith("letzter Beleg")):
            bis = zt["bis"]
        laeuft = False
    elif korrigiert and zt["status"] in ("aktuell", "endet_bald") and not laeuft:
        laeuft, bis = True, None
    return laeuft, von, bis


def _meldungen(db):
    """{(person, wohnung): [(beginn, nebenwohnsitz?)]} aus amtlichen Meldungen (Melde-, Wohnsitz-, Wegzugsbestätigung,
    Einzugsanzeige, Anmeldung beim Einwohneramt, Wohnungsgeberbestätigung); E-Mails darüber zählen nicht. Eine Meldung beim
    Mietvertrag gilt für dessen Wohnung."""
    import graph as G
    typ = dict(db.execute("SELECT id, typ FROM g_entities"))
    namen = dict(db.execute("SELECT id, name FROM g_entities WHERE typ='Vertrag'"))
    miete = collections.defaultdict(set)
    for s, d in db.execute(f"SELECT r.src, r.dst FROM g_relations r WHERE {G.AKTIV}"):
        if {typ.get(s), typ.get(d)} == {"Vertrag", "Objekt"}:
            v, o = (s, d) if typ.get(s) == "Vertrag" else (d, s)
            if _WOHNUNGSMIETE.search(namen.get(v, "")) and not _KEINE_WOHNUNGSMIETE.search(namen.get(v, "")):
                miete[v].add(o)
    out = collections.defaultdict(list)
    for s, d, von, dtyp, pfad in db.execute(f"""SELECT r.src, r.dst, r.von, g.doc_typ, dk.path FROM g_relations r
            JOIN docs dk ON dk.id=r.doc_id LEFT JOIN g_docs g ON g.doc_id=r.doc_id WHERE r.typ IN ('wohnt_in', 'mietet') AND {G.AKTIV}"""):
        text = f"{dtyp or ''} {os.path.basename(pfad or '')}"
        if not _MELDUNG.search(text) or re.match(r"\s*e-?mail", dtyp or "", re.I):
            continue
        neben = bool(_NEBENWOHNSITZ.search(f"{text} {pfad}"))
        for o in ([d] if typ.get(d) == "Objekt" else miete.get(d, ())):
            out[(s, o)].append((_tag(von), neben))
    return out


def _wohnsitze(db, person_id, wohnen, heute):
    """Wohnen einer Person bereinigen: (1) Ist in einer Wohnung nur eine andere Haushalt-Person amtlich gemeldet und die Person
    selbst zur selben Zeit anderswo, hat sie dort nur mitunterschrieben (Wochenaufenthalt oder Wohnung eines Familienmitglieds) –
    die Wohnung fällt weg. (2) Eine amtliche Anmeldung in einer anderen Wohnung beendet die vorherige spätestens am Vortag
    (außer bei Wochenaufenthalt und Nebenwohnsitz)."""
    import graph as G
    if not wohnen:
        return wohnen
    meld = _meldungen(db)
    hp = db.execute("SELECT id FROM g_entities WHERE name=?", (G.HAUPTPERSON,)).fetchone()
    haushalt = ([hp[0]] if hp else []) + [f["id"] for f in G.familie(db)]
    gemeldet = lambda p, x: [m for o in x["_ids"] for m in meld.get((p, o), ())]

    def spanne(x):
        a = _tag(x["von"]) or datetime.date.min
        return a, heute if x["aktuell"] else max(a, _tag(x["bis"], ende=True) or a)
    weg = set()
    for i, x in enumerate(wohnen):
        if gemeldet(person_id, x) or not any(gemeldet(q, x) for q in haushalt if q != person_id):
            continue
        a, b = spanne(x)
        for y in wohnen:
            if y is not x and gemeldet(person_id, y):
                c, d = spanne(y)
                if (min(b, d) - max(a, c)).days > 0.5 * max((b - a).days, 1):
                    weg.add(i)
                    break
    wohnen = [x for i, x in enumerate(wohnen) if i not in weg]
    anmeldungen = []                                 # (erste Anmeldung als Hauptwohnsitz, Wohnung)
    for y in wohnen:
        t = [beginn for beginn, neben in gemeldet(person_id, y) if beginn and not neben]
        if t:
            anmeldungen.append((min(t), y))
    for x in wohnen:
        eigene = gemeldet(person_id, x)
        a = _tag(x["von"])
        if not a or (eigene and all(neben for _, neben in eigene)):
            continue
        naechste = min((t for t, y in anmeldungen if y is not x and t > a), default=None)
        if naechste and (x["aktuell"] or (_tag(x["bis"], ende=True) or datetime.date.max) >= naechste):
            x["aktuell"], x["bis"] = False, (naechste - datetime.timedelta(days=1)).isoformat()
    return wohnen


def lebenslauf(db, person_id, heute=None):
    """[{"art": "arbeit"|"wohnen"|"ausbildung", "id", "name", "von", "bis", "aktuell"}] nach von sortiert. Gesellschaften einer
    Firmengruppe (gruppen.py) bilden eine Zeile; Einträge mit nur zufälligen Belegen bleiben weg (mind. 5 Belege, oder 2 mit
    belegtem Beginn), Wohnungen aus der Wohnungssuche ebenso. Die Zeit der Person liegt in der Zeit des Eintrags selbst
    (_begrenzen: g_zeit samt Noras Korrekturen; bei Wohnungen immer, sonst nur bei Korrekturen). Wohnungen zusätzlich: Einzug und
    Auszug wie in _verlauf(wohnen=True), mitunterschriebene Wohnungen anderer fallen weg, eine Anmeldung anderswo beendet die
    vorherige Wohnung (_wohnsitze)."""
    import graph as G
    heute = heute or datetime.date.today()
    typen = {t: art for art, ts in LEBENSLAUF.items() for t in ts}
    try:
        gruppe = dict(db.execute("SELECT entity_id, gruppe FROM g_gruppen"))
    except sqlite3.OperationalError:
        gruppe = {}
    try:
        kat = {e: (b, u) for e, b, u in db.execute("SELECT entity_id, bereich, unter FROM g_kategorien")}
    except sqlite3.OperationalError:
        kat = {}
    bereich, unter = {e: b for e, (b, u) in kat.items()}, {e: u for e, (b, u) in kat.items()}
    namen = dict(db.execute("SELECT id, name FROM g_entities"))
    typ = dict(db.execute("SELECT id, typ FROM g_entities"))
    zeilen = collections.defaultdict(list)          # (art, schlüssel) → Zeilen
    ids = collections.defaultdict(collections.Counter)
    for t, d, von, bis, dat, dtyp, did in db.execute(f"""SELECT r.typ, r.dst, r.von, r.bis, COALESCE(NULLIF(g.datum,''), dk.date),
            g.doc_typ, r.doc_id FROM g_relations r JOIN docs dk ON dk.id=r.doc_id LEFT JOIN g_docs g ON g.doc_id=r.doc_id
            WHERE r.src=? AND r.typ IN ({','.join('?' * len(typen))}) AND {G.AKTIV}""", (person_id, *typen)):
        art = typen[t]
        if art == "wohnen" and (typ.get(d) != "Objekt" or bereich.get(d) not in ("Wohnen", "Immobilienbesitz") or unter.get(d) == "Wohnungssuche"):
            continue                                 # gemietete Fahrzeuge, Parkplätze anderer Bereiche und Wohnungssuche zählen nicht
        schluessel = gruppe.get(d) or namen.get(d, "")
        zeilen[(art, schluessel)].append((t, von, bis, _tag(dat), dtyp or "", did))
        ids[(art, schluessel)][d] += 1
    eintrag = zuordnung(db)
    try:
        korrigiert = {e for (e,) in db.execute("SELECT entity_id FROM g_zeit_korrektur")}
    except sqlite3.OperationalError:
        korrigiert = set()
    out = []
    for (art, schluessel), z in zeilen.items():
        mit_beginn = sum(1 for x in z if _tag(x[1]))
        if len(z) < 5 and not (len(z) >= 2 and mit_beginn):
            continue
        laeuft, von, bis, letzte, grund = _verlauf(z, heute, art=art if art in ("wohnen", "arbeit") else None)
        haupt = ids[(art, schluessel)].most_common(1)[0][0]
        if art == "wohnen" or haupt in korrigiert:
            laeuft, von, bis = _begrenzen(laeuft, von, bis, grund, eintrag.get(haupt), haupt in korrigiert, heute)
        out.append({"art": art, "id": haupt, "name": schluessel, "von": von, "bis": None if laeuft else bis, "aktuell": laeuft,
                    "_ids": set(ids[(art, schluessel)])})
    out = [x for x in out if x["art"] != "wohnen"] + _wohnsitze(db, person_id, [x for x in out if x["art"] == "wohnen"], heute)
    try:                                             # Noras Ergänzungen gelten so, wie sie eingetragen sind
        for art, eid, name, von, bis in db.execute("""SELECT art, entity_id, name, von, bis FROM g_lebenslauf_ergaenzung
                                                       WHERE person_id=?""", (person_id,)):
            out.append({"art": art, "id": eid or 0, "name": name, "von": von, "bis": bis, "aktuell": not bis, "_ids": set()})
    except sqlite3.OperationalError:
        pass
    for x in out:
        del x["_ids"]
    return sorted(out, key=lambda x: (x["art"], _tag(x["von"]) or datetime.date.max))


# ---------------------------------------------------------------- Zeitleiste eines Eintrags
# Jedes datierte Dokument ist ein Ereignis; seine Art kommt aus Dokumenttyp und Dateiname (erste passende Regel gilt).
EREIGNIS = [
    ("ende", re.compile(r"kündig|kuendig|austritt|abmeldung|auflösung|aufloesung|schlussabrechnung|beendigung|saldierung|löschung|loeschung|storno", re.I)),
    ("angebot", re.compile(r"offerte|angebot|antrag|bewerbung|anfrage|interessent", re.I)),
    ("anfang", re.compile(r"vertrag|police|aufnahme|eröffnung|eroeffnung|begrüss|begruess|willkommen|zusage|anmeldung|ernennung|bestellung", re.I)),
    ("aenderung", re.compile(r"nachtrag|änderung|aenderung|anpassung|verlängerung|verlaengerung|erhöhung|erhoehung|wechsel|umzug|mutation", re.I)),
    ("geld", re.compile(r"rechnung|lohn|gehalt|kontoauszug|quittung|beleg|zahlung|mahnung|gutschrift|abrechnung|bescheid|kassenbon|prämie|praemie", re.I)),
]


def _ereignisart(typ, pfad):
    for text in (typ or "", os.path.basename(pfad or "")):
        for art, muster in EREIGNIS:
            if muster.search(text):
                return art
    return "post"


def zeitleiste(db, eid, heute=None):
    """{"status", "von", "bis", "grund", "ereignisse": [{datum, art, titel, pfad, zus}], "fristen": [{datum, was, art, status}]}"""
    heute = heute or datetime.date.today()
    z = zuordnung(db).get(eid, {})
    ereignisse = []
    for pfad, datum, typ, zus in db.execute("""SELECT d.path, COALESCE(NULLIF(g.datum,''), d.date), g.doc_typ, g.zusammenfassung
            FROM g_mentions m JOIN docs d ON d.id=m.doc_id LEFT JOIN g_docs g ON g.doc_id=m.doc_id WHERE m.entity_id=?""", (eid,)):
        t = _tag(datum)
        if not t or t > heute + datetime.timedelta(days=366):
            continue
        ereignisse.append({"datum": t.isoformat(), "art": _ereignisart(typ, pfad), "titel": typ or os.path.splitext(os.path.basename(pfad))[0],
                           "pfad": pfad, "zus": (zus or "")[:240]})
    fristen = [{"datum": _tag(d).isoformat(), "was": (b or "")[:160], "art": a, "status": st}
               for a, b, d, st in db.execute("""SELECT art, beschreibung, datum, status FROM g_fristen WHERE entity_id=?
                   AND COALESCE(datum,'')!='' AND status IN ('offen','erledigt')""", (eid,)) if _tag(d)]
    return {"status": z.get("status"), "von": z.get("von"), "bis": z.get("bis"), "grund": z.get("grund", ""),
            "ereignisse": sorted(ereignisse, key=lambda x: x["datum"]), "fristen": sorted(fristen, key=lambda x: x["datum"])}


# ---------------------------------------------------------------- Zeitstrahl einer Person
SPUREN = [("Versicherungen", ("Versicherungen",), ("Vertrag", "Organisation")), ("Konten", ("Finanzen",), ("Konto",)),
          ("Fahrzeuge", ("Mobilität",), ("Objekt", "Vertrag"))]
SPUR_UNTER = {"Konten": ("Bankkonten", "Kreditkarten", "Vorsorge & Säule 3a", "Geldanlage"), "Fahrzeuge": ("Fahrzeuge", "Kauf & Leasing")}
NUR_ANGEBOT = re.compile(r"offerte|angebot|antrag|vergleich|miet", re.I)       # Angebote und Mietwagen sind keine eigene Zeitspanne


def zeitstrahl(db, person_id, heute=None):
    """{"spuren": [{"titel", "eintraege": [{id, name, von, bis, status, unter}]}], "hinweise": [str]}: Arbeit, Wohnen und
    Ausbildung aus dem Lebenslauf, dazu Versicherungen, Konten und Fahrzeuge der Person (Zugehörigkeit aus persona.py).
    Hinweise: Zeiträume ohne Krankenversicherung seit der ersten belegten."""
    heute = heute or datetime.date.today()
    spuren = []
    for art, titel in (("arbeit", "Arbeit"), ("wohnen", "Wohnen"), ("ausbildung", "Ausbildung")):
        l = [dict(x, status="aktuell" if x["aktuell"] else "ehemalig", unter="") for x in lebenslauf(db, person_id, heute) if x["art"] == art]
        if l:
            spuren.append({"titel": titel, "eintraege": l})
    try:
        persona = {e: json.loads(p or "[]") for e, p in db.execute("SELECT entity_id, personen FROM g_persona")}
    except sqlite3.OperationalError:
        persona = {}
    kat = {e: (b, u) for e, b, u in db.execute("SELECT entity_id, bereich, unter FROM g_kategorien")}
    z = zuordnung(db)
    namen = dict(db.execute("SELECT id, name FROM g_entities"))
    typ = dict(db.execute("SELECT id, typ FROM g_entities"))
    for titel, bereiche, typen in SPUREN:
        l = []
        for e, pers in persona.items():
            b, u = kat.get(e, ("", ""))
            zt = z.get(e)
            if person_id not in pers or b not in bereiche or typ.get(e) not in typen or not zt or not zt["von"] or NUR_ANGEBOT.search(namen.get(e, "")):
                continue
            if typ.get(e) == "Vertrag" and zt.get("art") not in (None, "dauer"):
                continue                             # Buchungen, Käufe, Angebote: keine Zeitspanne
            if titel in SPUR_UNTER and u not in SPUR_UNTER[titel]:
                continue
            if titel == "Versicherungen" and typ.get(e) == "Organisation" and u != "Krankenversicherung":
                continue                             # Versicherer zählen nur bei der Krankenkasse (dort fehlt oft ein Vertragseintrag)
            a, b = _tag(zt["von"]), _tag(zt["bis"], ende=True)
            if zt["status"] == "ehemalig" and (not b or (b - a).days < 31):
                continue                             # einmalige Erwähnung ohne belegten Zeitraum
            l.append({"id": e, "name": namen[e], "von": zt["von"], "bis": zt["bis"], "status": zt["status"],
                      "aktuell": zt["status"] in ("aktuell", "endet_bald"), "unter": u})
        if l:
            spuren.append({"titel": titel, "eintraege": sorted(l, key=lambda x: (x["unter"], _tag(x["von"]) or datetime.date.max))})
    # Lücken in der Krankenversicherung (Pflicht in der Schweiz): Monate ohne laufenden Vertrag seit dem ersten belegten
    hinweise, kv = [], [x for sp in spuren for x in sp["eintraege"] if x.get("unter") == "Krankenversicherung"]
    spannen = sorted((_tag(x["von"]), heute if x["aktuell"] else (_tag(x["bis"], ende=True) or _tag(x["von"], ende=True))) for x in kv if _tag(x["von"]))
    ende = None
    for a, b in spannen:
        if ende and (a - ende).days > 45:
            hinweise.append(f"Keine Krankenversicherung belegt zwischen {ende.isoformat()[:7]} und {a.isoformat()[:7]}")
        ende = max(ende, b) if ende else b
    return {"spuren": spuren, "hinweise": hinweise}


if __name__ == "__main__":
    import wissen as W
    db = W.connect()
    print(f"Fertig: {einordnen(db, neu='--neu' in sys.argv)} Einträge geschrieben.")
    if "--lebenslauf" in sys.argv:
        import graph as G
        hp = db.execute("SELECT id FROM g_entities WHERE name=?", (G.HAUPTPERSON,)).fetchone()[0]
        for x in lebenslauf(db, hp):
            print(f"  {x['art']:10} {str(x['von'] or '?'):10} – {('heute' if x['aktuell'] else str(x['bis'] or '?')):10} {x['name']}")
