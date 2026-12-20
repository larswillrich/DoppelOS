"""Feste, erfundene Einstellungen für alle Tests, unabhängig davon, wer sie auf welchem Computer startet. Vor den Modulen importieren."""
import atexit, json, os, shutil, sys, tempfile

ORDNER = tempfile.mkdtemp(prefix="doppelos-test-")
atexit.register(shutil.rmtree, ORDNER, ignore_errors=True)
os.environ["DOPPELOS_EINSTELLUNGEN"] = os.path.join(ORDNER, "einstellungen.json")
os.environ.pop("ABLAGE_DRIVE", None)
os.environ["DOPPELOS_KILOMETER"] = os.path.join(ORDNER, "kilometer.sqlite")   # Kilometerstände (module/mobilitaet/kilometer.py)
with open(os.environ["DOPPELOS_EINSTELLUNGEN"], "w", encoding="utf-8") as f:
    json.dump({"eingerichtet": True,
               "profil": {"name": "Lea-Marie Muster", "rufname": "Lea", "ort": "Bern, Schweiz", "haushalt": ["Max Muster"]},
               "ablage": {"ordner": os.path.join(ORDNER, "Ablage")}, "daten": {"wissen": os.path.join(ORDNER, "wissen")},
               "regeln": {"projektarbeit": ["career/02_Employment"], "fristen_ausblenden": ["XYZ"]}}, f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "wissen"))
import module  # noqa: E402
module.einhaengen(alle_module=True)      # Python-Ordner aller Module (auch anschluesse/), für ihre Tests
