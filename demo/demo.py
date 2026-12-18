#!/usr/bin/env python3
"""Demo mit erfundenen Daten: Nora Muster, ihre Dokumente, Konten und Messwerte. Zeigt alle Seiten ohne eigene Daten und ohne Modell.

    ~/.local/share/wissen/venv/bin/python demo/demo.py              # anlegen und starten: http://127.0.0.1:18787
    … demo/demo.py --neu        # vorher neu anlegen (die Daten beziehen sich auf den heutigen Tag)
    … demo/demo.py --anlegen    # nur anlegen

Alles liegt in ~/DoppelOS-Demo. Die Demo bekommt diesen Ordner als Benutzerordner (HOME), deshalb berührt sie keine eigenen Daten,
Einstellungen oder Dienste und darf neben der echten Installation laufen. Aufräumen: den Ordner löschen.
"""
import argparse, datetime, hashlib, json, os, random, shutil, signal, subprocess, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDNER = os.path.expanduser(os.environ.get("DOPPELOS_DEMO") or "~/DoppelOS-Demo")
PORT, FINANZPORT = 18787, 18000             # Abstand 787 wie bei den echten Diensten (leitstand/server.py)
FINANZ = os.path.join(REPO, "module/finanzen/dienst")      # Finanz-App des Moduls Finanzen
FINANZ_PYTHON = os.path.join(FINANZ, ".venv/bin/python")
HEUTE = datetime.date.today()
MARKE = ".doppelos-demo"                    # nur ein Ordner mit dieser Datei wird beim Neuanlegen geleert


def tag(n):
    return (HEUTE + datetime.timedelta(days=n)).isoformat()


def ch(iso):
    return ".".join(reversed(iso.split("-")))


# ---------------------------------------------------------------- Dokumente
def ent(ref, typ, name, rolle="", kennungen=(), eig=()):
    return {"ref": ref, "typ": typ, "name": name, "rolle": rolle, "kennungen": [{"art": a, "wert": w} for a, w in kennungen],
            "eigenschaften": [{"name": a, "wert": w} for a, w in eig]}


def bez(von, typ, nach, start="", ende=""):
    return {"von": von, "typ": typ, "nach": nach, "gueltig_von": start, "gueltig_bis": ende, "details": ""}


