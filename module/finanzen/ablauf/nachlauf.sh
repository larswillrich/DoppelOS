#!/bin/zsh
# Ablagelauf, Schritt 4: neu abgelegte Finanzdokumente übernehmen. Zuerst Kontoauszüge (abruf.sh dateien), dann Lohnabrechnungen und
# Vermögensauszüge (belege.py), zuletzt QR-Einzahlungsscheine (scheine.py). Exit 0 = übernommen, 1 = Warnung (bricht die Ablage nie ab), 3 = nichts zu tun.
MODUL="${0:A:h:h}"
(( MIT_FINANZEN )) || { echo "  Finanzen: in den Einstellungen ausgeschaltet."; exit 3; }
"$MODUL/ablauf/abruf.sh" dateien; a=$?
"$HOME/.local/share/wissen/venv/bin/python" "$MODUL/belege.py"; b=$?
"$HOME/.local/share/wissen/venv/bin/python" "$MODUL/scheine.py"; c=$?
(( (a != 0 && a != 3) || (b != 0 && b != 3) || (c != 0 && c != 3) )) && exit 1
(( a == 3 && b == 3 && c == 3 )) && exit 3
exit 0
