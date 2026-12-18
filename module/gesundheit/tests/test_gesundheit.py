"""Gesundheitszwilling: Umrechnung, Markierung, Einlesen, Hinweise und Sicherung. Alle Werte erfunden."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import datetime, json, os, sys, tempfile, unittest, unittest.mock
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # Modulordner; Kern und anschluesse/ hängt umgebung.py ein
import gesundheit as H  # noqa: E402

BEFUND = [{"quelle": {"pfad": "x/labor.pdf", "titel": "Labor", "geprueft": "original", "datum": "2020-01-02"},
           "messungen": [{"zeit": "2020-01-02", "werte": [["krea", "1.0", "mg/dl", "0.7-1.2"], ["ldl", "150", "mg/dl", "≤115"], ["rr_sys", "150", "mmHg"],
                                                          ["ft4", "12", None]]}],
           "eintraege": [{"art": "medikament", "titel": "Testin 5 mg", "status": "aktuell", "gueltig_bis": "2020-06-01"},
                         {"art": "diagnose", "titel": "Testose", "erklaert": "ldl"}]}]


class Umrechnung(unittest.TestCase):
    def test_einheiten_und_referenz(self):
        z = H.messwert("krea", "1,0", "mg/dl", "0.7–1.2")
        self.assertEqual((z["wert"], z["einheit"], z["ref_max"], z["markierung"]), (88.42, "µmol/l", 106.104, ""))
        self.assertEqual(H.messwert("hk", "0.46", "l/l")["wert"], 46)

    def test_markierung(self):
        self.assertEqual(H.messwert("bili", "2", "mg/dl", "≤1.1")["markierung"], "hoch")
        self.assertEqual(H.messwert("vitd", "10", "ng/ml", "30-100")["markierung"], "tief")
        self.assertEqual(H.messwert("crp", "<2.5", "mg/l", "<1")["markierung"], "")             # «<» ist kein belegter Überschuss
        self.assertEqual(H.messwert("hdl", "45", "mg/dl", ">45", "tief")["markierung"], "tief")  # Kennzeichen des Labors geht vor

    def test_unbekanntes_wird_abgelehnt(self):
        for args in (("gibtsnicht", "1"), ("hb", "14", "Äpfel"), ("hb", "normal", "g/dl"), ("hb", "14", "g/dl", "siehe Text")):
            with self.assertRaises(H.Datenfehler):
                H.messwert(*args)
        self.assertIsNone(H.messwert("ft4", "12", None)["wert"])      # ohne Einheit nicht vergleichbar


class Datenbank(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        p = self.d.name
        self.datei = p + "/b.json"
        m = mock.patch.multiple(H, DB=p + "/lokal/g.sqlite", SICHERUNG=p + "/drive/g.verschluesselt")
        m.start()
        self.addCleanup(self.d.cleanup)
        self.addCleanup(m.stop)

    def lade(self, b):
        with open(self.datei, "w") as f:
            json.dump(b, f)
        return H.einlesen(self.datei)

    def test_wiederholbar_und_hinweise(self):
        self.assertFalse(H.uebersicht()["verfuegbar"])
        self.lade(BEFUND)
        self.lade(BEFUND)
        u = H.uebersicht(datetime.date(2022, 1, 1))
        self.assertEqual(u["anzahl"], {"messwerte": 4, "geraetewerte": 0, "messgroessen": 4, "quellen": 1})
        self.assertEqual([h["art"] for h in u["hinweise"]], ["rezept", "wert", "wert"])
        self.assertEqual({h.get("key") for h in u["hinweise"][1:]}, {"rr_sys", "ldl"})
        self.assertEqual([h["erklaert_durch"] for h in u["hinweise"][1:]], [None, "Testose"])
        self.assertEqual(os.stat(H.DB).st_mode & 0o777, 0o600)

    def test_fehler_laesst_alten_stand(self):
        self.lade(BEFUND)
        kaputt = json.loads(json.dumps(BEFUND))
        kaputt[0]["messungen"][0]["werte"].append(["hb", "x", "g/dl"])
        with self.assertRaises(H.Datenfehler):
            self.lade(kaputt)
        self.assertEqual(H.uebersicht()["anzahl"]["messwerte"], 4)

    def test_ausschluss_ueberlebt_neuen_export(self):
        import apple_health as A
        d = {"stand": "2026-01-10", "werte": [("rr_sys", "2026-01-02T08:00", 130, "X"), ("puls", "2026-01-02T08:00", 60, "X"), ("rr_sys", "2026-01-03T08:00", 131, "X")], "eintraege": []}
        with unittest.mock.patch.object(A, "auswerten", return_value=d):
            self.assertEqual(H.apple_health("x"), (3, 0))
            self.assertEqual(H.ausschliessen("2026-01-02T08:00", "andere Person"), 2)
            with self.assertRaises(H.Datenfehler):
                H.ausschliessen("2026-01-09T08:00", "Tippfehler")
            self.assertEqual(H.apple_health("x"), (1, 0))

    def test_sicherung(self):
        bund = {}
        with mock.patch.object(H.SB, "lesen", lambda n, d: bund.get((d, n))), \
                mock.patch.object(H.SB, "schreiben", lambda n, w, d: bund.update({(d, n): w})):
            self.lade(BEFUND)
            self.assertTrue(H.sichern())
            self.assertFalse(H.sichern())
            with open(H.SICHERUNG, "rb") as f:
                roh = f.read()
            self.assertNotIn(b"SQLite", roh)
            self.assertNotIn(b"Testin", roh)
            with self.assertRaises(RuntimeError):
                H.wiederherstellen()        # überschreibt nie eine vorhandene Datenbank
            os.remove(H.DB)
            H.wiederherstellen()
            self.assertEqual(H.uebersicht()["anzahl"]["messwerte"], 4)
            os.utime(H.DB)
            bund.clear()
            with self.assertRaises(RuntimeError):
                H.sichern()                 # fehlender Schlüssel: alte Sicherung bleibt stehen

    def test_lokale_quelle_und_koerpermasse(self):
        ordner = os.path.join(os.path.dirname(H.DB), H.DATEIEN, "koerper", "2020-01-02")
        os.makedirs(ordner)
        for n in ("a.txt", ".versteckt"):
            open(os.path.join(ordner, n), "w").close()
        b = [{"quelle": {"lokal": "koerper/2020-01-02/a.txt", "titel": "App", "geprueft": "geraet", "datum": "2020-01-02"},
              "messungen": [{"zeit": "2020-01-02T10:00", "werte": [["umfang_taille", "99", "cm"], ["fusslaenge", "265", "mm"]]}],
              "eintraege": [{"art": "untersuchung", "titel": "Vermessung", "daten": {"art": "koerper", "ordner": "koerper/2020-01-02"}}]}]
        with open(self.datei, "w") as f:
            json.dump(b, f)
        H.einlesen(self.datei)
        u = H.uebersicht(datetime.date(2020, 2, 1))
        g = {x["key"]: x for x in u["messgroessen"]}
        self.assertEqual((g["umfang_taille"]["gruppe"], g["umfang_taille"]["letzter"]["markierung"], g["fusslaenge"]["letzter"]["wert"]), ("Körpermasse", "hoch", 26.5))
        self.assertIsNone(u["letztes_labor"])                                   # Körpermasse sind kein Labor
        self.assertEqual(u["dateien"], {"koerper/2020-01-02": ["koerper/2020-01-02/a.txt"]})
        self.assertEqual([q["lokal"] for q in u["quellen"].values()], ["koerper/2020-01-02/a.txt"])
        for name in ("../g.sqlite", "koerper/2020-01-02/.versteckt", "koerper/2020-01-02/fehlt.txt", ""):
            self.assertIsNone(H.lokale_datei(name))
        b[0]["quelle"]["lokal"] = "koerper/fehlt.txt"
        with open(self.datei, "w") as f:
            json.dump(b, f)
        with self.assertRaises(H.Datenfehler):
            H.einlesen(self.datei)

if __name__ == "__main__":
    unittest.main()
