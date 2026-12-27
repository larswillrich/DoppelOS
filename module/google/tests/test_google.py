"""Gmail-Abruf und MCP "google" ohne Netz: erfundene Mails, falscher Google-Zugang."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import base64, email, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # Modulordner; Kern und anschluesse/ hängt umgebung.py ein
import google_mcp as S  # noqa: E402
import mail_abruf as M  # noqa: E402


def mail(mid, betreff):
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = "a@example.com", "b@example.com", betreff, mid
    m["Date"] = "Tue, 01 Dec 2026 10:00:00 +0100"
    m.set_content("Text")
    m.add_attachment(b"%PDF-1.4 test", maintype="application", subtype="pdf", filename="Police.pdf")
    return m.as_bytes()


class Falsch:
    mails = {"c3": mail("<neu@x>", "Neu"), "b2": mail("<alt@x>", "Alt")}
    geladen = []

    def __init__(self, *a): pass
    def konto(self): return "b@example.com"
    def suchen(self, q, hoechstens=None): return list(self.mails)
    def kopf(self, i, *f): return {"message-id": {"c3": "<neu@x>", "b2": "<alt@x>"}[i]}, {}

    def roh(self, i):
        self.geladen.append(i)
        return self.mails[i], {}


class Abruf(unittest.TestCase):
    def test_wechsel_von_imap(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(
                M, DRIVE=d, ZIEL=d + "/scanned", MAIL_DIR=d, STATUS=d + "/s.json", LOG=d + "/l.csv",
                pruefen=lambda mails, streng: {u: (True, "x") for u, _ in mails}), \
                mock.patch.object(M.google_api, "Google", Falsch):
            M.status_speichern({"konto": "b@example.com", "erledigt": ["17"], "uidvalidity": "1", "message_ids": ["<alt@x>"]})
            self.assertEqual(M.abrufen(10, False, "2026/11/12"), 0)
            st = M.status_laden()
            self.assertEqual(Falsch.geladen, ["c3"])                       # Bekanntes wird nicht geladen
            self.assertEqual(st["gmail_ids"], ["b2", "c3"])
            self.assertEqual(st["message_ids"], ["<alt@x>", "<neu@x>"])
            self.assertNotIn("erledigt", st)
            self.assertEqual(len(os.listdir(d + "/scanned")), 2)           # .eml und PDF
            self.assertEqual(M.abrufen(10, False, "2026/11/12"), 0)
            self.assertEqual(Falsch.geladen, ["c3"])


class Zugaenge(unittest.TestCase):
    def test_kontakte_getrennt(self):
        A = S.A
        self.assertIn(A._S + "contacts", A.RECHTE["kontakte"])
        self.assertNotIn(A._S + "contacts", A.RECHTE["voll"])            # der MCP-Server darf Kontakte nur lesen
        self.assertFalse(any("gmail" in r for r in A.RECHTE["kontakte"]))

    def test_adresse_ohne_gmail(self):
        A = S.A
        antwort = {A.KONTO_URL: {"email": "b@example.com"}, A.GMAIL + "/profile": {"emailAddress": "a@example.com"}}
        self.assertEqual(A._adresse("kontakte", antwort.get), "b@example.com")
        self.assertEqual(A._adresse("voll", antwort.get), "a@example.com")


class Mcp(unittest.TestCase):
    def test_antwort(self):
        k = {"message-id": "<a@x>", "subject": "Frage", "from": "a@example.com"}
        with mock.patch.object(S.g, "kopf", return_value=(k, {"threadId": "t1"})):
            n, info = S._nachricht("", "", "Grüezi", "", "", "m1", None)
        m = email.message_from_bytes(base64.urlsafe_b64decode(n["raw"]))
        self.assertEqual((n["threadId"], m["In-Reply-To"], info["an"], info["betreff"]), ("t1", "<a@x>", "a@example.com", "Re: Frage"))

    def test_anhang_nur_aus_drive(self):
        with self.assertRaises(ValueError):
            S._nachricht("a@example.com", "x", "y", "", "", "", ["../../../../etc/hosts"])

    def test_ganztaegig(self):
        self.assertEqual(S._zeit("2026-12-31", True)["date"], "2027-01-01")
        self.assertEqual(S._zeit("2026-12-15T14:00")["timeZone"], "Europe/Zurich")


if __name__ == "__main__":
    unittest.main()
