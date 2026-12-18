"""Beiträge des Moduls «Mail und Kalender» (Google) zum Kern (siehe wissen/module.py).

Der Mail-Abruf (mail_abruf.py) ist ein Schritt des Ablagelaufs; Ablage-Komplett.command und Mails-Nachholen.command finden ihn
über pfade.py (MAIL_ABRUF, leer wenn das Modul aus ist). Der MCP-Server «google» steht in modul.json."""
import os

import schluesselbund

HIER = os.path.dirname(os.path.abspath(__file__))


def programme(e):
    return [("Google-Zugang", "Mails abrufen, Kalender und Aufgaben", schluesselbund.vorhanden("wissen-google"),
             f"{os.path.expanduser('~/.local/share/wissen/venv/bin/python')} {HIER}/google_api.py --einrichten client_secret.json")]
