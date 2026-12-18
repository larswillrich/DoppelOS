"""Dateien in die Ablage legen, für Kern und Module (Mail-Abruf, Laderechnungen …): ohne etwas zu überschreiben."""
import os


def frei(pfad):
    """Pfad, unter dem noch nichts liegt: name.pdf, name_2.pdf, name_3.pdf …"""
    if not os.path.lexists(pfad):
        return pfad
    base, ext = os.path.splitext(pfad)
    i = 2
    while os.path.lexists(f"{base}_{i}{ext}"):
        i += 1
    return f"{base}_{i}{ext}"
