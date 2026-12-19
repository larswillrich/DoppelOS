"""Ablagelauf für die Website (wissen/ablauf.py): Fortschritt, Restzeit und Start bei neuen Dateien. Alles erfunden."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import json, os, tempfile, time, unittest
from unittest import mock

import ablauf as A


class Ablauf(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = t.name
        for d in ("lokal", "Ablage/Input", "Ablage/scanned", "Downloads"):
            os.makedirs(f"{self.t}/{d}")
        for k, v in {"STATUS": f"{self.t}/lokal/s.json", "ANFRAGE": f"{self.t}/lokal/anfrage", "GESEHEN": f"{self.t}/lokal/gesehen.json",
                     "PROTOKOLL": f"{self.t}/protokoll.log", "DRIVE": f"{self.t}/Ablage", "EINGANG": "Input", "EINGAENGE": ["scanned"],
                     "EINSTELLUNGEN": {"eingerichtet": True, "abholen": [{"ordner": f"{self.t}/Downloads", "an": True}]}}.items():
            m = mock.patch.object(A, k, v)
            m.start()
            self.addCleanup(m.stop)

    def datei(self, name, alt=True):
        with open(f"{self.t}/{name}", "w") as f:
            f.write(name)
        if alt:
            os.utime(f"{self.t}/{name}", (time.time() - 300,) * 2)

    def status(self, **d):
        with open(A.STATUS, "w") as f:
            json.dump(d, f)

    def test_start_nur_bei_neuem(self):
        self.assertFalse(A.pruefen()["wartet"])
        self.datei("Downloads/Programm.dmg")
        self.datei("Downloads/frisch.pdf", alt=False)
        r = A.pruefen()
        self.assertEqual((r["wartet"], r["jung"]), (False, 1))
        self.datei("Downloads/Rechnung.pdf")
        r = A.pruefen()
        self.assertTrue(r["wartet"] and os.path.exists(A.ANFRAGE))
        self.assertEqual(r["dateien"], ["Rechnung.pdf"])
        os.remove(A.ANFRAGE)                                   # die App hat gestartet, die Datei blieb im Eingang liegen
        os.rename(f"{self.t}/Downloads/Rechnung.pdf", f"{self.t}/Ablage/Input/Rechnung.pdf")
        self.assertFalse(A.pruefen()["wartet"])
        self.datei("Ablage/scanned/Brief.eml")
        self.assertEqual(A.pruefen()["dateien"], ["Brief.eml"])

    def test_abbruch_wird_spaeter_wiederholt(self):
        self.datei("Downloads/Rechnung.pdf")
        A.pruefen()
        os.remove(A.ANFRAGE)
        for her, soll in ((60, False), (A.NOCHMAL + 60, True)):
            self.status(pid=1, start=1, ende=time.time() - her, meldung="Abgebrochen: Claude nicht erreichbar")
            self.assertEqual(A.pruefen()["wartet"], soll)

    def test_app_laeuft_nicht(self):
        self.datei("Downloads/Rechnung.pdf")
        A.pruefen()
        os.utime(A.ANFRAGE, (time.time() - 60,) * 2)
        self.assertTrue(A.stand()["app_fehlt"])
        self.assertTrue(A.pruefen()["wartet"])                 # nächster Versuch

    def test_fortschritt(self):
        with open(A.PROTOKOLL, "w") as f:
            f.write("".join(f"2026-01-01 10:00:00  ✔ Schritt {n}/4 X · fertig · {d}\n" for n, d in ((1, "10 s"), (2, "20 s"), (3, "30 s"), (4, "2 min 20 s"))))
        self.assertEqual(A.uebliche_dauer(), [10, 20, 30, 140])
        self.assertEqual(A.sekunden("1 h 03 min"), 3780)
        jetzt = time.time()
        self.status(pid=os.getpid(), start=jetzt - 80, ende=None, schritte={
            **{str(n): {"status": "ok", "text": "fertig", "dauer": "10 s", "t0": 1} for n in (1, 2, 3)}, "4": {"status": "laeuft", "t0": jetzt - 70}})
        s = A.stand()
        self.assertTrue(s["laeuft"])
        self.assertAlmostEqual(s["anteil"], (60 + 140 * 0.4) / 200, 2)
        self.assertAlmostEqual(s["rest"], 70, delta=2)
        self.assertFalse(A.pruefen()["wartet"])                # nie ein zweiter Lauf
        self.status(pid=os.getpid(), start=1, ende=None, schritte={"4": {"status": "laeuft", "t0": 1}})
        self.assertLess(A.stand()["anteil"], 1)


if __name__ == "__main__":
    unittest.main()