def dokumente():
    """[(Pfad, Textzeilen, Art, Datum, Zusammenfassung, Einträge, Beziehungen, Fristen)]"""
    nora, ben = ent("n", "Person", "Nora Muster", "Kundin"), ent("b", "Person", "Ben Muster", "Ehepartner")
    j = HEUTE.year
    aus = []

    def dok(ordner, datum, art, absender, zeilen, text, entitaeten, beziehungen=(), fristen=()):
        aus.append((f"{ordner}/{datum}_{art}_{absender}.pdf", [absender.replace("-", " "), "", f"Musterstadt, {ch(datum)}", "", art, "", *zeilen],
                    art, datum, text, [nora, *entitaeten], list(beziehungen), list(fristen)))

    def frist(ref, art, was, datum, betrag=None):
        return {"entitaet": ref, "art": art, "beschreibung": was, "datum": datum, "betrag": betrag}

    dok("personal/02_Family", "2019-06-14", "Eheurkunde", "Zivilstandsamt-Musterstadt", ["Nora Muster und Ben Muster", "Trauung am 14.06.2019"],
        "Eheschliessung von Nora und Ben Muster.", [ben, ent("z", "Organisation", "Zivilstandsamt Musterstadt")], [bez("n", "verheiratet_mit", "b", "2019-06-14")])
    dok("personal/03_Home", "2021-03-01", "Mietvertrag", "Seeblick-Verwaltung", ["Mieter: Nora und Ben Muster", "Objekt: Seeweg 1, 9999 Musterstadt", "Mietbeginn 01.04.2021, Miete CHF 2'150 pro Monat",
        "Kündigungsfrist drei Monate auf Ende Quartal"], "Mietvertrag für die 3½-Zimmer-Wohnung am Seeweg 1, Miete CHF 2'150.",
        [ben, ent("o", "Organisation", "Seeblick Verwaltung", "Vermieterin"), ent("v", "Vertrag", "Mietvertrag Seeweg 1", eig=[("Miete pro Monat", "CHF 2'150"), ("Kündigungsfrist", "3 Monate auf Quartalsende")]),
         ent("w", "Objekt", "Wohnung Seeweg 1")], [bez("n", "vertragspartner_von", "v", "2021-04-01"), bez("b", "vertragspartner_von", "v", "2021-04-01"), bez("v", "geschlossen_mit", "o"),
         bez("v", "betrifft", "w"), bez("n", "wohnt_in", "w", "2021-04-01"), bez("b", "wohnt_in", "w", "2021-04-01")])
    dok("personal/03_Home", tag(-40), "Rechnung", "Seeblick-Verwaltung", ["Mietzins Seeweg 1", "Betrag CHF 2'150"], "Mietzins Seeweg 1.", [ben, ent("o", "Organisation", "Seeblick Verwaltung"), ent("v", "Vertrag", "Mietvertrag Seeweg 1"), ent("w", "Objekt", "Wohnung Seeweg 1")],
        [bez("v", "geschlossen_mit", "o"), bez("n", "wohnt_in", "w", "2021-04-01"), bez("b", "wohnt_in", "w", "2021-04-01")])
    dok("career/02_Employment", "2020-08-15", "Arbeitsvertrag", "Nordlicht-Design-AG", ["Nora Muster, Produktdesignerin", "Eintritt 01.10.2020, Pensum 100 %"],
        "Arbeitsvertrag als Produktdesignerin ab 1. Oktober 2020.", [ent("a", "Organisation", "Nordlicht Design AG", "Arbeitgeberin"), ent("v", "Vertrag", "Arbeitsvertrag Nordlicht Design", eig=[("Pensum", "100 %"), ("Funktion", "Produktdesignerin")])],
        [bez("n", "arbeitet_bei", "a", "2020-10-01"), bez("n", "vertragspartner_von", "v", "2020-10-01"), bez("v", "geschlossen_mit", "a")])
    dok("career/02_Employment", tag(-20), "Lohnabrechnung", "Nordlicht-Design-AG", ["Bruttolohn 8'400.00", "Nettolohn 7'120.00"], "Lohnabrechnung mit CHF 7'120 netto.", [ent("a", "Organisation", "Nordlicht Design AG", "Arbeitgeberin")], [bez("n", "arbeitet_bei", "a", "2020-10-01")])
    dok("career/02_Employment", "2016-09-01", "Arbeitsvertrag", "Papierwerk-GmbH", ["Eintritt 01.10.2016"], "Erste Stelle als Grafikerin.", [ent("a", "Organisation", "Papierwerk GmbH", "Arbeitgeberin")], [bez("n", "arbeitet_bei", "a", "2016-10-01", "2020-09-30")])
    dok("career/02_Employment", "2020-09-30", "Arbeitszeugnis", "Papierwerk-GmbH", ["Austritt 30.09.2020"], "Arbeitszeugnis zum Austritt.", [ent("a", "Organisation", "Papierwerk GmbH", "Arbeitgeberin")], [bez("n", "arbeitet_bei", "a", "2016-10-01", "2020-09-30")])
    dok("career/05_Education", "2013-06-20", "Zulassung", "Hochschule-Musterstadt", ["Studienbeginn 01.09.2013"], "Zulassung zum Bachelorstudium.", [ent("h", "Organisation", "Hochschule Musterstadt")], [bez("n", "studiert_an", "h", "2013-09-01")])
    dok("career/05_Education", "2016-07-08", "Diplom", "Hochschule-Musterstadt", ["Bachelor in Visueller Kommunikation"], "Bachelor in Visueller Kommunikation.", [ent("h", "Organisation", "Hochschule Musterstadt")], [bez("n", "studiert_an", "h", "2013-09-01", "2016-07-08")])
    dok("personal/06_Insurance", f"{j}-01-03", "Police", "Alpenkasse", ["Grundversicherung Nora Muster", "Police 70.111.222", "Franchise CHF 2'500, Monatsprämie CHF 312.40", f"Kündbar bis 30.11.{j} auf Jahresende"],
        "Grundversicherung mit Franchise CHF 2'500, Monatsprämie CHF 312.40.", [ent("o", "Organisation", "Alpenkasse", "Krankenversicherer"), ent("v", "Vertrag", "Grundversicherung Alpenkasse", kennungen=[("Policennummer", "70.111.222")],
        eig=[("Franchise", "CHF 2'500"), ("Monatsprämie", "CHF 312.40")])], [bez("n", "vertragspartner_von", "v", f"{j}-01-01"), bez("v", "geschlossen_mit", "o"), bez("n", "versichert_bei", "o")])
    dok("personal/06_Insurance", tag(-25), "Rechnung", "Alpenkasse", ["Prämie CHF 312.40", f"Zahlbar bis {ch(tag(6))}"], "Prämienrechnung über CHF 312.40.", [ent("o", "Organisation", "Alpenkasse"), ent("v", "Vertrag", "Grundversicherung Alpenkasse", kennungen=[("Policennummer", "70.111.222")])],
        [bez("v", "geschlossen_mit", "o")], [frist("v", "zahlung", "Prämie Alpenkasse bezahlen", tag(6), "CHF 312.40")])
    dok("personal/06_Insurance", tag(-200), "Police", "Nordstern-Versicherung", ["Hausrat und Privathaftpflicht, Seeweg 1", "Police 80.333.444", "Jahresprämie CHF 268, Versicherungssumme CHF 60'000"],
        "Hausrat und Haftpflicht, Versicherungssumme CHF 60'000.", [ent("o", "Organisation", "Nordstern Versicherung", "Versicherer"), ent("v", "Vertrag", "Hausrat und Haftpflicht Nordstern", kennungen=[("Policennummer", "80.333.444")], eig=[("Jahresprämie", "CHF 268"), ("Versicherungssumme", "CHF 60'000")])],
        [bez("n", "vertragspartner_von", "v", tag(-200)), bez("v", "geschlossen_mit", "o")], [frist("v", "frist", "Hausratsumme nach Möbelkauf prüfen", tag(24))])
    dok("personal/05_Taxes", tag(-35), "Schreiben", "Steueramt-Musterstadt", [f"Steuererklärung {j - 1}", "Bitte reichen Sie den Lohnausweis nach.", f"Frist {ch(tag(12))}"], "Das Steueramt verlangt den Lohnausweis.",
        [ent("o", "Organisation", "Steueramt Musterstadt"), ent("v", "Verfahren", f"Steuererklärung {j - 1}")], [bez("o", "bearbeitet", "v"), bez("v", "betrifft", "n")], [frist("v", "frist", "Lohnausweis beim Steueramt nachreichen", tag(12))])
    dok("personal/04_Finance", tag(-60), "Kontoauszug", "Muster-Kantonalbank", ["Privatkonto, IBAN CH93 0076 2011 6238 5295 7"], "Auszug des Privatkontos.", [ent("o", "Organisation", "Muster Kantonalbank", "Bank"), ent("k", "Konto", "Privatkonto Muster Kantonalbank", kennungen=[("IBAN", "CH93 0076 2011 6238 5295 7")])],
        [bez("n", "inhaber_von", "k"), bez("k", "gefuehrt_bei", "o")])
    dok("personal/07_Pension", tag(-90), "Bestätigung", "Weitblick-Vorsorge", ["Säule 3a, Strategie ausgewogen"], "Einzahlung in die Säule 3a.", [ent("o", "Organisation", "Weitblick Vorsorge"), ent("k", "Konto", "Säule 3a Weitblick", eig=[("Strategie", "ausgewogen")])], [bez("n", "inhaber_von", "k"), bez("k", "gefuehrt_bei", "o")],
        [frist("k", "todo", "Einzahlung Säule 3a für dieses Jahr prüfen", f"{j}-12-20" if tag(0) < f"{j}-12-20" else f"{j + 1}-12-20")])
    dok("personal/09_Mobility", tag(-150), "Kaufvertrag", "Velohaus-Blitz", ["E-Bike Stromer Blitz, CHF 3'400", "Garantie zwei Jahre, Service nach sechs Monaten"], "Kauf eines E-Bikes für CHF 3'400.", [ent("o", "Organisation", "Velohaus Blitz", "Verkäufer"), ent("x", "Objekt", "E-Bike Stromer Blitz", eig=[("Kaufpreis", "CHF 3'400"), ("Garantie", "2 Jahre")])],
        [bez("n", "eigentuemer_von", "x", tag(-150))], [frist("x", "termin", "Service E-Bike beim Velohaus", tag(17))])
    dok("personal/08_Health", tag(-70), "Bericht", "Praxis-am-Markt", ["Vorsorgeuntersuchung, Blutwerte im Normbereich"], "Vorsorgeuntersuchung ohne Befund.", [ent("o", "Organisation", "Praxis am Markt", "Hausarztpraxis")], [bez("n", "patient_von", "o")])
    dok("personal/12_Travel", tag(-5), "Buchung", "Hotel-Bergblick", [f"Zwei Nächte ab {ch(tag(33))}"], "Zwei Nächte im Hotel Bergblick.", [ben, ent("o", "Organisation", "Hotel Bergblick")], [], [frist("o", "termin", "Anreise Hotel Bergblick", tag(33))])
    dok("personal/10_Contracts", tag(-30), "Rechnung", "Funk-Telecom", ["Internet Zuhause, CHF 59 pro Monat"], "Monatsrechnung Internet über CHF 59.", [ent("o", "Organisation", "Funk Telecom"), ent("v", "Vertrag", "Internet Zuhause Funk", eig=[("Monatspreis", "CHF 59")])], [bez("n", "vertragspartner_von", "v", "2021-04-01"), bez("v", "geschlossen_mit", "o")])
    return aus


