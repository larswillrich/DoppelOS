"""Beiträge des Moduls «WhatsApp» zum Kern (siehe wissen/module.py). Logik in bruecke.py."""
import os

import bruecke

HIER = os.path.dirname(os.path.abspath(__file__))


def api(was, q, db):
    return bruecke.status() if was == "status" else None


def api_post(was, daten):
    return bruecke.neu_verbinden() if was == "verbinden" else None


def programme(e):
    return [("WhatsApp-Brücke", "WhatsApp-Chats für Claude", bruecke.installiert(), f"{HIER}/installieren.sh")]
