"""Module (wissen/module.py): Beschreibungen gültig, Kern läuft ohne Module, alte Einstellungen werden übernommen.
Lädt ausserdem die Tests der Module (module/<id>/tests/), damit `unittest discover -s tests` alles prüft."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import json, os, subprocess, sys, tempfile, unittest

import einstellungen as E
import module as M

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HAKEN = set(M.HAKEN)


def load_tests(loader, tests, muster):
    """Die Tests jedes Moduls zusätzlich zu denen des Kerns (ihre Ordner heissen alle tests/: je eigener Lauf)."""
    for m in M.alle():
        ordner = m.pfad("tests")
        if os.path.isdir(ordner):
            tests.addTests(loader.discover(ordner, pattern=muster or "test*.py", top_level_dir=ordner))
    return tests


class Beschreibungen(unittest.TestCase):
    def test_felder_und_dateien(self):
        ids = {m.id for m in M.alle()}
        self.assertTrue({"finanzen", "gesundheit", "google", "karriere", "mobilitaet"} <= ids)
        for m in M.alle():
            with self.subTest(modul=m.id):
                self.assertTrue(m.name and m.beschreibung and m.en.get("name"), "Name, Beschreibung und englischer Name")
                self.assertLessEqual(set(m.braucht) | set(m.optional), ids - {m.id})
                for s in m.mcp:
                    self.assertTrue(os.path.isfile(m.pfad(s["skript"])), s["name"])
                for s in m.leitstand.get("seiten", []):
                    self.assertTrue(os.path.isfile(m.pfad(s["skript"])), s["skript"])
                    self.assertTrue(s["skript"].startswith("leitstand/"))
                for c in m.leitstand.get("css", []):
                    self.assertTrue(os.path.isfile(m.pfad(c)), c)
                if m.leitstand.get("sprache_en"):
                    with open(m.pfad(m.leitstand["sprache_en"]), encoding="utf-8") as f:
                        self.assertIsInstance(json.load(f), dict)
                if m.ablauf.get("abruf"):
                    self.assertTrue(os.access(m.pfad(m.ablauf["abruf"]), os.X_OK))
                if m.haken:
                    h = M._laden(m)
                    unbekannt = {n for n in vars(h) if not n.startswith("_") and callable(getattr(h, n)) and n.islower()
                                 and getattr(getattr(h, n), "__module__", "") == h.__name__} - HAKEN
                    self.assertFalse(unbekannt, "Haken, die der Kern nicht kennt")

    def test_mcp_server_eindeutig(self):
        namen = [s["name"] for m in M.alle() for s in m.mcp]
        self.assertEqual(len(namen), len(set(namen)))
        self.assertNotIn("wissen", namen)

    def test_abhaengigkeit(self):
        e = E.laden()
        e["module"] = {m.id: True for m in M.alle()}
        e["module"]["finanzen"] = False
        an = {m.id for m in M.aktiv(e)}
        self.assertIn("karriere", an)             # Finanzen ist für Karriere nur optional
        self.assertNotIn("finanzen", an)
        self.assertIsNone(M.angebot("lohnverlauf", e))


class Neustart(unittest.TestCase):
    def test_nur_eigene(self):
        """Ein Dienst mit «nur_eigene» läuft weiter, wenn sich anderswo etwas ändert."""
        sys.path.insert(0, os.path.join(REPO, "menueleiste"))
        import dienste
        eigen, normal = {"modul": "whatsapp", "nur_eigene": True}, {"modul": "finanzen", "nur_eigene": False}
        self.assertFalse(dienste.restart_needed(eigen, {"wissen/graph.py", "app"}))
        self.assertTrue(dienste.restart_needed(eigen, {"module/whatsapp/bruecke.py"}))
        self.assertTrue(dienste.restart_needed(normal, {"wissen/graph.py"}))


class KernOhneModule(unittest.TestCase):
    def test_alles_aus(self):
        """Mit allen Modulen aus: keine Seiten, Dienste, Knöpfe, Abrufe; Kern-Skripte laufen trotzdem."""
        with tempfile.TemporaryDirectory() as t:
            datei = os.path.join(t, "einstellungen.json")
            with open(os.environ["DOPPELOS_EINSTELLUNGEN"], encoding="utf-8") as f:
                e = json.load(f)
            e["module"] = {m.id: False for m in M.alle()}
            with open(datei, "w", encoding="utf-8") as f:
                json.dump(e, f)
            umg = {**os.environ, "DOPPELOS_EINSTELLUNGEN": datei, "HOME": t}      # ohne eingetragene MCP-Server dieses Computers
            skript = """