KATEGORIEN = {"Ben Muster": ("Familie & Freunde", "Familie"), "Zivilstandsamt Musterstadt": ("Behörden & Recht", "Ämter & Gemeinden"),
              "Seeblick Verwaltung": ("Wohnen", "Vermieter & Verwaltungen"), "Mietvertrag Seeweg 1": ("Wohnen", "Mietverträge"), "Wohnung Seeweg 1": ("Wohnen", "Wohnungen"),
              "Nordlicht Design AG": ("Arbeit & Karriere", "Arbeitgeber"), "Arbeitsvertrag Nordlicht Design": ("Arbeit & Karriere", "Arbeitgeber"), "Papierwerk GmbH": ("Arbeit & Karriere", "Arbeitgeber"),
              "Hochschule Musterstadt": ("Bildung", "Studium"), "Alpenkasse": ("Versicherungen", "Versicherer"), "Grundversicherung Alpenkasse": ("Versicherungen", "Krankenversicherung"),
              "Nordstern Versicherung": ("Versicherungen", "Versicherer"), "Hausrat und Haftpflicht Nordstern": ("Versicherungen", "Hausrat & Haftpflicht"), "Steueramt Musterstadt": ("Steuern", "Steuerämter"),
              "Muster Kantonalbank": ("Finanzen", "Banken"), "Privatkonto Muster Kantonalbank": ("Finanzen", "Bankkonten"), "Weitblick Vorsorge": ("Finanzen", "Vorsorge & Säule 3a"), "Säule 3a Weitblick": ("Finanzen", "Vorsorge & Säule 3a"),
              "Velohaus Blitz": ("Einkaufen & Dienste", "Online-Shops"), "E-Bike Stromer Blitz": ("Mobilität", "Fahrzeuge"), "Praxis am Markt": ("Gesundheit", "Ärzte & Praxen"),
              "Hotel Bergblick": ("Reisen & Freizeit", "Reisen & Unterkünfte"), "Funk Telecom": ("Einkaufen & Dienste", "Telekom & Abos"), "Internet Zuhause Funk": ("Einkaufen & Dienste", "Telekom & Abos")}
