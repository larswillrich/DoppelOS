"""Gemeinsamer Zugriff auf den macOS-Schlüsselbund für Kern und Module (Google, Tesla, Gesundheit …).

Geheimnisse stehen nie im Drive und nie im Repository. Werte sind JSON; geschrieben wird über stdin und hexadezimal,
so steht das Geheimnis nicht in der Prozessliste.
"""
import json, subprocess


class Fehler(RuntimeError):
    pass


def lesen(name, dienst):
    r = subprocess.run(["security", "find-generic-password", "-s", dienst, "-a", name, "-w"], capture_output=True, text=True)
    try:
        return json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        return None


def schreiben(name, wert, dienst):
    h = json.dumps(wert, separators=(",", ":")).encode().hex()
    subprocess.run(["security", "-i"], input=f"add-generic-password -U -s {dienst} -a {name} -X {h}\n",
                   capture_output=True, text=True)
    if lesen(name, dienst) != wert:
        raise Fehler("Speichern im Schlüsselbund fehlgeschlagen")


def vorhanden(dienst):
    """Gibt es einen Eintrag? Ohne -w liest das nur die Beschreibung, nicht das Geheimnis."""
    return subprocess.run(["security", "find-generic-password", "-s", dienst], capture_output=True, timeout=10).returncode == 0
