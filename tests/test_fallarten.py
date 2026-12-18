"""Allgemeine Fallarten neuer Dokumente (pruefung.py, graph.store, zeit.py), je Fallart ein Test mit erfundenen Daten."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import datetime, unittest

from test_zuordnung import G, Zuordnung as Basis, bez, ent, zeit
import pruefung as P

PARTNER = "Petra Muster"


class Fallarten(Basis):
    def rel(self, doc):
        return {(a, t, b) for a, t, b in self.db.execute("""SELECT s.name, r.typ, d.name FROM g_relations r JOIN g_entities s ON s.id=r.src
                                                            JOIN g_entities d ON d.id=r.dst WHERE r.doc_id=?""", (doc,))}

    def vertraege(self):
        return sorted(n for (n,) in self.db.execute("SELECT name FROM g_entities WHERE typ='Vertrag'"))

    # ---- Nummern
    def test_nummernarten(self):
        for art, wert, typ, soll in [
                ("Policennummer", "40/0.123.456", "Vertrag", "stark"), ("Versicherungsnummer", "12345678", "Vertrag", "stark"),
                ("IBAN", "CH93 0076 2011 6238 5295 7", "Konto", "stark"), ("IBAN", "CH93 0076 2011 6238 5295 7", "Person", None),
                ("Policennummer", "40/0.123.456", "Person", None), ("Vertragsnummer", "12345678", "Organisation", None),
                ("Fahrgestellnummer", "WVWZZZ1JZXW000001", "Vertrag", None), ("Fahrgestellnummer", "WVWZZZ1JZXW000001", "Objekt", "stark"),
                ("Kundennummer", "12345678", "Vertrag", "schwach"), ("Endziffern", "4347", "Konto", "schwach"),
                ("Kontonummer", "XXXX 1234", "Konto", None), ("Nummer", "01.02.2020", "Vertrag", None), ("Nummer", "CHF 1200", "Vertrag", None),
                ("AHV-Nummer", "756.1234.5678.97", "Person", "stark")]:
            self.assertEqual(P.schluessel(art, wert, typ), soll, (art, wert, typ))

    def test_policennummer_an_der_person_fuehrt_nicht_zur_person(self):
        self.dok("alt", "Brief", "2025-01-01", [ent("p", "Person", PARTNER, [("Policennummer", "70.111.222")])])
        d = self.dok("police", "Police", "2026-01-01", [ent("v", "Vertrag", "Nord Hausrat", [("Policennummer", "70.111.222")])])
        self.assertEqual(self.bei(d, "Vertrag"), ["Nord Hausrat"])
        e = self.dok("rechnung", "Rechnung", "2026-02-01", [ent("v", "Vertrag", "Hausratversicherung", [("Police-Nr.", "70111222")])])
        self.assertEqual(self.bei(e, "Vertrag"), ["Nord Hausrat"])

    def test_falsch_notierte_nummer_wandert_zum_einzigen_vertrag(self):
        self.dok("a", "Rechnung", "2026-01-01", [ent("o", "Organisation", "Nord Versicherung", [("Policennummer", "70.111.222")]), ent("v", "Vertrag", "Nord Hausrat")])
        self.assertIn("Policennummer", self.attrs(self.eid("Nord Hausrat")))
        self.assertNotIn("Policennummer", self.attrs(self.eid("Nord Versicherung")))
        self.dok("b", "Kündigung", "2026-01-02", [ent("o", "Organisation", "Süd Versicherung", [("Policennummer", "80.111.222")], rolle="bisheriger Versicherer"),
                                                 ent("v", "Vertrag", "Nord Haftpflicht")])
        self.assertNotIn("Policennummer", self.attrs(self.eid("Nord Haftpflicht")))

    def test_abgeschriebene_nummer_findet_aber_belegt_nicht(self):
        self.dok("a", "Police", "2025-01-01", [ent("v", "Vertrag", "Nord Hausrat", [("Policennummer", "70.111.222")])], text="Police 70.111.222")
        b = self.dok("b", "Brief", "2026-01-01", [ent("v", "Vertrag", "Hausratpolice", [("Policennummer", "70.111.222")])], text="Ihr Hausrat")
        self.assertEqual(self.bei(b, "Vertrag"), ["Nord Hausrat"])
        self.assertEqual(self.attrs(self.eid("Nord Hausrat"))["Policennummer"]["datum"], "2025-01-01")
        self.dok("c", "Brief", "2026-01-01", [ent("v", "Vertrag", "West Glas", [("Policennummer", "99.888.777")])], text="ohne Nummer")
        self.assertIsNone(self.db.execute("SELECT 1 FROM g_aliases WHERE alias='id:99888777'").fetchone())

    def test_gemeinsame_kundennummer_vermischt_vertraege_nicht(self):
        for d, n in (("a", "Funk Mobilabo"), ("b", "Funk Internet Zuhause")):
            self.dok(d, "Vertrag", "2026-01-01", [ent("v", "Vertrag", n, [("Kundennummer", "55566677")])])
        c = self.dok("c", "Rechnung", "2026-02-01", [ent("v", "Vertrag", "Funk Mobilabo Flex", [("Kundennummer", "55566677")])])
        self.assertEqual(self.vertraege(), ["Funk Internet Zuhause", "Funk Mobilabo"])
        self.assertEqual(self.bei(c, "Vertrag"), ["Funk Mobilabo"])

    # ---- Gleicher Name, verschiedene Personen
    def test_gleicher_vertragsname_zweier_personen(self):
        self.dok("ehe", "Urkunde", "2020-01-01", [ent("l", "Person", G.HAUPTPERSON), ent("p", "Person", PARTNER, rolle="Ehefrau")], [bez("l", "verheiratet_mit", "p")])
        a = self.dok("a", "Police", "2026-01-01", [ent("l", "Person", G.HAUPTPERSON), ent("v", "Vertrag", "Krankenkasse Vital")], [bez("l", "vertragspartner_von", "v")])
        b = self.dok("b", "Police", "2026-01-01", [ent("v", "Vertrag", "Krankenkasse Vital"), ent("p", "Person", PARTNER)], [bez("p", "vertragspartner_von", "v")])
        c = self.dok("c", "Rechnung", "2026-02-01", [ent("v", "Vertrag", "Krankenkasse Vital"), ent("p", "Person", PARTNER)], [bez("p", "vertragspartner_von", "v")])
        self.assertEqual(self.bei(a, "Vertrag"), ["Krankenkasse Vital"])
        self.assertEqual(self.bei(b, "Vertrag"), [f"Krankenkasse Vital – {PARTNER}"])
        self.assertEqual(self.bei(c, "Vertrag"), self.bei(b, "Vertrag"))
        self.assertEqual(G.dubletten_vorschlaege(self.db)[0]["grund"], "gleicher Name, aber andere Person")
        # gemeinsame Verträge (Miete) bleiben einer
        self.dok("m1", "Vertrag", "2026-01-01", [ent("l", "Person", G.HAUPTPERSON), ent("v", "Vertrag", "Mietvertrag Seeweg 1")], [bez("l", "vertragspartner_von", "v")])
        m = self.dok("m2", "Brief", "2026-01-02", [ent("p", "Person", PARTNER), ent("v", "Vertrag", "Mietvertrag Seeweg 1")], [bez("p", "vertragspartner_von", "v")])
        self.assertEqual(self.bei(m, "Vertrag"), ["Mietvertrag Seeweg 1"])

    # ---- Beziehungen
    def test_beziehungen_nach_ontologie(self):
        d = self.dok("a", "Vertrag", "2026-01-01", [ent("l", "Person", G.HAUPTPERSON), ent("o", "Organisation", "Nord Versicherung"), ent("v", "Vertrag", "Nord Hausrat"),
                                                   ent("k", "Konto", "Sparkonto Nord"), ent("x", "Objekt", "Velo Blitz")],
                     [bez("l", "vertragspartner_von", "o"), bez("o", "betreibt", "k"), bez("v", "versichert_bei", "x"), bez("x", "arbeitet_bei", "k")])
        self.assertEqual(self.rel(d), {(G.HAUPTPERSON, "vertragspartner_von", "Nord Hausrat"), ("Nord Versicherung", "vertragspartner_von", "Nord Hausrat"),
                                       ("Sparkonto Nord", "gefuehrt_bei", "Nord Versicherung"), ("Nord Hausrat", "betrifft", "Velo Blitz"),
                                       ("Velo Blitz", "bezug", "Sparkonto Nord")})
        e = self.dok("b", "Vertrag", "2026-01-01", [ent("o", "Organisation", "Nord Versicherung"), ent("v", "Vertrag", "Nord Hausrat")], [bez("v", "vertragspartner_von", "o")])
        self.assertEqual(self.rel(e), {("Nord Versicherung", "vertragspartner_von", "Nord Hausrat")})

    def test_jede_ersatzregel_ist_erlaubt(self):
        for t, v, n, neu, um in P.onto()["ersatz"]:
            self.assertEqual(P.beziehung(neu, *((n, v) if um else (v, n))), (neu, False), (t, v, n))

    # ---- Eigenschaften, Datum
    def test_neuer_wert_ersetzt_alten_trotz_anderem_feldnamen(self):
        v = lambda nr, praemie: [ent("v", "Vertrag", "Nord Hausrat", [(nr, "70.111.222")], [praemie])]
        self.dok("a", "Police", "2025-01-01", v("Policen-Nummer", ("Jahresprämie", "CHF 100")))
        self.dok("b", "Police", "2026-01-01", v("Police-Nr.", ("Jahres-Prämie", "CHF 120")))
        self.dok("spaet", "Police", "2024-01-01", v("Police", ("Jahresprämie", "CHF 90")))          # spät eingescanntes altes Dokument
        a = self.attrs(self.eid("Nord Hausrat"))
        self.assertEqual({k: x["wert"] for k, x in a.items() if "r" in k and "mie" in k}, {"Jahresprämie": "CHF 120"})
        self.assertEqual(len(a), 2)

    def test_unmoegliches_datum(self):
        kuenftig = (datetime.date.today() + datetime.timedelta(days=400)).isoformat()
        datum = lambda d: self.db.execute("SELECT datum FROM g_docs WHERE doc_id=?", (d,)).fetchone()[0]
        d = self.dok("a", "Police", "2026-01-01", [])
        G.store(self.db, d, "h", {"datum": kuenftig}); self.assertEqual(datum(d), "2026-01-01")
        G.store(self.db, d, "h", {"datum": "2025-03-04"}); self.assertEqual(datum(d), "2025-03-04")       # Mail-Datum im Dateinamen geht nicht vor
        self.db.execute("UPDATE docs SET date=? WHERE id=?", (kuenftig, d))
        G.store(self.db, d, "h", {"datum": kuenftig}); self.assertEqual(datum(d), kuenftig)                # Bordkarte

    def test_gleicher_name_anderer_termin(self):
        v = lambda typ, n: [ent("v", typ, n)]
        a = self.dok("a", "Ticket", "2026-06-01", v("Vertrag", "Flugbuchung AAA–BBB (16.07.–20.07.2026)"))
        b = self.dok("b", "Ticket", "2026-07-01", v("Vertrag", "Flugbuchung AAA–BBB (28.08.–01.09.2026)"))
        c = self.dok("c", "Rechnung", "2026-07-02", v("Vertrag", "Flugbuchung AAA–BBB (28.08.2026)"))
        self.assertNotEqual(self.bei(a, "Vertrag"), self.bei(b, "Vertrag"))
        self.assertNotEqual(self.bei(a, "Vertrag"), self.bei(c, "Vertrag"))
        d, e = (self.dok(str(j), "Steuerrechnung", f"{j}-05-01", v("Verfahren", f"Steuerveranlagung Seedorf ({j})")) for j in (2024, 2025))
        self.assertNotEqual(self.bei(d, "Verfahren"), self.bei(e, "Verfahren"))
        for j in (2024, 2025):                                                   # Dauervertrag: Jahr ist nur der Stand
            self.dok(f"p{j}", "Police", f"{j}-01-01", v("Vertrag", f"Nord Hausratversicherung ({j})"))
        self.assertEqual(len([x for x in self.vertraege() if "Hausrat" in x]), 1)

    def test_modell_sieht_bekannte_einmalige_dinge(self):
        self.dok("a", "Ticket", "2026-05-01", [ent("v", "Vertrag", "Fahrkarte Zürich–München (18.05.2026)"), ent("w", "Vertrag", "Fahrkarte Basel–Chur (03.01.2026)")])
        t = G.passende_entitaeten(self.db, ["Ihre Fahrkarte: 18. Mai 2026 ab Zürich HB, an München Hbf"])
        self.assertIn("Zürich–München", t); self.assertNotIn("Chur", t)

    def test_einmaliges_nach_termin(self):
        v = lambda n: [ent("v", "Vertrag", n)]
        juli, august = "Flugbuchung AAA–BBB–AAA (16.07.–20.07.2026)", "Flugbuchung Adorf–Bestadt–Adorf 28.08.–01.09.2026"
        self.dok("a", "Ticket", "2026-06-01", v(juli)); self.dok("b", "Ticket", "2026-07-01", v(august))
        flug = "Hinflug 28.08.2026 07:10, Rückflug 01.09.2026 19:40"
        c = self.dok("c", "Ticket", "2026-07-02", v(juli), text=flug)                                     # falschen bekannten Namen übernommen
        d = self.dok("d", "Rechnung", "2026-07-03", v("Flugbuchung AAA–BBB (Luftlinie)"), text=flug)       # anders benannt
        self.assertEqual((self.bei(c, "Vertrag"), self.bei(d, "Vertrag")), ([august], [august]))
        e = self.dok("e", "Ticket", "2026-07-04", v(juli), text="Hinflug 03.10.2026, Rückflug 05.10.2026")   # noch unbekannter Flug
        self.assertNotIn(self.bei(e, "Vertrag")[0], (juli, august))
        f = self.dok("f", "Beleg", "2026-07-05", v(juli), text="Ihr Flug am 16.07. um 8 Uhr")
        self.assertEqual(self.bei(f, "Vertrag"), [juli])
        self.dok("g", "Ticket", "2026-02-05", v("Fahrkarte Adorf–Bestadt (05.02.2026)"))                  # zwei Fahrten am selben Tag
        h = self.dok("h", "Ticket", "2026-02-05", v("Fahrkarte Cheim–Dburg (05.02.2026)"), text="05.02.2026 Cheim Dburg")
        self.assertEqual(self.bei(h, "Vertrag"), ["Fahrkarte Cheim–Dburg (05.02.2026)"])

    def test_daten(self):
        self.assertEqual(P.daten("23.–28.12.2026")[0], {"2026-12-23", "2026-12-28"})
        self.assertEqual(P.daten("28.08.–01.09.2026, 3. März 2025, 2024-02-01")[0], {"2026-08-28", "2026-09-01", "2025-03-03", "2024-02-01"})
        self.assertEqual(P.daten("Steuern 2025")[1], {"2025"})
        self.assertEqual(P.daten("Mi., 23. Dez. 19:10, Rückflug 02.01.", "2026-11-26")[0], {"2026-12-23", "2027-01-02"})
        self.assertEqual(P.daten("DTSTART:20250801T153000Z")[0], {"2025-08-01"})

    # ---- Nachfolger
    def test_nachfolgevertrag_beendet_vorgaenger(self):
        heute = datetime.date(2026, 6, 1)
        self.dok("a", "Police", "2025-06-01", [ent("l", "Person", G.HAUPTPERSON), ent("v", "Vertrag", "Nord Hausrat", [("Policennummer", "70.111.222")])],
                 [bez("l", "vertragspartner_von", "v", "2025-06-01")])
        self.dok("b", "Police", "2026-04-20", [ent("l", "Person", G.HAUPTPERSON), ent("n", "Vertrag", "Nord Hausrat", [("Policennummer", "90.333.444")]),
                                               ent("v", "Vertrag", "Nord Hausrat alt", [("Policennummer", "70.111.222")])],
                 [bez("l", "vertragspartner_von", "n", "2026-05-01"), bez("n", "ersetzt", "v")])
        zeit.ableiten(self.db, heute)
        st = dict(self.db.execute("SELECT substr(a.alias, 4), z.status FROM g_zeit z JOIN g_aliases a ON a.entity_id=z.entity_id WHERE a.alias LIKE 'id:%'"))
        self.assertEqual(st, {"70111222": "ehemalig", "90333444": "aktuell"})


for n in [n for n in dir(Basis) if n.startswith("test_")]:      # die Tests der Basisklasse laufen schon in test_zuordnung
    setattr(Fallarten, n, None)
del Basis

if __name__ == "__main__":
    unittest.main()
