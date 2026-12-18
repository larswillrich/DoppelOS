"""Signalnetz mit erfundenen Einträgen."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import copy, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # Modulordner; Kern und anschluesse/ hängt umgebung.py ein
import gesundheit as H  # noqa: E402
import gesundheitssignale as S  # noqa: E402

NETZ = {"geraete": [{"schluessel": "uhr", "titel": "Uhr"}],
        "signale": [{"schluessel": "a", "titel": "A", "warum": "W", "geraete": {"uhr": "apple"}, "werte": ["g:rr_sys", "l:ldl", "e:ekg", "t:Test"]},
                    {"schluessel": "b", "titel": "B", "warum": "W", "geraete": {"uhr": "hand"}}],
        "ergebnisse": [{"schluessel": "x", "titel": "X", "haupt": ["a"], "dazu": ["b"], "kombination": "K"}]}


class Signale(unittest.TestCase):
    def test_einlesen(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(H, "DB", d + "/g.sqlite"):
            self.assertIsNone(S.signale())
            self.assertEqual(S.einlesen(NETZ), {"geraete": 1, "signale": 2, "ergebnisse": 1})
            n = S.signale()
            self.assertEqual((n["ergebnisse"], n["namen"]["l:ldl"], n["namen"]["e:ekg"], n["namen"]["t:Test"]), (NETZ["ergebnisse"], "LDL-Cholesterin", "EKG", "Test"))
            for aendern in (lambda x: x["signale"][0].update(geraete={"fehlt": "apple"}), lambda x: x["signale"][0].update(geraete={"uhr": "?"}), lambda x: x["signale"][0].update(werte=["g:fehlt"]),
                            lambda x: x["ergebnisse"][0].update(haupt=["fehlt"]), lambda x: x["ergebnisse"][0].update(dazu=["a"]), lambda x: x["ergebnisse"][0].update(haupt=[]),
                            lambda x: x["geraete"][0].update(fremd=1), lambda x: x["signale"][1].update(schluessel="a"), lambda x: x.pop("geraete")):
                falsch = copy.deepcopy(NETZ)
                aendern(falsch)
                with self.assertRaises(H.Datenfehler):
                    S.einlesen(falsch)
            self.assertEqual(S.signale(), n)       # Fehler lassen das Netz stehen


if __name__ == "__main__":
    unittest.main()
