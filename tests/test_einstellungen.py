"""Einstellungen, Einrichtung eines neuen Computers und Abholordner, mit einem erfundenen Benutzer in einem leeren Benutzerordner."""
import umgebung  # noqa: F401
import copy, json, os, shutil, sqlite3, sys, tempfile, time, unittest
from unittest import mock

import einrichtung
import mcp_liste
import einstellungen as E

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../scan_sortierer"))
import ordner_holen as H  # noqa: E402


class MitHeim(unittest.TestCase):
    def setUp(self):
        self.heim = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.heim)
        p = mock.patch.dict(os.environ, {"HOME": self.heim})
        p.start()
        self.addCleanup(p.stop)
        d = mock.patch.object(E, "DATEI", os.path.join(self.heim, ".local/share/doppelos/einstellungen.json"))
        d.start()
        self.addCleanup(d.stop)

    def werte(self, **neu):
        e = copy.deepcopy(E.STANDARD)
        e["eingerichtet"], e["profil"]["name"] = True, "Lea-Marie Muster"
        for k, v in neu.items():
            e[k].update(v) if isinstance(v, dict) else e.__setitem__(k, v)
        return e


class Einstellungen(MitHeim):
    def test_speichern_und_laden(self):
        self.assertFalse(E.laden()["eingerichtet"])
        E.speichern(self.werte())
        e = E.laden()
        self.assertEqual(e["profil"]["rufname"], "Lea")
        self.assertEqual(os.stat(E.DATEI).st_mode & 0o777, 0o600)

    def test_kaputte_datei_ist_ein_fehler(self):
        E.speichern(self.werte())
        with open(E.DATEI, "w") as f:
            f.write("{kaputt")
        with self.assertRaises(E.Datenfehler):
            E.laden()

    def test_gefaehrliche_ordner(self):
        for o in ("~", "/", "~/Library", "~/.ssh", "/usr/local", "~/DoppelOS-Ablage/Input", "~/.local/share"):
            with self.subTest(o), self.assertRaises(E.Datenfehler):
                E.pruefen(self.werte(abholen=[{"ordner": o, "an": True}]))
        for neu in ({"ablage": {"ordner": "~"}}, {"daten": {"wissen": "~/DoppelOS-Ablage/wissen"}}, {"daten": {"wissen": "~/Library/Mobile Documents/x"}},
                    {"ablage": {"bereiche": []}}, {"ablage": {"bereiche": ["Input"]}}, {"ablage": {"bereiche": ["../weg"]}}):
            with self.subTest(neu), self.assertRaises(E.Datenfehler):
                E.pruefen(self.werte(**neu))

    def test_neustart_nur_bei_ordnern_und_namen(self):
        a = E.pruefen(self.werte())
        self.assertEqual(E.stand(a), E.stand({**a, "sprache": "en"}))
        self.assertNotEqual(E.stand(a), E.stand(E.pruefen(self.werte(ablage={"eingang": "Neu"}))))


    def test_app_und_module(self):
        e = E.speichern(self.werte(app={"name": " Lea  OS "}, module={"finanzen": False}))
        self.assertEqual((e["app"]["name"], e["app"]["kennung"], e["module"]["finanzen"], e["module"]["gesundheit"]), ("Lea OS", "local.doppelos", False, True))
        for neu in ({"app": {"name": "a/b"}}, {"app": {"name": "<b>"}}, {"app": {"name": "x" * 25}}, {"app": {"kennung": "ohnepunkt"}}, {"app": {"kennung": "a.$(b)"}}):
            with self.subTest(neu), self.assertRaises(E.Datenfehler):
                E.pruefen(self.werte(**neu))
        self.assertEqual(E.persoenlich("Noras Liste von Nora", e), "Leas Liste von Lea")


