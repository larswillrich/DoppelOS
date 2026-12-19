"""Neue Finanzdokumente im Ablagelauf (belege.py), ohne Modell und ohne Finanz-App. Alle Werte und Namen erfunden."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import belege as B  # noqa: E402


class Belege(unittest.TestCase):
    def test_welche_dateien(self):
        with tempfile.TemporaryDirectory() as t:
            for p in ("beruf/02_Employment/Muster AG/2026-03_Lohnabrechnung_Muster.pdf", "beruf/02_Employment/Muster AG/Vertrag.pdf",
                      "privat/02_Family/2026-03_Lohnabrechnung_Ben.pdf", "privat/04_Finance/Depot/2026-03-31_Depotauszug.pdf",
                      "privat/04_Finance/Archiv/alt.pdf", "privat/07_Pension/Ausweis.pdf", "privat/08_Health/Labor.pdf"):
                os.makedirs(os.path.dirname(f"{t}/{p}"), exist_ok=True)
                open(f"{t}/{p}", "w").close()
            with mock.patch.object(B, "DRIVE", t), mock.patch.object(B, "BEREICHE", ["privat", "beruf"]):
                self.assertEqual(list(B.dateien()), ["privat/04_Finance/Depot/2026-03-31_Depotauszug.pdf", "privat/07_Pension/Ausweis.pdf",
                                                     "beruf/02_Employment/Muster AG/2026-03_Lohnabrechnung_Muster.pdf"])
        self.assertTrue(B.bei_arbeitgeber("beruf/02_Employment/x.pdf"))
        self.assertFalse(B.bei_arbeitgeber("privat/04_Finance/x_Lohnabrechnung.pdf"))

    def test_nur_belegte_betraege(self):
        text = "Depotwert per 31.03.2026 CHF 12'345.60\nEUR 1.234,50  USD 2,000.00 Bestand 3 Stück 400.00, total 7 654.30."
        teil = lambda v, c="CHF": {"value": v, "currency": c}  # noqa: E731
        gut, hinweise = B.pruefen([{"asset_id": 1, "date": "2026-03-31", "parts": [teil(12345.6)], "holdings": [{"name": "X", **teil(400)}]},
                                   {"asset_id": 2, "date": "2026-03-31", "parts": [teil(1234.5, "EUR"), teil(2000, "USD")], "holdings": [{"name": "Y", **teil(8)}]},
                                   {"asset_id": 5, "date": "2026-03-31", "parts": [teil(7654.3)]},
                                   {"asset_id": 3, "date": "2026-03-31", "parts": [teil(12346)]}, {"asset_id": 4, "date": "2026-03-31", "parts": []}], text)
        self.assertEqual([(w["asset_id"], len(w["holdings"])) for w in gut], [(1, 1), (2, 0), (5, 0)])     # unbelegter Bestand fällt weg
        self.assertEqual(len(hinweise), 2)


if __name__ == "__main__":
    unittest.main()
