"""Nichts Persönliches im Repository: keine Benutzerpfade, Mailadressen, IBANs oder Schlüssel in versionierten Dateien.

Eigene Begriffe (Namen, Orte, Arbeitgeber, Kontonummern) gehören in ~/.local/share/doppelos/privat.txt, ein Suchmuster je Zeile. Die Datei
bleibt auf dem eigenen Computer; fehlt sie, gelten nur die allgemeinen Regeln."""
import os, re, subprocess, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRIVAT = os.path.expanduser("~/.local/share/doppelos/privat.txt")
ERFUNDEN = {"CH9300762011623852957", "DE89370400440532013000"}       # bekannte Beispiel-IBANs
REGELN = {
    "Benutzerpfad": r"/(?:Users|home)/(?!name\b|USER\b|\$)[A-Za-z][\w.-]+/",
    "Mailadresse": r"[\w.+-]+@(?!example\.|example\b|beispiel\.|test\.|noreply\b|s\.whatsapp)[\w-]+(?:\.[\w-]+)*\.(?:com|ch|de|net|org|io)\b",
    "Schlüssel": r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-[A-Za-z0-9]{20}|gh[pousr]_[A-Za-z0-9]{20}|AKIA[A-Z0-9]{16})",
}
IBAN = re.compile(r"\b(?:CH|DE|LT|AT)\d{2}(?: ?[A-Z0-9]{4}){3,6}(?: ?[A-Z0-9]{1,3})?\b")


STAND = os.environ.get("DOPPELOS_PRUEFEN_STAND")       # ein Commit statt der Arbeitskopie (Haken vor dem Push, .githooks/pre-push)


def _relevant(n):
    return n and "/vendor/" not in n and not n.endswith((".lock", ".png", ".ico", ".jpg")) and n != "tests/test_neutral.py"


def dateien():
    if STAND:
        for n in subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "-z", STAND], cwd=REPO, text=True).split("\0"):
            if _relevant(n):
                yield n, subprocess.run(["git", "show", f"{STAND}:{n}"], cwd=REPO, capture_output=True).stdout.decode("utf-8", "replace")
        return
    for n in subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO, text=True).split("\0"):
        if _relevant(n) and os.path.isfile(os.path.join(REPO, n)):
            with open(os.path.join(REPO, n), encoding="utf-8", errors="replace") as f:
                yield n, f.read()


class Neutral(unittest.TestCase):
    def test_versionierte_dateien(self):
        regeln = [(k, re.compile(v)) for k, v in REGELN.items()]
        if os.path.exists(PRIVAT):
            with open(PRIVAT, encoding="utf-8") as f:
                regeln += [("eigener Begriff", re.compile(z.strip(), re.I)) for z in f if z.strip() and not z.startswith("#")]
        funde = []
        for n, text in dateien():
            for was, muster in regeln:
                for ziel, stelle in ((n, n), *((f"{n}:{i}", z) for i, z in enumerate(text.split("\n"), 1))):
                    funde += [f"{ziel} {was}"] if muster.search(stelle) else []
            funde += [f"{n} IBAN" for m in IBAN.finditer(text) if m[0].replace(" ", "") not in ERFUNDEN]
        self.assertEqual(funde, [])


if __name__ == "__main__":
    unittest.main()
