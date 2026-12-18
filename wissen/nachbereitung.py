"""Nach dem Einlesen neuer Dokumente: Lebensbereich, Firmengruppe, Zugehörigkeit und Zeitstatus nachführen (nur Neues bzw. Geändertes).
Gemeinsam für wissen_aktualisieren.py --graph und den letzten Ablage-Schritt – ohne sie blieb ein neuer Vertrag nach der Ablage ohne
Status und fehlte in vertraege()."""
import graph as G
import gruppen, kategorien, persona, zeit


def nachfuehren(db, parallel=4, ausgabe=print):
    G.angebote_abschliessen(db, log=ausgabe)
    for name, schritt in (("Kategorien", lambda: kategorien.einordnen(db, parallel=parallel)), ("Firmengruppen", lambda: gruppen.einordnen(db)),
                          ("Zugehörigkeit", lambda: persona.einordnen(db, parallel=parallel)), ("Zeitstatus", lambda: zeit.ableiten(db))):
        try:
            schritt()
        except Exception as e:                    # ein Fehler hier darf den Lauf nicht abbrechen
            ausgabe(f"  ✖ Nachbereitung {name}: {e}")