class Einrichtung(MitHeim):
    def test_anlegen_laesst_vorhandenes_in_ruhe(self):
        e = E.speichern(self.werte(ablage={"bereiche": ["personal", "Verein"]}))
        wurzel = E.voll(e["ablage"]["ordner"])
        os.makedirs(os.path.join(wurzel, "personal/Meins"))
        with open(os.path.join(wurzel, "CLAUDE.md"), "w") as f:
            f.write("eigene Datei")
        neu = einrichtung.anlegen(e)
        self.assertNotIn(".claude/CLAUDE.md", neu)
        self.assertIn("Verein/00_Inbox", neu)
        self.assertEqual(os.listdir(os.path.join(wurzel, "personal")), ["Meins"])
        with open(os.path.join(wurzel, "CLAUDE.md")) as f:
            self.assertEqual(f.read(), "eigene Datei")
        with open(os.path.join(wurzel, "_System/Scan-Sortierer/Ablage-Regeln.md"), encoding="utf-8") as f:
            regeln = f.read()
        self.assertNotIn("{{", regeln)
        self.assertIn("`personal/` oder `Verein/`", regeln)
        with open(os.path.join(wurzel, ".mcp.json")) as f:
            self.assertEqual(list(json.load(f)["mcpServers"]), ["wissen"])
        self.assertEqual(einrichtung.fehlt(e), [])

    def test_anweisungen_liegen_versteckt(self):
        e = E.speichern(self.werte())
        wurzel = E.voll(e["ablage"]["ordner"])
        self.assertIn(".claude/CLAUDE.md", einrichtung.anlegen(e))
        self.assertTrue(os.path.isfile(os.path.join(wurzel, ".claude/CLAUDE.md")))
        self.assertFalse(os.path.exists(os.path.join(wurzel, "CLAUDE.md")))
        self.assertEqual(einrichtung.fehlt(e), [])

    def test_vorlagen_ohne_persoenliches(self):
        for n in os.listdir(einrichtung.VORLAGEN):
            with open(os.path.join(einrichtung.VORLAGEN, n), encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"DoppelOS|Nora\b")

    def test_wissen_umziehen(self):
        os.makedirs(self.heim + "/a")
        with sqlite3.connect(self.heim + "/a/index.sqlite") as db:
            db.execute("CREATE TABLE t(x)")
            db.execute("INSERT INTO t VALUES(7)")
        db.close()
        self.assertTrue(einrichtung.wissen_umziehen("~/a", "~/b"))
        db = sqlite3.connect(self.heim + "/b/index.sqlite")
        self.assertEqual(db.execute("SELECT x FROM t").fetchone(), (7,))
        db.close()
        self.assertTrue(os.path.exists(self.heim + "/a/index.sqlite"))
        self.assertFalse(einrichtung.wissen_umziehen("~/a", "~/b"))       # dort liegt schon eine


class McpServer(MitHeim):
    def setUp(self):
        super().setUp()
        self.e = E.speichern(self.werte())
        self.wurzel = E.voll(self.e["ablage"]["ordner"])
        einrichtung.anlegen(self.e)
        self.schalter = os.path.join(self.wurzel, ".claude/settings.local.json")
        os.makedirs(os.path.dirname(self.schalter), exist_ok=True)
        self.json(self.schalter, {"permissions": {"ask": ["x"]}, "deniedMcpServers": [{"serverCommand": ["fremd"]}]})
        self.claude = os.path.join(self.heim, ".claude.json")
        self.json(self.claude, {"mcpServers": {"fremd": {"command": "node"}}, "projects": {self.wurzel: {"mcpServers": {"google": {}}}}})
        p = mock.patch.object(mcp_liste, "EIGENE", {n: (sys.executable, __file__, z) for n, (_, _, z) in mcp_liste.EIGENE.items()})
        p.start()
        self.addCleanup(p.stop)

    def json(self, pfad, neu=None):
        if neu is not None:
            with open(pfad, "w") as f:
                json.dump(neu, f)
        with open(pfad) as f:
            return json.load(f)

    def stand(self):
        return {x["name"]: (x["ort"], x["an"]) for x in mcp_liste.liste(self.e)}

    def test_liste(self):
        self.assertEqual(self.stand(), {"wissen": ("ordner", True), "finanzen": ("", False), "gesundheit": ("", False), "google": ("ordner", True),
                                        "karriere": ("", False), "tesla": ("", False), "fremd": ("alle", True)})

    def test_schalten_bleibt_im_ordner(self):
        vorher = self.json(self.claude)
        for n in ("wissen", "google", "fremd"):
            mcp_liste.schalten(self.e, n, False)
            self.assertFalse(self.stand()[n][1])
        self.assertIn("wissen", self.json(self.wurzel + "/.mcp.json")["mcpServers"])
        self.e["module"]["mobilitaet"] = True
        for n in ("wissen", "google", "fremd", "tesla"):
            mcp_liste.schalten(self.e, n, True)
            self.assertTrue(self.stand()[n][1])
        self.assertEqual(sorted(self.json(self.wurzel + "/.mcp.json")["mcpServers"]), ["tesla", "wissen"])
        self.assertEqual(self.json(self.schalter), {"permissions": {"ask": ["x"]}, "deniedMcpServers": [{"serverCommand": ["fremd"]}],
                                                    "enabledMcpjsonServers": ["wissen", "tesla"]})
        self.assertEqual(self.json(self.claude), vorher)

    def test_fehler(self):
        with self.assertRaises(E.Datenfehler):
            mcp_liste.schalten(self.e, "gibt es nicht", True)
        with open(self.schalter, "w") as f:
            f.write("{kaputt")
        with self.assertRaises(E.Datenfehler):
            mcp_liste.schalten(self.e, "wissen", False)
        with open(self.schalter) as f:
            self.assertEqual(f.read(), "{kaputt")