ZIELE = """# Ziele & Bedürfnisse – Nora Muster

## 1. Ordnung & Fristen (P1)
- Keine Frist verpassen und jedes Dokument in einer Minute finden.

## 2. Finanzen (P1)
- Jeden Monat CHF 1'000 zur Seite legen und unnötige Verträge kündigen.

## 3. Gesund bleiben (P2)
- Zweimal pro Woche laufen und die Vorsorge nicht verschieben.
"""


def pdf(pfad, zeilen):
    """Kleinstes PDF mit einer Seite Text, ohne weitere Bibliothek."""
    sicher = lambda z: z.replace("½", " 1/2").encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    inhalt = b"BT /F1 12 Tf 70 770 Td 20 TL\n" + b"".join(b"(" + sicher(z) + b") Tj T*\n" for z in zeilen) + b"ET"
    teile = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
             b"<< /Length %d >>\nstream\n%s\nendstream" % (len(inhalt), inhalt), b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    aus, orte = b"%PDF-1.4\n", []
    for i, t in enumerate(teile, 1):
        orte.append(len(aus))
        aus += b"%d 0 obj\n%s\nendobj\n" % (i, t)
    ende = len(aus)
    aus += b"xref\n0 %d\n0000000000 65535 f \n" % (len(teile) + 1) + b"".join(b"%010d 00000 n \n" % o for o in orte)
    aus += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(teile) + 1, ende)
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "wb") as f:
        f.write(aus)


