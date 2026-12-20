"""Kilometer-Kontingent mit erfundenem Leasing (Nora Muster, 12'000 km pro Jahr)."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen, eigene Kilometer-Datenbank)
import datetime as dt, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kilometer as K  # noqa: E402

VERTRAG = [{"name": "Vereinbarte Fahrleistung", "wert": "12'000 km pro Jahr"}, {"name": "Laufzeit", "wert": "36 Monate"},
           {"name": "Übernahme", "wert": "15.03.2030"}, {"name": "Mehrkilometerkosten", "wert": "CHF 0.30 pro km"}]
AUTO = [{"name": "Kilometerstand bei Übernahme", "wert": "1'200 km"}]


class Kilometer(unittest.TestCase):
    def test_vertragsdaten(self):
        v = K.vertragsdaten(VERTRAG, AUTO)
        self.assertEqual((v["kontingent"], v["laufzeit_monate"], v["beginn"], v["ende"], v["mehrkm_chf"], v["km_start"]),
                         (36000, 36, "2030-03-15", "2033-03-15", 0.3, 1200))
        self.assertIsNone(K.vertragsdaten([{"name": "Laufzeit", "wert": "36 Monate"}], AUTO))

    def test_sommer_weniger_summe_bleibt(self):
        v = K.vertragsdaten(VERTRAG, AUTO)
        p = K.plan(v, [], 30, dt.date(2030, 3, 20))
        juli = next(m for m in p["monate"] if m["monat"] == "2030-07")["budget"]
        jan = next(m for m in p["monate"] if m["monat"] == "2031-01")["budget"]
        self.assertLess(juli, jan * 0.75)
        self.assertAlmostEqual(sum(m["budget"] for m in p["monate"]), 36000, delta=40)

    def test_puffer_und_prognose(self):
        v = K.vertragsdaten(VERTRAG, AUTO)
        p = K.plan(v, [{"zeit": "2030-05-15T10:00", "km": 4200}], 0, dt.date(2030, 5, 15))
        self.assertEqual(p["gefahren"], 3000)
        self.assertLess(p["puffer"], 0)                   # 3000 km in zwei Monaten ist mehr als 1000 km pro Monat
        self.assertGreater(p["prognose_mehr_km"], 0)
        self.assertAlmostEqual(p["prognose_kosten"], p["prognose_mehr_km"] * 0.3, delta=1)

    def test_stand_speichern(self):
        K.stand_speichern("id:7", 5000, "hand", "2030-04-01")
        self.assertEqual(K.staende(["id:7"])[-1]["km"], 5000)
        with self.assertRaises(ValueError):
            K.stand_speichern("id:7", -1, "hand")


if __name__ == "__main__":
    unittest.main()
