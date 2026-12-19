"""Lesefehler dürfen nie wie «kein Text» aussehen (Anlass: 19.12.2026, Scans aus der Cloud wurden ungelesen abgelegt). Nur erfundene Daten."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import ctypes, errno, os, stat, subprocess, sys, tempfile, unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "wissen")]
import lesen  # noqa: E402
import scan_sortieren as S  # noqa: E402

GESPERRT = OSError(errno.EDEADLK, "Resource deadlock avoided")


class Lesen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(lesen.time, "sleep"); p.start(); self.addCleanup(p.stop)

    def datei(self, name, inhalt="x", ausfuehrbar=False):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w") as f:
            f.write(inhalt)
        if ausfuehrbar:
            os.chmod(p, stat.S_IRWXU)
        return p

    @unittest.skipUnless(sys.platform == "darwin", "nur macOS")
    def test_cloud_nachladen_gilt_auch_fuer_gestartete_programme(self):
        c = "import ctypes; print(ctypes.CDLL(None).getiopolicy_np(3, 0))"
        L = ctypes.CDLL(None)
        L.setiopolicy_np(3, 0, 1)                 # wie unter launchd
        try:
            self.assertEqual(subprocess.check_output([sys.executable, "-c", c], text=True).strip(), "1")
        finally:
            self.assertTrue(lesen.cloud_nachladen())
        self.assertEqual(subprocess.check_output([sys.executable, "-c", c], text=True).strip(), "2")

    def test_voruebergehender_fehler_wird_wiederholt(self):
        p, echt = self.datei("a.pdf"), open
        with mock.patch("builtins.open", side_effect=[GESPERRT, GESPERRT, echt(p, "rb")]) as o:
            lesen.sicherstellen(p)
        self.assertEqual(o.call_count, 3)

    def test_unlesbare_datei_wird_nicht_einsortiert(self):
        gut, schlecht, echt = self.datei("gut.pdf"), self.datei("schlecht.pdf"), open

        def oeffnen(p, *a, **k):
            if p == schlecht:
                raise GESPERRT
            return echt(p, *a, **k)
        with mock.patch("builtins.open", side_effect=oeffnen), mock.patch("builtins.print"):
            self.assertEqual(S.lesbare([gut, schlecht]), ([gut], [schlecht]))

    def test_ocr_wird_nach_haenger_neu_gestartet(self):
        prog = self.datei("ocr", ausfuehrbar=True)
        fertig = subprocess.CompletedProcess([], 0, "Text", "")
        with mock.patch.object(lesen.subprocess, "run", side_effect=[subprocess.TimeoutExpired("ocr", 1), fertig]):
            self.assertEqual(lesen.ocr(prog, "x.pdf"), "Text")
        with mock.patch.object(lesen.subprocess, "run", side_effect=subprocess.TimeoutExpired("ocr", 1)):
            self.assertRaises(lesen.Lesefehler, lesen.ocr, prog, "x.pdf")

    def test_kurze_unbrauchbare_textebene_wird_ersetzt(self):
        with mock.patch.object(S, "run", return_value="98\nTI\n4C"), mock.patch.object(lesen, "ocr", return_value="AUSWEIS\nNora Muster"):
            self.assertIn("Nora Muster", S.extract_text("scan.pdf"))


if __name__ == "__main__":
    unittest.main()
