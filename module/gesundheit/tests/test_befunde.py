"""Neue Befunde im Ablagelauf übernehmen (befunde.py), ohne Modell. Alle Werte und Namen erfunden."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import os, sys, tempfile, unittest
from unittest import mock

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")      # Repository
sys.path[:0] = [os.path.join(R, "module", "gesundheit"), os.path.join(R, "wissen")]
import gesundheit as H  # noqa: E402
import gesundheitspflege as G  # noqa: E402
import befunde as B  # noqa: E402


class Befunde(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.drive = d.name + "/drive"
        os.makedirs(self.drive + "/privat/08_Health/Nora/Archiv")
        self.datei("alt.pdf")
        self.datei("Archiv/weg.pdf")
        for m in (mock.patch.object(H, "DB", d.name + "/lokal/g.sqlite"), mock.patch.object(H, "sichern", return_value=True),
                  mock.patch.object(G, "DRIVE", self.drive), mock.patch.object(B, "DRIVE", self.drive),
                  mock.patch.object(B, "BEREICHE", ["privat"]), mock.patch.object(B, "RUFNAME", "Nora"),
                  mock.patch.object(B, "EINSTELLUNGEN", {})):
            m.start()
            self.addCleanup(m.stop)

    def datei(self, name):
        open(f"{self.drive}/privat/08_Health/Nora/{name}", "w").close()

    def test_ordner_und_bestand(self):
        self.assertEqual(B.ordner(), ["privat/08_Health/Nora"])
        self.assertEqual(B.offen(), [])                      # erster Lauf: Bestand gilt als angesehen
        self.datei("2026-03-01_Labor_Praxis-Muster.pdf")
        self.datei("README.md")
        self.datei(".versteckt.pdf")
        self.assertEqual(B.offen(), ["privat/08_Health/Nora/2026-03-01_Labor_Praxis-Muster.pdf"])   # ohne Archiv, README, Verstecktes

    def test_uebernehmen(self):
        B.offen()
        self.datei("2026-03-01_Labor_Praxis-Muster.pdf")
        p = "privat/08_Health/Nora/2026-03-01_Labor_Praxis-Muster.pdf"
        self.assertEqual(B.uebernehmen(p, {"relevant": False}), ("kein Gesundheitsinhalt", []))
        text, fehler = B.uebernehmen(p, {"relevant": True, "zusammenfassung": "Labor Praxis Muster", "datum": "2026-03-01",
                                         "werte": [{"zeit": "2026-03-01", "groesse": "ferritin", "wert": "45", "einheit": "µg/l", "referenz": "30-400"},
                                                   {"groesse": "hb", "wert": "14", "einheit": "g/dl", "referenz": "ab 13.5"},
                                                   {"groesse": "ldl", "wert": "120", "einheit": "mg/dl", "referenz": "<3 Zielwert"},
                                                   {"groesse": "krea", "wert": "1,0"}],
                                         "neue_eintraege": [{"art": "untersuchung", "titel": "Blutbild", "von": "2026-03-01", "bereich": "blut"}],
                                         "aenderungen": [{"id": 999, "felder": {"status": "x"}}], "plan_erledigt": []})
        self.assertIn("3 Wert(e)", text, fehler)             # Wert ohne eigene Zeit bekommt das Dokumentdatum
        self.assertIn("neu: Blutbild", text)
        self.assertEqual(len(fehler), 2)                     # Wert ohne Einheit und unbekannte id: gemeldet, der Rest steht
        q = G.sql(f"SELECT pfad, geprueft FROM quellen WHERE pfad='{p}'")["zeilen"]
        self.assertEqual(q, [[p, "text"]])

    def test_apple_export(self):
        import zipfile
        downloads = self.drive + "/downloads"
        os.makedirs(downloads)
        self.assertIsNone(B.apple(downloads))
        with zipfile.ZipFile(downloads + "/Export.zip", "w") as z:
            z.writestr("apple_health_export/Export.xml", "<x/>")
        with mock.patch.object(G, "apple_importieren", return_value={"export_vom": "2026-03-01"}):
            self.assertTrue(B.apple(downloads))
        with mock.patch.object(G, "apple_importieren", side_effect=H.Datenfehler("älter")):
            self.assertFalse(B.apple(downloads))


if __name__ == "__main__":
    unittest.main()
