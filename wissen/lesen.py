"""Dateien zuverlässig lesen, für Einsortieren und Index. Ein Lesefehler darf nie wie «kein Text» aussehen.

Liegt die Ablage in einem Cloud-Ordner (Google Drive, iCloud), kann eine Datei auf dem Mac erst als Platzhalter vorhanden sein. Ob das Lesen
den Inhalt nachlädt, regelt macOS je Prozess: im Terminal ja, bei Programmen aus einem LaunchAgent (Menüleisten-App) nein. Dort scheitert
jedes Lesen mit EDEADLK («Resource deadlock avoided»). cloud_nachladen() schaltet das Nachladen ein; gestartete Programme erben es.
"""
import ctypes, os, subprocess, sys, time

_MATERIALISIEREN, _PROZESS, _AN = 3, 0, 2     # sys/resource.h: IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, IOPOL_SCOPE_PROCESS, …_ON
VERSUCHE, PAUSE = 4, 3                        # Pause wächst je Versuch: 3, 6, 9 s


class Lesefehler(OSError):
    """Der Inhalt liess sich nicht lesen. Die Datei ist deshalb nicht leer: liegen lassen und später erneut versuchen."""


def cloud_nachladen():
    if sys.platform != "darwin":
        return False
    try:
        return ctypes.CDLL(None, use_errno=True).setiopolicy_np(_MATERIALISIEREN, _PROZESS, _AN) == 0
    except (OSError, AttributeError):
        return False


def sicherstellen(pfad):
    """Datei einmal ganz lesen (lädt sie bei Bedarf aus der Cloud). Danach können auch pdftotext, OCR und das Modell sie öffnen."""
    for versuch in range(1, VERSUCHE + 1):
        try:
            with open(pfad, "rb") as f:
                while f.read(1 << 20):
                    pass
            return
        except (FileNotFoundError, PermissionError) as e:     # Warten hilft hier nicht
            raise Lesefehler(e.errno, e.strerror, pfad) from e
        except OSError as e:
            if versuch == VERSUCHE:
                raise Lesefehler(e.errno, e.strerror, pfad) from e
            time.sleep(PAUSE * versuch)


def ocr(programm, pfad, seiten=2):
    """Text aus Bild oder PDF. Die macOS-Texterkennung bleibt selten ohne Grund hängen oder bricht ab; ein neuer Start hilft dann.
    Exit 2 = Datei defekt oder kein Bild (kein Text), sonst nach drei Zeitüberschreitungen Lesefehler."""
    if not os.path.exists(programm):
        return ""
    haengt = False
    for _ in range(3):
        try:
            r = subprocess.run([programm, pfad, str(seiten)], capture_output=True, text=True, errors="replace", timeout=45 + 15 * seiten)
        except subprocess.TimeoutExpired:
            haengt = True
            continue
        if r.returncode in (0, 2):
            return r.stdout
        haengt = False
    if haengt:
        raise Lesefehler(None, "Texterkennung antwortet nicht", pfad)
    return ""