# ---------------------------------------------------------------- Anlegen (läuft mit HOME = Demo-Ordner)
def wissen_anlegen():
    import einrichtung, einstellungen as E, graph as G, persona, wissen as W, zeit
    einrichtung.anlegen(E.laden())
    with open(os.path.join(W.DRIVE, "_System/Ziele/Ziele.md"), "w", encoding="utf-8") as f:
        f.write(ZIELE)
    try:
        W.embed(["Probe"])
    except OSError:                                     # ohne Ollama: Platzhalter, die Suche geht dann nur über Stichwörter
        W.embed = lambda texte: [[random.Random(t).gauss(0, 1) for _ in range(1024)] for t in texte]
    db = W.connect()
    db.execute("INSERT OR IGNORE INTO g_entities(id, typ, name, erstellt) VALUES(1, 'Person', 'Nora Muster', date('now'))")
    for pfad, zeilen, art, datum, zusammenfassung, entitaeten, beziehungen, fristen in dokumente():
        voll = os.path.join(W.DRIVE, pfad)
        pdf(voll, zeilen)
        with open(voll, "rb") as f:
            kennung = hashlib.sha256(f.read()).hexdigest()
        W.index_document(db, pfad, voll, os.stat(voll), kennung)
        doc = db.execute("SELECT id FROM docs WHERE path=?", (pfad,)).fetchone()[0]
        G.store(db, doc, kennung, {"doc_typ": art, "datum": datum, "zusammenfassung": zusammenfassung, "entitaeten": entitaeten,
                                   "beziehungen": beziehungen, "fristen": fristen}, gelesen=len("\n".join(zeilen)))
    for name, (bereich, unter) in KATEGORIEN.items():
        db.execute("INSERT OR REPLACE INTO g_kategorien SELECT id, ?, ?, 'demo', date('now') FROM g_entities WHERE name=?", (bereich, unter, name))
    db.execute("INSERT OR IGNORE INTO g_kategorien SELECT id, 'Steuern', 'Steuererklärungen', 'demo', date('now') FROM g_entities WHERE typ='Verfahren'")
    db.commit()
    persona.ableiten(db)
    zeit.ableiten(db)
    G.write_status(db)
    db.commit()
    db.close()


def gesundheit_anlegen():
    import gesundheit as H, gesundheitsplan, todos
    zufall = random.Random(7)
    messungen = [{"zeit": f"{tag(-n * 7)}T07:30", "werte": [["rr_sys", 121 + zufall.randint(-5, 6), "mmHg"], ["rr_dia", 78 + zufall.randint(-4, 4), "mmHg"], ["puls", 61 + zufall.randint(-4, 5), "/min"],
                  ["gewicht", round(66.5 + n * 0.06 + zufall.uniform(-0.4, 0.4), 1), "kg"]]} for n in range(26, -1, -1)]
    labor = [{"zeit": tag(t), "werte": [["chol", c, "mg/dl", "<200"], ["ldl", l, "mg/dl", "<116"], ["hdl", h, "mg/dl", ">45"], ["hba1c", a, "%", "<5.7"], ["ferritin", f, "µg/l", "15-150"], ["krea", 71, "µmol/l", "45-84"], ["tsh", 1.8, "mU/l", "0.4-4.0"]]}
             for t, c, l, h, a, f in ((-800, 205, 124, 61, 5.2, 24), (-435, 194, 112, 63, 5.3, 31), (-70, 187, 104, 66, 5.2, 42))]
    db = H._schreiben()
    with db:
        H.befund_einlesen(db, {"quelle": {"pfad": "demo/messungen", "titel": "Messungen zu Hause", "datum": tag(0), "geprueft": "selbstangabe"}, "messungen": messungen})
        H.befund_einlesen(db, {"quelle": {"pfad": f"personal/08_Health/{tag(-70)}_Bericht_Praxis-am-Markt.pdf", "titel": "Vorsorgeuntersuchung", "datum": tag(-70), "geprueft": "original"}, "messungen": labor,
                               "eintraege": [{"art": "untersuchung", "titel": "Vorsorgeuntersuchung", "von": tag(-70), "details": "Ohne auffälligen Befund."}, {"art": "impfung", "titel": "Tetanus-Auffrischung", "von": tag(-800)},
                                             {"art": "diagnose", "titel": "Heuschnupfen", "von": "2009", "status": "aktiv", "details": "Im Frühling, gut behandelt."}]})
    db.close()
    gesundheitsplan.einlesen([{"schluessel": "zahnarzt", "titel": "Zahnkontrolle", "art": "arzt", "faellig": tag(21), "intervall": "12m", "schritte": ["Termin vereinbaren"], "warum": "Einmal im Jahr."},
                              {"schluessel": "blutdruck", "titel": "Blutdruckwoche", "art": "messen", "faellig": tag(9), "dauer": 7, "intervall": "6m", "warum": "Zwei Wochen im Jahr genügen."}])
    for titel, wer, wann in (("Lohnausweis suchen und ans Steueramt schicken", "ich", tag(5)), ("Hausratversicherungen vergleichen", "claude", tag(10)), ("Geschenk für Ben", "ich", None)):
        todos.anlegen(titel, wer=wer, faellig=wann)


