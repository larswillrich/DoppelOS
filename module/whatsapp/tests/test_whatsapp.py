"""WhatsApp-Brücke ohne Netz und ohne echte Nachrichten: falsches Programm, erfundene Datenbank."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import os, signal, sqlite3, stat, subprocess, sys, tempfile, time, unittest
from unittest import mock

MODUL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, MODUL)
import bruecke as B  # noqa: E402


class Protokoll(unittest.TestCase):
    def test_keine_inhalte(self):
        for z in ("[2026-12-01 10:00:00] ← 41790000000: Hallo Nora", "10:00:00.123 [Client INFO] Updating chat name: Nora Muster",
                  "10:00:00.123 [Client DEBUG] Emitting QR code 2@abc", "Hallo", ""):
            self.assertIsNone(B.protokollzeile(z), z)

    def test_warnung_ohne_nummer(self):
        z = B.protokollzeile("\x1b[33m10:00:00.123 [Client WARN] Failed for 41790000000@s.whatsapp.net\x1b[0m\n")
        self.assertEqual(z, "10:00:00.123 [Client WARN] Failed for …@s.whatsapp.net")


class Status(unittest.TestCase):
    def test_umfang(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(B, "SPEICHER", t):
            self.assertEqual(B.umfang()["chats"], 0)
            db = sqlite3.connect(os.path.join(t, "messages.db"))
            db.executescript("CREATE TABLE chats(jid); CREATE TABLE messages(id, timestamp); INSERT INTO chats VALUES('a');"
                             "INSERT INTO messages VALUES(1,'2026-12-01 10:00:00+01:00'),(2,'2026-12-02 11:30:00+01:00');")
            db.close()
            self.assertEqual(B.umfang(), {"chats": 1, "nachrichten": 2, "neueste": "2026-12-02 11:30"})

    def test_zustaende(self):
        leer = {"chats": 0, "nachrichten": 0, "neueste": ""}
        with mock.patch.object(B, "umfang", lambda: leer), mock.patch.object(B, "qr_bild", lambda c: "bild:" + c):
            with mock.patch.object(B, "installiert", lambda: False):
                self.assertEqual(B.status()["zustand"], "fehlt")
            with mock.patch.object(B, "installiert", lambda: True):
                for antwort, zustand, qr in ((None, "aus", ""), ({"state": "connected", "paired": True}, "connected", ""),
                                             ({"state": "pairing", "paired": False, "qrCode": "x"}, "pairing", "bild:x"),
                                             ({"state": "error", "paired": False}, "abgelaufen", ""), ({"state": "error", "paired": True}, "error", "")):
                    with mock.patch.object(B, "anfrage", lambda *a, w=antwort: w):
                        s = B.status()
                        self.assertEqual((s["zustand"], s["qr"]), (zustand, qr))


class Dienst(unittest.TestCase):
    def test_beendet_die_bruecke_mit(self):
        with tempfile.TemporaryDirectory() as t:
            for datei, inhalt in (("whatsapp-bridge/whatsapp-bridge", "#!/bin/sh\necho $$ > pid\necho 'geheimer Text'\nexec sleep 60\n"),
                                  ("whatsapp-mcp-server/.venv/bin/python", "#!/bin/sh\n")):
                p = os.path.join(t, datei)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(inhalt)
                os.chmod(p, stat.S_IRWXU)
            d = subprocess.Popen([sys.executable, "-u", os.path.join(MODUL, "bruecke.py")], env={**os.environ, "DOPPELOS_WHATSAPP": t},
                                 stdout=subprocess.PIPE, text=True)
            pid_datei = os.path.join(t, "whatsapp-bridge/pid")
            for _ in range(100):
                if os.path.exists(pid_datei) and os.path.getsize(pid_datei):
                    break
                time.sleep(0.05)
            with open(pid_datei, encoding="utf-8") as f:
                kind = int(f.read())
            d.send_signal(signal.SIGTERM)
            aus, _ = d.communicate(timeout=10)
            self.assertEqual(d.returncode, 0)
            self.assertNotIn("geheim", aus)
            with self.assertRaises(ProcessLookupError):
                os.kill(kind, 0)


if __name__ == "__main__":
    unittest.main()
