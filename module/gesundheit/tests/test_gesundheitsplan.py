"""Gesundheitsplan mit erfundenen Punkten."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import datetime, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # Modulordner; Kern und anschluesse/ hängt umgebung.py ein
import gesundheit as H  # noqa: E402
import gesundheitsplan as P  # noqa: E402

D = datetime.date
PUNKTE = [{"schluessel": "woche", "titel": "Messwoche", "art": "messen", "faellig": "2026-01-05", "dauer": 7, "intervall": "3m", "messung": "blutdruck", "schritte": ["a", "b"]},
          {"schluessel": "kauf", "titel": "Testkauf", "art": "geraet", "faellig": "2026-01-10", "schritte": ["x"]}]


class Plan(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        p = mock.patch.object(H, "DB", self.d.name + "/g.sqlite")
        p.start()
        self.addCleanup(p.stop)
        P.einlesen(PUNKTE)

    def punkt(self, s, heute=D(2026, 1, 1)):
        return next(p for p in P.plan(heute)["punkte"] if p["schluessel"] == s)

    def test_intervall(self):
        self.assertEqual(P.weiter(D(2026, 11, 30), "3m"), D(2027, 2, 28))
        self.assertEqual(P.weiter(D(2026, 12, 28), "7t"), D(2027, 1, 4))
        with self.assertRaises(H.Datenfehler):
            P.weiter(D(2026, 1, 1), "0m")

    def test_stand(self):
        self.assertEqual([self.punkt("woche", D(2026, 1, t))["stand"] for t in (1, 5, 11, 12)], ["bald", "jetzt", "jetzt", "ueberfaellig"])
        self.assertEqual(self.punkt("woche")["spaeter"], ["2026-04-05", "2026-07-05", "2026-10-05"])

    def test_erledigen_und_zurueck(self):
        P.aendern({"schluessel": "woche", "was": "schritt", "schritt": "a", "an": True})
        P.aendern({"schluessel": "woche", "was": "termin", "datum": "2026-01-06"})
        P.aendern({"schluessel": "woche", "was": "erledigt"}, D(2026, 2, 10))       # verspätet: ab dem Erledigen zählen
        p = self.punkt("woche")
        self.assertEqual((p["faellig"], p["fest"], [s["an"] for s in p["schritte"]], p["verlauf"]), ("2026-05-10", False, [False, False], ["2026-02-10"]))
        P.einlesen(PUNKTE)
        self.assertEqual(self.punkt("woche")["faellig"], "2026-05-10")                # erneutes Einlesen setzt nichts zurück
        P.aendern({"schluessel": "woche", "was": "zurueck"})
        p = self.punkt("woche")
        self.assertEqual((p["faellig"], p["fest"], [s["an"] for s in p["schritte"]]), ("2026-01-06", True, [True, False]))

    def test_einmalig(self):
        P.aendern({"schluessel": "kauf", "was": "schritt", "schritt": "x", "an": True})
        P.aendern({"schluessel": "kauf", "was": "erledigt"}, D(2026, 1, 3))
        p = self.punkt("kauf")
        self.assertEqual((p["stand"], p["schritte"][0]["an"], p["spaeter"]), ("erledigt", True, []))
        with self.assertRaises(H.Datenfehler):
            P.aendern({"schluessel": "kauf", "was": "erledigt"})

    def test_ungueltig(self):
        for d in ({"schluessel": "nix", "was": "erledigt"}, {"schluessel": "kauf", "was": "weg"}, {"schluessel": "kauf", "was": "schritt", "schritt": "y", "an": True},
                  {"schluessel": "kauf", "was": "termin", "datum": "bald"}, {"schluessel": "kauf", "was": "zurueck"}):
            with self.assertRaises(H.Datenfehler):
                P.aendern(d)

    def test_messungen_zaehlen(self):
        db = H._schreiben()
        with db:
            db.execute("INSERT INTO quellen(id,schluessel,titel,geprueft) VALUES(1,'t','T','geraet')")
            db.executemany("INSERT INTO geraetewerte VALUES('rr_sys',?,120,'X',1)", [("2026-01-04T08:00",), ("2026-01-05T08:00",), ("2026-01-11T20:00",)])
        db.close()
        self.assertEqual((self.punkt("woche")["gemessen"], self.punkt("woche")["soll"]), (2, 28))


if __name__ == "__main__":
    unittest.main()
