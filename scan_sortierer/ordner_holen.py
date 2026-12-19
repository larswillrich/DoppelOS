#!/usr/bin/env python3
"""Holt Dateien aus den eingestellten Ordnern (Einstellung abholen, üblich ~/Downloads) nach Input/, damit scan_sortieren.py sie wie jede andere Input-Datei einsortiert.

Unterordner bleiben erhalten (ein Unterordner gilt dann wie in Input/ als ein Anliegen).
Ausgelassen werden: versteckte Dateien/Ordner, Office-Sperrdateien (~$…), unfertige Downloads (.crdownload, .part …),
Dateien jünger als eine Minute (Download läuft evtl. noch), macOS-Pakete (.app …), Installer (.dmg, .pkg, .iso)
und Apple-Health-Exporte (die gehören unverschlüsselt nicht ins Drive; einlesen über den MCP-Server gesundheit).
Gibt es den Namen in Input/ schon, bekommt die Datei ein _2, _3 …; identische Dateien erkennt scan_sortieren.py als Duplikat.
Gelöscht wird nichts ausser Unterordnern, die durch das Verschieben leer geworden sind (samt .DS_Store).

Aufruf: ordner_holen.py [--dry-run]
"""
import os, shutil, sys, time, zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wissen"))
from pfade import DRIVE, E, EINGANG, EINSTELLUNGEN   # Code im Repository, Daten in der Ablage
INPUT = os.path.join(DRIVE, EINGANG)
SYSTEM_DATEIEN = {".DS_Store", ".localized", "Thumbs.db", "desktop.ini", "Icon\r"}
UNFERTIG_EXT = (".crdownload", ".part", ".partial", ".download", ".tmp")
PAKET_EXT = (".app", ".pages", ".numbers", ".key", ".rtfd", ".bundle", ".photoslibrary")
INSTALLER_EXT = (".dmg", ".pkg", ".mpkg", ".iso")
MIN_ALTER = 60
HEALTH_ORDNER = "apple_health_export"
ZU_JUNG, HEALTH_GRUND = "gerade erst geladen", "Apple-Health-Export, gehört in die Gesundheitsdatenbank"


def ist_health_export(p):
    if not p.lower().endswith(".zip"):
        return False
    try:
        with zipfile.ZipFile(p) as z:
            return any(n.split("/")[0] == HEALTH_ORDNER for n in z.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def freier_name(ziel):
    if not os.path.exists(ziel):
        return ziel
    stamm, ext = os.path.splitext(ziel)
    i = 2
    while os.path.exists(f"{stamm}_{i}{ext}"):
        i += 1
    return f"{stamm}_{i}{ext}"


def kandidaten(quelle):
    """Inhalt eines Ordners als (Pfad, Grund); Grund None = wird geholt, sonst warum nicht. Auch für die Prüfung auf neue Dateien (wissen/ablauf.py)."""
    jetzt = time.time()
    for dp, dn, fn in os.walk(quelle):
        for d in sorted(dn):
            if d.lower().endswith(PAKET_EXT):
                yield os.path.join(dp, d), "macOS-Paket"
            elif d == HEALTH_ORDNER:
                yield os.path.join(dp, d), "Apple-Health-Export"
        dn[:] = sorted(d for d in dn if not d.startswith(".") and d != HEALTH_ORDNER and not d.lower().endswith(PAKET_EXT))
        for f in sorted(fn):
            p = os.path.join(dp, f)
            if f in SYSTEM_DATEIEN or f.startswith((".", "~$")) or not os.path.isfile(p) or os.path.islink(p):
                continue
            if f.lower().endswith(UNFERTIG_EXT):
                yield p, "Download unfertig"
            elif f.lower().endswith(INSTALLER_EXT):
                yield p, "Installer"
            elif jetzt - os.path.getmtime(p) < MIN_ALTER:
                yield p, ZU_JUNG
            elif ist_health_export(p):
                yield p, HEALTH_GRUND
            else:
                yield p, None


def holen(quelle, dry=False):
    """Alles Brauchbare aus einem Ordner nach Input/ verschieben."""
    titel = os.path.basename(quelle)
    if not os.path.isdir(quelle):
        print(f"  {titel}: Ordner nicht gefunden, übersprungen ({E.kurz(quelle)}).")
        return
    verschoben, ausgelassen, geleert = [], [], set()
    for p, grund in list(kandidaten(quelle)):
        if grund:
            ausgelassen.append((p, grund))
            continue
        ziel = freier_name(os.path.join(INPUT, os.path.relpath(p, quelle)))
        if not dry:
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            shutil.move(p, ziel)
            if os.path.dirname(p) != quelle:
                geleert.add(os.path.dirname(p))
        verschoben.append((p, ziel))

    # Unterordner, die durch das Verschieben leer geworden sind, entfernen (tiefste zuerst); der Ordner selbst bleibt.
    for d in sorted(geleert, key=len, reverse=True):
        while d != quelle and d.startswith(quelle + os.sep):
            try:
                rest = [x for x in os.listdir(d) if x not in SYSTEM_DATEIEN]
                if rest:
                    break
                for x in os.listdir(d):
                    os.remove(os.path.join(d, x))
                os.rmdir(d)
            except OSError:
                break
            d = os.path.dirname(d)

    vorsilbe = "würde verschieben" if dry else f"→ {EINGANG}"
    for p, ziel in verschoben:
        print(f"  {titel} {vorsilbe}: {os.path.relpath(p, quelle)}"
              + ("" if os.path.basename(ziel) == os.path.basename(p) else f" (als {os.path.basename(ziel)})"))
    for p, grund in ausgelassen:
        print(f"  {titel} ausgelassen ({grund}): {os.path.relpath(p, quelle)}")
    verb = ("würden " if dry else "") + f"nach {EINGANG}/ geholt"
    print(f"  {titel}: {len(verschoben)} Datei(en) {verb}, {len(ausgelassen)} ausgelassen.")


def main():
    quellen = [E.voll(x["ordner"]) for x in EINSTELLUNGEN["abholen"] if x["an"]]
    for q in quellen:
        holen(q, "--dry-run" in sys.argv)
    if not quellen:
        print("  Abholen: keine Ordner eingestellt.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
