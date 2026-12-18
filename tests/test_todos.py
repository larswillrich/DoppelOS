"""Eigene To-do-Liste mit erfundenen Punkten."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import datetime, json, os, sqlite3, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "wissen"))
import todos as A  # noqa: E402


class Todos(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for k, v in {"DB": d.name + "/lokal/t.sqlite", "SYSTEM": d.name, "SICHERUNG": d.name + "/Todos/todos.json"}.items():
            p = mock.patch.object(A, k, v)
            p.start()
            self.addCleanup(p.stop)

    def test_reihenfolge_und_filter(self):
        self.assertEqual(A.liste(), [])
        a = A.anlegen("Ohne Datum")
        b = A.anlegen("Später", faellig="2026-02-01")
        c = A.anlegen("Bald", wer="claude", faellig="2026-01-05")
        d = A.anlegen("Frage", wer="claude")
        A.aendern(d["id"], status="rueckfrage", ergebnis="Welche Farbe?")
        l = A.liste(heute=datetime.date(2026, 1, 6))
        self.assertEqual([t["id"] for t in l], [d["id"], c["id"], b["id"], a["id"]])
        self.assertEqual(l[1]["tage"], -1)
        self.assertEqual(len(A.liste(wer="claude")), 2)

    def test_erledigen_und_wieder_oeffnen(self):
        id = A.anlegen("Test")["id"]
        self.assertTrue(A.aendern(id, status="erledigt", ergebnis="Gemacht")["erledigt_am"])
        self.assertEqual(A.liste(), [])
        self.assertEqual(A.liste(mit_erledigten=True)[0]["ergebnis"], "Gemacht")
        self.assertIsNone(A.aendern(id, status="offen")["erledigt_am"])

    def test_rueckfrage_beantworten(self):
        id = A.anlegen("Test", notiz="Kontext", wer="claude")["id"]
        with self.assertRaises(A.Datenfehler):
            A.antworten(id, "zu früh")
        A.aendern(id, status="rueckfrage", ergebnis="Welche Farbe?")
        t = A.antworten(id, "Blau")
        self.assertEqual((t["status"], t["wer"], t["ergebnis"]), ("offen", "claude", None))
        self.assertEqual(t["notiz"], "Kontext\nRückfrage: Welche Farbe?\nAntwort von Lea: Blau")

    def test_ungueltiges(self):
        for falsch in ({"titel": " "}, {"titel": "x", "wer": "du"}, {"titel": "x", "faellig": "2026-02-30"}, {"titel": "x", "faellig": "morgen"}, {"titel": 3}):
            with self.assertRaises(A.Datenfehler):
                A.anlegen(**falsch)
        with self.assertRaises(A.Datenfehler):
            A.aendern(99, titel="x")
        with self.assertRaises(A.Datenfehler):
            A.aendern(A.anlegen("x")["id"], id2="5")

    def test_sicherung_und_wiederherstellung(self):
        id = A.anlegen("Bleibt")["id"]
        with open(A.SICHERUNG, encoding="utf-8") as f:
            self.assertEqual(json.load(f)[0]["titel"], "Bleibt")
        os.unlink(A.DB)
        self.assertEqual(A.liste()[0]["titel"], "Bleibt")
        self.assertGreater(A.anlegen("Neu")["id"], id)

    def test_ohne_drive_bleibt_gespeichert(self):
        with mock.patch.object(A, "SYSTEM", "/gibt/es/nicht"), mock.patch("sys.stderr"):
            A.anlegen("Offline")
        self.assertEqual(A.liste()[0]["titel"], "Offline")


    def test_uebernommene_frist_zieht_in_beide_richtungen_nach(self):
        import graph as G
        db = sqlite3.connect(":memory:")
        db.executescript("""CREATE TABLE docs(id INTEGER PRIMARY KEY, path TEXT);
          CREATE TABLE g_fristen(id INTEGER PRIMARY KEY, doc_id INT, beschreibung TEXT, datum TEXT, betrag TEXT, status TEXT, erledigt_am TEXT, notiz TEXT);
          INSERT INTO docs VALUES(1, 'x/Brief.pdf');
          INSERT INTO g_fristen VALUES(7, 1, 'Formular zurücksenden', '2026-03-01', 'CHF 10', 'offen', NULL, NULL);
          INSERT INTO g_fristen VALUES(8, 1, 'Velo putzen', NULL, NULL, 'offen', NULL, NULL);""")
        status = lambda fid: db.execute("SELECT status FROM g_fristen WHERE id=?", (fid,)).fetchone()[0]
        t = A.uebernehmen(db, 7)
        self.assertEqual((t["faellig"], t["notiz"]), ("2026-03-01", "Betrag: CHF 10\nQuelle: x/Brief.pdf"))
        with self.assertRaises(A.Datenfehler):
            A.uebernehmen(db, 7)
        db.execute("UPDATE g_fristen SET id=70 WHERE id=7")      # neu gelesenes Dokument: neue id
        self.assertTrue(A.frist_nachziehen(db, A.aendern(t["id"], status="erledigt")))
        self.assertEqual((status(70), status(8)), ("erledigt", "offen"))
        A.frist_nachziehen(db, A.aendern(t["id"], status="offen"))
        self.assertEqual(status(70), "offen")
        G.set_frist_status(db, 70, "verworfen")
        A.von_frist(db, 70, "verworfen")
        self.assertEqual(A.liste(mit_erledigten=True)[0]["status"], "verworfen")
        A.von_frist(db, 8, "erledigt")      # nicht übernommen: nichts passiert
        self.assertEqual(len(A.liste(mit_erledigten=True)), 1)


if __name__ == "__main__":
    unittest.main()
