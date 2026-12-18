"""Zuordnung neuer Dokumente im Knowledge Graph, nachgestellt mit erfundenen Daten (Anlass: 02.12.2026, eine Autopolice landete bei den
Vertragsbedingungen und beim falschen Auto). Läuft ohne Modell und ohne den echten Index:

    ~/.local/share/wissen/venv/bin/python -m unittest discover -s tests
"""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wissen"))
import graph as G  # noqa: E402
import wissen as W  # noqa: E402
import zeit  # noqa: E402

VIN_ALT, VIN_NEU = "XXXAAAA11AA000001", "XXXBBBB22BB000002"


def ent(ref, typ, name, kennungen=(), attribute=(), rolle=""):
    return {"ref": ref, "typ": typ, "name": name, "rolle": rolle, "kennungen": [{"art": a, "wert": w} for a, w in kennungen],
            "attribute": [{"name": a, "wert": w} for a, w in attribute]}


def bez(von, typ, nach, ab="", bis=""):
    return {"von": von, "typ": typ, "nach": nach, "gueltig_von": ab, "gueltig_bis": bis}


class Zuordnung(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.alt = W.DATA, W.DB_PATH, W.BACKUP_PATH
        W.DATA, W.DB_PATH, W.BACKUP_PATH = self.tmp.name, os.path.join(self.tmp.name, "t.sqlite"), os.path.join(self.tmp.name, "keine")
        self.db = W.connect()
        G._TOK.clear(); G._ORG.clear()
        G.ensure_seed(self.db)

    def tearDown(self):
        self.db.close()
        W.DATA, W.DB_PATH, W.BACKUP_PATH = self.alt
        G._TOK.clear(); G._ORG.clear()
        self.tmp.cleanup()

    def dok(self, name, typ, datum, entitaeten, beziehungen=(), fristen=(), text=None):
        i = self.db.execute("INSERT INTO docs(path, hash, date, text_len, mtime) VALUES(?,?,?,100,0)", (f"x/{name}", "h-" + name, datum)).lastrowid
        G.store(self.db, i, "h-" + name, {"doc_typ": typ, "datum": datum, "zusammenfassung": "", "entitaeten": list(entitaeten),
                                        "beziehungen": list(beziehungen), "fristen": list(fristen)}, text=text)
        self.db.commit()
        return i

    def bei(self, doc, typ):
        return [n for (n,) in self.db.execute("SELECT e.name FROM g_mentions m JOIN g_entities e ON e.id=m.entity_id WHERE m.doc_id=? AND e.typ=?", (doc, typ))]

    def eid(self, name):
        return self.db.execute("SELECT id FROM g_entities WHERE name=?", (name,)).fetchone()[0]

    def attrs(self, eid):
        return G.attrs_aktiv(self.db, eid, G._attrs(self.db, eid))

    def autofall(self):
        self.dok("expertise", "Expertise", "2026-01-19", [ent("o", "Objekt", "Auto Modell Y Basis (Expertise 2026-01-19)", [("Fahrgestellnummer", VIN_ALT)])])
        self.dok("bestellung", "Vertrag", "2026-11-23", [ent("o", "Objekt", "Auto Modell Y (Bestellung)", [("VIN", VIN_NEU), ("Stammnummer", "111.222.333")])])
        self.dok("avb", "Vertragsbedingungen", "2025", [ent("v", "Vertrag", "ABC Fahrzeug-Versicherungen (Vertragsbedingungen Ausgabe 2025)")])
        self.angebot = self.dok("angebot", "Angebot", "2026-11-27", [
            ent("l", "Person", G.HAUPTPERSON), ent("v", "Vertrag", "ABC Fahrzeug-Versicherung Modell Y (Angebot)", [("Angebotsnummer", "D1-999.888")],
                                             [("Teilkasko", "193.50 CHF"), ("Status", "noch nicht abgeschlossen")], "Angebot")], [bez("l", "interessiert_an", "v")])
        self.nachweis = self.dok("screenshot", "Police", "2026-11-28", [ent("v", "Vertrag", "ABC Fahrzeug-Versicherung Modell Y (Angebot)", [("Policennummer", "0400123456")])])
        self.police = self.dok("police", "Police", "2026-11-27", [
            ent("l", "Person", G.HAUPTPERSON), ent("v", "Vertrag", "ABC Fahrzeug-Versicherungen", [("Policennummer", "40/0.123.456")], [("Jahresprämie", "CHF 1'000")]),
            ent("o", "Objekt", "Auto Modell Y Basis", [("Stammnummer", "111.222.333")])],
            [bez("l", "vertragspartner_von", "v", "2026-12-01", "2099-11-30"), bez("v", "betrifft", "o")])

    def test_police_findet_vertrag_und_auto(self):
        self.autofall()
        self.assertEqual(self.bei(self.police, "Vertrag"), ["ABC Fahrzeug-Versicherung Modell Y (Angebot)"])
        self.assertEqual(self.bei(self.police, "Objekt"), ["Auto Modell Y (Bestellung)"])

    def test_angebot_wird_laufender_vertrag(self):
        self.autofall()
        e = self.eid("ABC Fahrzeug-Versicherung Modell Y (Angebot)")
        import persona
        persona.tabelle(self.db)
        self.db.execute("INSERT INTO g_persona_modell(entity_id, personen, rolle, sicher, am) VALUES(?, '[1]', 'Versicherungsangebot', 0.9, '')", (e,))
        rolle = lambda: self.db.execute("SELECT rolle FROM g_persona_modell WHERE entity_id=?", (e,)).fetchone()[0]
        self.assertEqual(G.angebote_abschliessen(self.db, log=lambda m: None), 1)
        self.assertEqual(rolle(), "Versicherungsvertrag")
        self.assertEqual(self.eid("ABC Fahrzeug-Versicherung Modell Y"), e)
        self.assertNotIn("Teilkasko", self.attrs(e)); self.assertNotIn("Status", self.attrs(e))
        self.assertIn("Jahresprämie", self.attrs(e)); self.assertIn("Angebotsnummer", self.attrs(e))
        zeit.ableiten(self.db)
        self.assertEqual(self.db.execute("SELECT status, art FROM g_zeit WHERE entity_id=?", (e,)).fetchone(), ("aktuell", "dauer"))
        self.assertEqual(G.angebote_abschliessen(self.db, log=lambda m: None), 0)
        self.assertEqual(G.aenderung_zuruecknehmen(self.db, G.aenderungen(self.db)[0]["id"]), "zurückgenommen")
        self.assertEqual(self.eid("ABC Fahrzeug-Versicherung Modell Y (Angebot)"), e)
        self.assertIn("Teilkasko", self.attrs(e)); self.assertEqual(rolle(), "Versicherungsangebot")
        self.assertEqual(G.angebote_abschliessen(self.db, log=lambda m: None), 0)      # zurückgenommen bleibt zurückgenommen

    def test_angebot_ohne_police_bleibt_angebot(self):
        self.dok("a", "Vertrag (Angebot)", "2026-01-01", [ent("v", "Vertrag", "Leasing-Angebot 77")])
        self.dok("b", "Vertragsangebot", "2026-01-01", [ent("v", "Vertrag", "Anstellungsvertrag (Angebot)")])
        self.dok("c", "Arbeitsvertrag", "2026-01-02", [ent("v", "Vertrag", "Anstellungsvertrag (Angebot)", rolle="noch nicht unterschrieben")])
        self.assertEqual(G.angebote_abschliessen(self.db, log=lambda m: None), 0)

    def test_police_ohne_bekannte_nummer_landet_nicht_bei_bedingungen(self):
        self.dok("avb", "Vertragsbedingungen", "2025", [ent("v", "Vertrag", "ABC Hausrat (AGB)")])
        for i, name in enumerate(("ABC Hausrat", "ABC Hausrat (AGB)")):      # auch wenn das Modell den Namen der AGB übernimmt
            p = self.dok(f"p{i}", "Police", "2026-01-01", [ent("v", "Vertrag", name, [("Policennummer", "777-888-999")])])
            self.assertEqual(self.bei(p, "Vertrag"), ["ABC Hausrat"])
        neu = self.dok("avb2", "Vertragsbedingungen", "2026", [ent("v", "Vertrag", "ABC Hausrat (AGB)")])
        self.assertEqual(self.bei(neu, "Vertrag"), ["ABC Hausrat (AGB)"])

    def test_anderes_auto_gleichen_namens(self):
        self.dok("a", "Rechnung", "2026-01-01", [ent("o", "Objekt", "Auto Z", [("VIN", VIN_ALT)])])
        b = self.dok("b", "Rechnung", "2026-02-01", [ent("o", "Objekt", "Auto Z", [("Fahrgestellnummer", VIN_NEU)])])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM g_entities WHERE typ='Objekt'").fetchone()[0], 2)
        self.assertEqual(len(G.dubletten_vorschlaege(self.db)), 1)
        c = self.dok("c", "Rechnung", "2026-03-01", [ent("o", "Objekt", "Auto Z", [("VIN", VIN_NEU)])])
        e = lambda d: self.db.execute("SELECT entity_id FROM g_mentions WHERE doc_id=?", (d,)).fetchone()
        self.assertEqual(e(b), e(c))

    def test_fuehrende_nullen_nur_gleicher_typ(self):
        self.dok("a", "Brief", "2026-01-01", [ent("k", "Konto", "Konto A", [("Kontonummer", "00123456")])])
        b = self.dok("b", "Brief", "2026-01-02", [ent("v", "Vertrag", "Vertrag B", [("Vertragsnummer", "123456")])])
        self.assertEqual(self.bei(b, "Vertrag"), ["Vertrag B"])

    def test_umhaengen_und_zurueck(self):
        a = self.dok("a", "Expertise", "2026-01-01", [ent("o", "Objekt", "Auto A", [("VIN", VIN_ALT)], [("Farbe", "rot")])])
        self.dok("b", "Vertrag", "2026-02-01", [ent("o", "Objekt", "Auto B", [("VIN", VIN_NEU)], [("Farbe", "grau")])])
        c = self.dok("c", "Police", "2026-03-01", [ent("l", "Person", G.HAUPTPERSON), ent("o", "Objekt", "Auto A", (), [("Farbe", "blau")])],
                     [bez("l", "besitzt", "o")], [{"art": "todo", "beschreibung": "Auto einlösen", "datum": "2099-01-01", "entitaet": "o"}])
        A, B = self.eid("Auto A"), self.eid("Auto B")
        stand = lambda: [self.db.execute(f"SELECT * FROM {t} ORDER BY 1, 2").fetchall() for t in ("g_mentions", "g_relations", "g_fristen", "g_aliases")] \
            + [G._attrs(self.db, A), G._attrs(self.db, B)]
        vorher = stand()
        r = G.umhaengen(self.db, c, A, B, "Test")
        self.assertEqual(len(r["beziehungen"]), 1)
        self.assertEqual(self.bei(c, "Objekt"), ["Auto B"]); self.assertEqual(self.bei(a, "Objekt"), ["Auto A"])
        self.assertEqual(self.attrs(B)["Farbe"]["wert"], "blau"); self.assertNotIn("Farbe", self.attrs(A))
        self.assertEqual(self.db.execute("SELECT entity_id FROM g_fristen WHERE doc_id=?", (c,)).fetchone(), (B,))
        # dieselbe Datei neu gelesen: bleibt beim richtigen Auto
        G.store(self.db, c, "h-c", {"doc_typ": "Police", "datum": "2026-03-01", "entitaeten": [ent("o", "Objekt", "Auto A")]})
        self.assertEqual(self.bei(c, "Objekt"), ["Auto B"])
        self.db.rollback()
        self.assertEqual(G.aenderung_zuruecknehmen(self.db, r["id"]), "zurückgenommen")
        self.assertEqual(stand(), vorher)
        self.assertIsInstance(G.umhaengen(self.db, c, B, A, "x"), str)      # dort nicht zugeordnet
        self.assertIsInstance(G.umhaengen(self.db, c, 1, A, "x"), str)      # Person → Objekt

    def test_aehnlicher_eintrag_wird_angeboten(self):
        self.autofall()
        self.assertIn(self.eid("ABC Fahrzeug-Versicherung Modell Y (Angebot)"), G.aehnliche(self.db, self.eid("ABC Fahrzeug-Versicherungen (Vertragsbedingungen Ausgabe 2025)")))
        self.assertIn(self.eid("Auto Modell Y (Bestellung)"), G.aehnliche(self.db, self.eid("Auto Modell Y Basis (Expertise 2026-01-19)")))

    def test_beleg_rang(self):
        d = lambda n, t, dat: self.dok(n, t, dat, [ent("l", "Person", G.HAUPTPERSON), ent("o", "Objekt", "Auto Q")], [bez("l", "besitzt", "o")])
        police, werbung = d("p", "Police", "2026-11-27"), d("w", "Erinnerung (E-Mail)", "2026-11-28")
        mail, spaet, p2 = d("m", "E-Mail", "2026-11-28"), d("s", "Erinnerung (E-Mail)", "2027-06-01"), d("p2", "Police", "2026-11-29")
        self.assertTrue(G._darf_korrigieren(self.db, police, werbung, "ueberholt"))
        self.assertTrue(G._darf_korrigieren(self.db, police, mail, "ueberholt"))
        self.assertFalse(G._darf_korrigieren(self.db, police, spaet, "widerlegt"))
        self.assertFalse(G._darf_korrigieren(self.db, police, p2, "ueberholt"))
        self.assertTrue(G._darf_korrigieren(self.db, police, p2, "widerlegt"))
        self.assertFalse(G._darf_korrigieren(self.db, mail, p2, "widerlegt"))
        self.assertTrue(G._darf_korrigieren(self.db, mail, police, "ueberholt"))      # neuer geht immer


if __name__ == "__main__":
    unittest.main()
