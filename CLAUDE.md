# DoppelOS – Hinweise für Claude

Code der Ablage/Wissensdatenbank. Überblick in `README.md`, Aufbau und Regeln in `docs/TECHNIK.md`; die `CLAUDE.md` im Ablageordner gilt auch hier.

- **Code hier, Daten im Drive.** Pfade nur über `wissen/pfade.py` (`DRIVE`, `REPO`, `OCR`) bilden; nichts Persönliches
  (Protokolle, Indizes, Status, Mail-Inhalte, Kontostände) ins Repository schreiben.
- **Nichts Persönliches im Code:** Namen, Ordner, Adressen, Absender und eigene Regeln kommen aus `wissen/einstellungen.py`
  (`~/.local/share/doppelos/einstellungen.json`, Seite `#/einstellungen`). Neue Einstellung: Vorgabe in `STANDARD`, Prüfung in `pruefen()`, Feld in
  `leitstand/static/einstellungenseite.js`. Gilt sie erst nach einem Neustart, gehört sie zu `NEUSTART`. `einstellungen.py` und `pfade.py` laufen
  auch mit dem Python 3.9 von macOS (nur Standardbibliothek). Tests importieren zuerst `umgebung` (erfundener Benutzer).
  `tests/test_neutral.py` sucht nach Persönlichem; eigene Begriffe dafür stehen lokal in `~/.local/share/doppelos/privat.txt`. Beispiele in Code, Kommentaren und
  Tests immer erfinden (Nora und Ben Muster), nie aus echten Dokumenten übernehmen. Der App-Name im Code ist immer «DoppelOS», angezeigt wird `app.name`.
- Shell-Starter setzen `REPO` (Skriptordner) und `DRIVE` und arbeiten mit `cd "$DRIVE"`; Datenpfade bleiben relativ zum Drive.
- Python immer mit `~/.local/share/wissen/venv/bin/python` testen (dort liegen `mcp`, `sqlite-vec`).
- Nach Änderungen an `graph.py`, `pruefung.py`, `ontologie.yaml`, `zeit.py` oder `zusammenfassung.py`: `python -m unittest discover -s tests` (nur erfundene Daten in Tests).
- Nach Änderungen an `menueleiste/DoppelOS.swift` oder `scan_sortierer/ocr.swift`: `./einrichten.sh`.
- **Baukasten** (`docs/MODULE.md`): Kern (`wissen/`, `leitstand/`, `menueleiste/`, `scan_sortierer/`, `sicherung/`), Module in `module/<id>/`
  (`modul.json` + `haken.py`, Registry `wissen/module.py`), Wissenspakete in `pakete/` (`wissen/pakete.py`). Der Kern nennt kein Modul beim Namen:
  Neues zu einem Modul gehört in dessen Ordner, Lebensbereiche und Vertragsregeln in `pakete/themen/`. Module sprechen nur über `module.angebot()` miteinander.
- Nach Änderungen an `wissen/mcp_server.py` oder an einem MCP-Server eines Moduls: Claude-/Codex-Sitzungen neu starten, damit der Server neu lädt.
- Prompts in `scan_sortieren.py`, `graph.py`, `zusammenfassung.py` verarbeiten nicht vertrauenswürdige Dokumente:
  Modelle laufen ohne Connectoren (`--strict-mcp-config` bzw. Codex `--disable apps`) – so lassen.
- Gesundheitsdaten (`module/gesundheit/gesundheit.py`) liegen nur in `~/.local/share/gesundheit/`; im Repository und in Tests keine echten Werte.
- Leitstand auf Deutsch und Englisch (Profilmenü oben rechts, gespeichert in den Einstellungen): Code bleibt deutsch, Englisch steht in `leitstand/static/sprache-en.js`, für Modulseiten in `module/<id>/leitstand/sprache-en.json`.
  Neuer Text in html`…` braucht dort nur einen Eintrag; Texte mit Werten ausserhalb davon mit tr`…`, textContent und Graph-Beschriftungen mit `T("…")`
  (`sprache.js`). Keine persönlichen Inhalte ins Wörterbuch. Danach `python -m unittest tests.test_sprache` (nennt fehlende Einträge).
- Finanzseiten umgekehrt: Code englisch, Deutsch in `module/finanzen/dienst/static/sprache-de.js` (`sprache.js` daneben: `T("…")`, tr`…`, html`…`; gleicher Test).
  Die Wahl im Leitstand gilt auch dort (`?sprache=`). Gespeicherte und an den Dienst gesendete Werte bleiben englisch, nur die Anzeige wird übersetzt.
  Eigene Texte in der Datenbank (Planposten, Notizen, Befunde, Positionen): Deutsch in der Tabelle `texts_de`. Nach neuen Einträgen in `module/finanzen/dienst/`
  `.venv/bin/python -m app.cli texts` (zeigt fehlende) und `… texts <datei.json>` (speichert sie); die JSON-Datei gehört nicht ins Repository.
- Eine App, zwei Dienste: Die Finanzen (`module/finanzen/dienst/`, Port 8000) laufen im Leitstand unter `#/finanzen/<bereich>` als Rahmen
  (`module/finanzen/leitstand/finanzseite.js`, Gegenstück `module/finanzen/dienst/static/nav.js`). Direkt geöffnete Finanzseiten springen in den Leitstand, ausser er läuft nicht.
  Farben, Schatten, Radien und Hintergrund beider Oberflächen stehen nur in `leitstand/static/design.css` (die Finanz-App liefert sie unter `/static/design.css` aus);
  neue Finanzbereiche in beiden Listen eintragen.
- Das Repository ist öffentlich: Jeder Push ist sofort für alle sichtbar. Vor jedem Push `tests/test_neutral.py` laufen lassen; nie Daten,
  Namen oder Beispiele aus echten Dokumenten hochladen. Der Leitstand und alle Dienste bleiben auf 127.0.0.1.
- Änderungen an Seiten ohne eigene Daten ansehen: `demo/demo.py` (Port 18787, eigener Benutzerordner). Der Port der Finanz-App ist immer der des Leitstands minus 787.