import sys; sys.path.insert(0, "wissen")
import module as M, einstellungen as E, einrichtung, mcp_liste
e = E.laden()
assert M.aktiv(e) == [] and M.leitstand(e) == [] and M.dienste(e) == [] and M.menueleiste(e) == [], "Module an"
assert M.befehle("abruf", e) == [] and M.befehle("sicherung", e) == []
assert all(p["name"] not in ("Google-Zugang", "Finanz-App", "Tesla-Zugang") for p in einrichtung.pruefen(e))
assert [x["name"] for x in mcp_liste.liste(e) if x["zweck"]] == ["wissen"], mcp_liste.liste(e)
print("ok")
"""
            r = subprocess.run([sys.executable, "-c", skript], cwd=REPO, env=umg, capture_output=True, text=True, timeout=120)
            self.assertEqual(r.stdout.strip(), "ok", r.stderr)
            r = subprocess.run([sys.executable, "wissen/pfade.py"], cwd=REPO, env=umg, capture_output=True, text=True, timeout=60)
            self.assertIn("MIT_MAILS=0", r.stdout, r.stderr)
            self.assertIn("MIT_FINANZEN=0", r.stdout)
            self.assertIn("VENVS=()", r.stdout)


class Wissenspakete(unittest.TestCase):
    def test_themen(self):
        import pakete
        t = pakete.themen()
        self.assertEqual(len({p["bereich"] for p in t}), len(t))
        self.assertEqual(t[-1]["bereich"], "Sonstiges")            # nimmt auf, was sonst nirgends passt
        for p in t:
            with self.subTest(bereich=p["bereich"]):
                self.assertTrue(p["unter"])
                for art, unter in p.get("vertraege", {}).items():
                    self.assertIn(art, ("dauer", "einmalig"))
                    self.assertLessEqual(set(unter) - {"*"}, set(p["unter"]))
        self.assertFalse(pakete.vertragsbereiche("dauer") & pakete.vertragsbereiche("einmalig"))
        self.assertTrue(pakete.ablage_vorlage())

    def test_eigener_ordner_ersetzt_thema(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "themen"))
            with open(os.path.join(t, "themen", "x.json"), "w", encoding="utf-8") as f:
                json.dump({"bereich": "Sonstiges", "reihenfolge": 999, "unter": ["Sonstiges", "Eigenes"]}, f)
            skript = "import sys; sys.path.insert(0, 'wissen'); import pakete; print(pakete.ordnung()['Sonstiges'])"
            r = subprocess.run([sys.executable, "-c", skript], cwd=REPO, env={**os.environ, "DOPPELOS_PAKETE": t},
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.stdout.strip(), "['Sonstiges', 'Eigenes']", r.stderr)


class AlteEinstellungen(unittest.TestCase):
    def test_tesla_wird_mobilitaet(self):
        alt = {"module": {"finanzen": True, "gesundheit": False, "tesla": True}, "tesla_domain": "https://example.com/x"}
        neu = E.pruefen({**E.laden(), **alt})
        self.assertTrue(neu["module"]["mobilitaet"])
        self.assertFalse(neu["module"]["gesundheit"])
        self.assertNotIn("tesla", neu["module"])
        self.assertNotIn("tesla_domain", neu)
        self.assertEqual(neu["modul"]["mobilitaet"]["tesla_domain"], "example.com")


if __name__ == "__main__":
    unittest.main()
