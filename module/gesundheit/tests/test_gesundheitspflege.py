"""Gesundheitsdaten ändern: Erfassen, Korrigieren, Protokoll, Rückgängig, Apple-Import, SQL. Alle Werte erfunden."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import datetime, os, sys, tempfile, unittest, zipfile
from unittest import mock

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")      # Repository
sys.path[:0] = [os.path.join(R, "module", "gesundheit"), os.path.join(R, "wissen"), os.path.join(R, "scan_sortierer")]
import ordner_holen as D  # noqa: E402
import gesundheit as H  # noqa: E402
import gesundheitspflege as G  # noqa: E402

HEUTE = datetime.date(2026, 3, 10)


class Pflege(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.p = d.name
        os.makedirs(self.p + "/drive/x")
        open(self.p + "/drive/x/labor.pdf", "w").close()
        for m in (mock.patch.object(H, "DB", self.p + "/lokal/g.sqlite"), mock.patch.object(H, "sichern", return_value=True),
                  mock.patch.object(H, "_heute", return_value=HEUTE), mock.patch.object(G, "DRIVE", self.p + "/drive")):
            m.start()
            self.addCleanup(m.stop)

    def zahl(self, t):
        return G.sql(f"SELECT count(*) FROM {t}")["zeilen"][0][0]

    def apple(self, n=1):
        db = G._db()
        with db:
            db.execute("INSERT OR IGNORE INTO quellen(id,schluessel,titel,datum,geprueft) VALUES(90,'apple-health','Apple Health','2026-03-01T10:00','geraet')")
            db.executemany("INSERT INTO geraetewerte VALUES('gewicht',?,80,'Waage',90)", [(f"2026-02-{i + 1:02}T08:00",) for i in range(n)])
            db.execute("INSERT INTO eintraege(id,quelle_id,art,titel) VALUES(900,90,'untersuchung','EKG')")
        db.close()

    def test_werte(self):
        a = G.werte_eintragen("2026-03-09T07:30", [{"groesse": "rr_sys", "wert": 150, "einheit": "mmHg"}, {"groesse": "krea", "wert": "1,0", "einheit": "mg/dl"}])
        self.assertEqual([(w["wert"], w["einheit"]) for w in a["eingetragen"]], [(150, "mmHg"), (88.42, "µmol/l")])
        b = G.werte_eintragen("2026-03-09T07:30", [{"groesse": "rr_sys", "wert": "150", "einheit": "mmHg"}])
        self.assertEqual((b["eingetragen"], len(b["schon_vorhanden"]), self.zahl("messwerte")), ([], 1, 2))
        w = G.werte("blutdruck")
        self.assertEqual(w["befunde"][0]["werte"][0]["wert"], 150)
        self.assertEqual(next(iter(w["quellen"].values()))["titel"], "Angaben von Lea am 10.03.2026")
        for zeit, x in (("2026-03-11", {"groesse": "krea", "wert": 1, "einheit": "mg/dl"}), ("gestern", {"groesse": "krea", "wert": 1, "einheit": "mg/dl"}),
                        ("2026-03-01", {"groesse": "nix", "wert": 1}), ("2026-03-01", {"groesse": "krea", "wert": 1}), ("2026-03-01", {"groesse": "krea", "wert": 1, "einheit": "kg"})):
            with self.assertRaises(H.Datenfehler):
                G.werte_eintragen(zeit, [{"groesse": "ldl", "wert": 100, "einheit": "mg/dl"}, x])
        self.assertEqual(self.zahl("messwerte"), 2)       # ganz oder gar nicht

    def test_dokument_als_quelle(self):
        q = {"pfad": "x/labor.pdf", "titel": "Labor", "geprueft": "original", "datum": "2026-01-02"}
        G.werte_eintragen("2026-01-02", [{"groesse": "ldl", "wert": 150, "einheit": "mg/dl", "referenz": "≤115"}], q)
        G.werte_eintragen("2026-01-02", [{"groesse": "hdl", "wert": 50, "einheit": "mg/dl"}], {"pfad": "x/labor.pdf"})
        self.assertEqual((self.zahl("quellen"), self.zahl("messwerte")), (1, 2))
        for falsch in ({"pfad": "x/fehlt.pdf", "titel": "a", "geprueft": "text"}, {"pfad": "../x", "titel": "a", "geprueft": "text"}, {"url": "https://example.org/", "titel": "a", "geprueft": "text"}):
            with self.assertRaises(H.Datenfehler):
                G.werte_eintragen("2026-01-02", [{"groesse": "ldl", "wert": 1, "einheit": "mg/dl"}], falsch)

    def test_wert_aendern_rechnet_neu(self):
        nr = G.werte_eintragen("2026-01-02", [{"groesse": "ldl", "wert": 150, "einheit": "mg/dl", "referenz": "≤115"}])["eingetragen"][0]["id"]
        a = G.wert_aendern(nr, {"wert": 100})
        self.assertEqual((a["vorher"]["markierung"], a["nachher"]["markierung"], a["nachher"]["ref_max"]), ("hoch", "", 115))
        G.rueckgaengig(a["aenderung"])
        self.assertEqual(G.werte("ldl")["befunde"][0]["werte"][0]["wert"], 150)
        with self.assertRaises(H.Datenfehler):
            G.rueckgaengig(a["aenderung"])

    def test_eintraege_und_rueckgaengig(self):
        a = G.eintrag_anlegen({"art": "medikament", "titel": "Testin", "status": "aktuell", "von": "2025", "bereich": "herz"})
        with self.assertRaises(H.Datenfehler):
            G.eintrag_anlegen({"art": "medikament", "titel": "testin", "von": "2025"})
        b = G.eintrag_aendern(a["id"], {"status": "beendet", "bis": "2026-02-01", "bereich": ""})
        self.assertEqual((G.eintraege("testin")[0]["status"], "bereich" in G.eintraege()[0]), ("beendet", False))
        with self.assertRaises(H.Datenfehler):           # spätere Änderung steht im Weg
            G.rueckgaengig(a["aenderung"])
        G.rueckgaengig(b["aenderung"])
        zweiter = G.eintrag_anlegen({"art": "offen", "titel": "Frage"})
        G.rueckgaengig(a["aenderung"])                    # die Quelle bleibt, weil der zweite Eintrag sie braucht
        self.assertEqual(([e["id"] for e in G.eintraege()], self.zahl("quellen")), ([zweiter["id"]], 1))
        for e in ({"art": "quatsch", "titel": "x"}, {"art": "offen"}, {"art": "offen", "titel": "x", "von": "2026-13"}, {"art": "offen", "titel": "x", "bereich": "knie"}, {"art": "offen", "titel": "x", "id": 5}):
            with self.assertRaises(H.Datenfehler):
                G.eintrag_anlegen(e)

    def test_loeschen_mit_quelle(self):
        a = G.eintrag_anlegen({"art": "offen", "titel": "Frage"})
        G.werte_eintragen("2026-03-01", [{"groesse": "ldl", "wert": 1, "einheit": "mg/dl"}])
        w = G.loeschen("quelle", 1)
        self.assertEqual((w["mitgeloescht"], self.zahl("eintraege"), self.zahl("messwerte")), ({"messwerte": 1, "eintraege": 1}, 0, 0))
        G.rueckgaengig(w["aenderung"])
        self.assertEqual((self.zahl("messwerte"), G.eintraege()[0]["id"]), (1, a["id"]))

    def test_apple_werte_sind_geschuetzt(self):
        self.apple(3)
        for f in (lambda: G.eintrag_aendern(900, {"titel": "x"}), lambda: G.loeschen("eintrag", 900), lambda: G.loeschen("quelle", 90)):
            with self.assertRaises(H.Datenfehler):
                f()
        a = G.ausschliessen("2026-02-01T08:00", "Gast")
        self.assertEqual((self.zahl("geraetewerte"), self.zahl("ausschluss")), (2, 1))
        G.rueckgaengig(a["aenderung"])
        self.assertEqual((self.zahl("geraetewerte"), self.zahl("ausschluss")), (3, 0))

    def export(self, name):
        with zipfile.ZipFile(name, "w") as z:
            z.writestr("apple_health_export/export.xml", "<x/>")

    def test_apple_import(self):
        self.apple(20)
        G.werte_eintragen("2026-03-01", [{"groesse": "gewicht", "wert": 81, "einheit": "kg"}])
        dl = self.p + "/dl"
        os.makedirs(dl)
        with self.assertRaisesRegex(H.Datenfehler, "Kein Apple-Health-Export"):
            G.apple_importieren(downloads=dl)
        self.export(dl + "/Export.zip")
        os.utime(dl + "/Export.zip", (1, 1))
        self.assertTrue(D.ist_health_export(dl + "/Export.zip"))      # die Ablage lässt ihn liegen
        neu = {"stand": "2026-03-09T10:00", "werte": [("gewicht", f"2026-02-{i + 1:02}T08:00", 80, "Waage") for i in range(21)], "eintraege": []}
        with mock.patch("apple_health.auswerten", return_value={**neu, "werte": neu["werte"][:5]}), self.assertRaisesRegex(H.Datenfehler, "nur 5 Werte"):
            G.apple_importieren(downloads=dl)
        self.assertEqual(self.zahl("geraetewerte"), 20)
        with mock.patch("apple_health.auswerten", return_value=neu):
            a = G.apple_importieren(downloads=dl)
        self.assertEqual((a["werte"], a["werte_vorher"], a["je_groesse"][0]["neu"], os.listdir(dl)), (21, 20, 1, []))
        self.assertTrue(os.path.isfile(self.p + "/lokal/apple-health/export_2026-03-09.zip"))
        self.assertEqual(self.zahl("messwerte"), 1)                    # von Hand Erfasstes bleibt
        with self.assertRaises(H.Datenfehler):
            G.rueckgaengig(G.aenderungen()[0]["aenderung"])

    def test_eigene_groesse(self):
        a = G.groesse_anlegen("jod", "Jod", "Eisen & Vitamine", "µg/l")
        G.werte_eintragen("2026-03-01", [{"groesse": "jod", "wert": 90, "einheit": "µg/l"}])
        self.assertEqual([g["name"] for g in H.uebersicht(HEUTE)["messgroessen"]], ["Jod"])
        for k, n in (("jod", "Anders"), ("neu", "ferritin"), ("Mit Leer", "X")):
            with self.assertRaises(H.Datenfehler):
                G.groesse_anlegen(k, n, "Weitere", "g")
        self.assertIn("aenderung", a)

    def test_plan(self):
        G.plan_speichern({"schluessel": "kontrolle", "titel": "Kontrolle", "art": "messen", "faellig": "2026-03-01", "intervall": "3m", "schritte": ["a", "b"]})
        G.plan_aktion("kontrolle", "schritt_an", "a")
        a = G.plan_speichern({"schluessel": "kontrolle", "titel": "Neuer Titel"})
        self.assertEqual((a["punkt"]["titel"], a["punkt"]["faellig"], a["punkt"]["schritte"][0]["an"]), ("Neuer Titel", "2026-03-01", True))
        b = G.plan_aktion("kontrolle", "erledigt")
        self.assertEqual(b["punkt"]["faellig"], "2026-06-10")
        G.rueckgaengig(b["aenderung"])
        self.assertEqual(G._punkt("kontrolle")["faellig"], "2026-03-01")
        c = G.plan_aktion("kontrolle", "loeschen")
        G.rueckgaengig(c["aenderung"])
        self.assertTrue(G._punkt("kontrolle")["schritte"][0]["an"])
        with self.assertRaises(H.Datenfehler):
            G.plan_speichern({"schluessel": "neu", "titel": "x"})

    def test_sql_nur_lesend(self):
        G.eintrag_anlegen({"art": "offen", "titel": "Frage"})
        self.assertEqual(G.sql("SELECT titel FROM eintraege")["zeilen"], [["Frage"]])
        for s in ("DELETE FROM eintraege", "ATTACH '/tmp/x' AS y", "PRAGMA table_info(plan)", "SELECT 1; SELECT 2", "WITH RECURSIVE a(x) AS (SELECT 1 UNION ALL SELECT y FROM a) SELECT * FROM a"):
            with self.assertRaises(H.Datenfehler):
                G.sql(s)


if __name__ == "__main__":
    unittest.main()
