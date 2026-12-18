"""Beide Sprachen vollständig: Leitstand auf Englisch (leitstand/static/sprache-en.js), Finanzseiten auf Deutsch
(module/finanzen/dienst/static/sprache-de.js), mit den Wörterbüchern der Module. Jeder feste Text braucht eine Übersetzung."""
import os, shutil, subprocess, unittest

HIER = os.path.dirname(os.path.abspath(__file__))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Sprache(unittest.TestCase):
    def pruefe(self, skript):
        r = subprocess.run(["node", os.path.join(HIER, skript)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, "\n" + r.stderr)

    def test_leitstand_auf_englisch(self):
        self.pruefe("sprache_pruefen.mjs")

    def test_finanzen_auf_deutsch(self):
        self.pruefe("finanzsprache_pruefen.mjs")


if __name__ == "__main__":
    unittest.main()