def anlegen():
    if os.path.lexists(ORDNER):
        if not os.path.exists(os.path.join(ORDNER, MARKE)):
            sys.exit(f"{ORDNER} gehört nicht zur Demo, bitte einen anderen Ort wählen (DOPPELOS_DEMO).")
        shutil.rmtree(ORDNER)
    os.makedirs(os.path.join(ORDNER, ".local/share/doppelos"))
    open(os.path.join(ORDNER, MARKE), "w").close()
    with open(os.path.join(ORDNER, ".local/share/doppelos/einstellungen.json"), "w", encoding="utf-8") as f:
        json.dump({"eingerichtet": True, "profil": {"name": "Nora Muster", "rufname": "Nora", "ort": "Musterstadt, Schweiz", "haushalt": ["Ben Muster"]}, "region": {"land": "ch"}, "sprache": "en",
                   "ablage": {"ordner": "~/Ablage"}, "abholen": [], "app": {"name": "NoraOS"}}, f, ensure_ascii=False)
    umgebung = kind()
    subprocess.run([sys.executable, __file__, "--innen"], env=umgebung, check=True)
    if os.path.exists(FINANZ_PYTHON):
        subprocess.run([FINANZ_PYTHON, os.path.join(REPO, "demo/finanzen_demo.py")], env=umgebung, cwd=FINANZ, check=True)
    print(f"Demo angelegt: {ORDNER}")


def kind():
    """Umgebung der Demo-Prozesse: eigener Benutzerordner, keine Einstellungen der echten Installation."""
    weg = ("DOPPELOS_EINSTELLUNGEN", "ABLAGE_DRIVE", "ABLAGE_STATUS", "FINANZ_DB", "FINANZ_FAMILIE", "GESUNDHEIT_DB")
    daten = os.path.join(ORDNER, ".local/share/PersonalAccountManager")
    # Leere Werte schlagen eine vorhandene .env der Finanz-App, auch Bankzugang und Sicherung
    leer = dict.fromkeys(("BACKUP_PATH", "WATCH_DIRS", "ENABLE_BANKING_APP_ID", "ENABLE_BANKING_KEY_PATH", "SAVINGS_PATTERNS", "FAMILY_PATTERNS"), "")
    return {**{k: v for k, v in os.environ.items() if k not in weg}, "HOME": ORDNER, "DATA_DIR": daten, "OWNER_NAMES": "Nora Muster", "FAMILY_NAMES": "Ben Muster", **leer}


def starten():
    umgebung = kind()
    dienste = [subprocess.Popen([sys.executable, os.path.join(REPO, "leitstand/server.py"), "--port", str(PORT)], env=umgebung, cwd=ORDNER)]
    if os.path.exists(FINANZ_PYTHON):
        dienste.append(subprocess.Popen([FINANZ_PYTHON, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(FINANZPORT), "--log-level", "warning"], env=umgebung, cwd=FINANZ))
    print(f"Demo läuft: http://127.0.0.1:{PORT}  (Ctrl+C beendet sie)")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        dienste[0].wait()
    except KeyboardInterrupt:
        pass
    finally:
        for d in dienste:
            d.terminate()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Demo mit erfundenen Daten")
    ap.add_argument("--neu", action="store_true", help="neu anlegen")
    ap.add_argument("--anlegen", action="store_true", help="nur anlegen, nicht starten")
    ap.add_argument("--innen", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.innen:
        sys.path.insert(0, os.path.join(REPO, "wissen"))
        import module
        module.einhaengen(alle_module=True)      # gesundheit, gesundheitsplan aus module/gesundheit/
        wissen_anlegen()
        gesundheit_anlegen()
        sys.exit()
    if a.neu or a.anlegen or not os.path.exists(os.path.join(ORDNER, MARKE)):
        anlegen()
    if not a.anlegen:
        starten()
