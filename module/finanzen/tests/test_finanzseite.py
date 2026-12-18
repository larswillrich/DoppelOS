"""Finanzen im Leitstand: Beide Seiten müssen dieselben Bereiche, Adressen und Farben kennen."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import re, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
LEITSTAND = REPO / "leitstand/static"
FINANZEN = REPO / "module/finanzen/dienst/static"


class Finanzseite(unittest.TestCase):
    def test_gleiche_bereiche(self):
        hier = {pfad: i for i, pfad in re.findall(r'id: "(\w+)".*?pfad: "([^"]+)"', (REPO / "module/finanzen/leitstand/finanzseite.js").read_text().replace("}, {", "},\n{"))}
        zeile = re.search(r"const SECTION = \{(.*?)\};", (FINANZEN / "nav.js").read_text()).group(1)
        self.assertEqual(hier, dict(re.findall(r'"([^"]+)": "(\w+)"', zeile)))
        self.assertEqual(len(hier), 5)

    def test_rahmen_erlaubt(self):
        self.assertIn("frame-src 'self' http://127.0.0.1:{finanzen}", (REPO / "leitstand/server.py").read_text())
        self.assertIn("frame-ancestors http://127.0.0.1:{port}", (REPO / "module/finanzen/dienst/app/main.py").read_text())

    def test_farben_nur_an_einer_stelle(self):
        self.assertIn("--akzent:", (LEITSTAND / "design.css").read_text())
        for datei in (LEITSTAND / "style.css", FINANZEN / "styles.css"):
            text = datei.read_text()
            self.assertTrue(text.startswith("@import url("), datei.name)
            self.assertNotRegex(text, r"--(akzent|seite|flaeche|tinte):", datei.name)


if __name__ == "__main__":
    unittest.main()