class Abholen(MitHeim):
    def test_holt_aus_mehreren_ordnern(self):
        ziel = self.heim + "/Ablage/Input"
        alt = time.time() - 3600
        for p in ("Downloads/a.pdf", "Downloads/neu.pdf.crdownload", "Scans/x/a.pdf", "Scans/App.dmg"):
            os.makedirs(os.path.dirname(f"{self.heim}/{p}"), exist_ok=True)
            with open(f"{self.heim}/{p}", "w") as f:
                f.write(p)
            os.utime(f"{self.heim}/{p}", (alt, alt))
        with mock.patch.object(H, "INPUT", ziel), mock.patch("builtins.print"):
            for q in ("Downloads", "Scans", "gibt-es-nicht"):
                H.holen(f"{self.heim}/{q}")
        self.assertEqual(sorted(os.path.relpath(os.path.join(d, f), ziel) for d, _, fs in os.walk(ziel) for f in fs), ["a.pdf", "x/a.pdf"])
        self.assertEqual(os.listdir(self.heim + "/Downloads"), ["neu.pdf.crdownload"])
        self.assertEqual(os.listdir(self.heim + "/Scans"), ["App.dmg"])


if __name__ == "__main__":
    unittest.main()


class Region(MitHeim):
    def test_land_aus_wohnort_und_paket(self):
        r = E.region(self.werte(profil={"name": "Lea-Marie Muster", "ort": "Bern, Schweiz"}))
        self.assertEqual((r["land"], r["waehrung"], r["zeitzone"], r["zahlenformat"]), ("ch", "CHF", "Europe/Zurich", "de-CH"))

    def test_gewaehltes_land_und_eigene_werte(self):
        r = E.region(self.werte(region={"land": "de", "waehrung": "", "zeitzone": "", "zahlenformat": "en-GB", "weitere": ["ch", "xx"]}))
        self.assertEqual((r["land"], r["waehrung"], r["zahlenformat"], r["weitere"]), ("de", "EUR", "en-GB", ["ch"]))

    def test_gespeichert_wird_nur_die_wahl(self):
        E.speichern(self.werte(region={"land": "at"}))
        self.assertEqual(E.laden()["region"]["waehrung"], "")
        self.assertEqual(E.region()["waehrung"], "EUR")

    def test_fehler(self):
        for falsch in ({"land": "zz"}, {"waehrung": "Franken"}, {"zeitzone": "Mond/Krater"}, {"zahlenformat": "schweiz"}):
            with self.assertRaises(E.Datenfehler):
                E.pruefen(self.werte(region=falsch))

    def test_landesbegriffe_im_graph(self):
        import pakete
        self.assertIn("pensionskasse", pakete.begriffe("je_person", ["ch"]))
        self.assertNotIn("pensionskasse", pakete.begriffe("je_person", ["de"]))
        self.assertEqual(pakete.begriffe("dauer", []), "")
        for k, p in pakete.laender().items():
            self.assertEqual(p["land"], k)
            self.assertTrue({"waehrung", "zeitzone", "zahlenformat", "name", "begriffe"} <= set(p))
