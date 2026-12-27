# Module und Wissenspakete

DoppelOS ist ein Baukasten aus vier Teilen. Der **Kern** läuft immer, **Module** schaltet man unter Einstellungen → App und Module an und aus,
**Anschlüsse** gehören zu einem Modul, **Wissenspakete** sind reine Daten.

```
wissen/ leitstand/ menueleiste/ scan_sortierer/ sicherung/     Kern: Ablage, Suche, Graph, Zeit, Fristen, Ziele, To-dos, Leitstand, Menüleiste
module/
  google/       Mail und Kalender: Mail-Abruf in die Ablage, MCP «google»
  finanzen/     Finanz-App (dienst/, eigener Dienst und eigene .venv), MCP «finanzen», Seite #/finanzen, Abruf im Ablagelauf
  karriere/     Seite #/karriere: Stelle, Bewerbungen, Personalvermittler, Lebenslauf; Lohnverlauf, wenn Finanzen an ist;
                MCP «karriere»: aus einer Ausschreibung passgenauer Lebenslauf und Anschreiben
  gesundheit/   Gesundheitszwilling: eigene Datenbank, MCP «gesundheit», Seite #/gesundheit; Anschluss Apple Health
  whatsapp/     WhatsApp-Brücke als Dienst (Programm ausserhalb des Repositorys), Seite #/whatsapp, MCP «whatsapp»; aus bei neuer Einrichtung
  mobilitaet/   Seite #/mobilitaet: Fahrzeuge mit Verträgen, Fristen und Zahlungen; Anschluss Tesla (MCP «tesla»)
pakete/
  themen/       ein Lebensbereich je Datei: Unterkategorien, Vertragsarten, Zeitregeln
  ablage/       vorgeschlagene Ordnerstruktur der Ablage
```

Der Kern kennt kein Modul beim Namen. Alles, was ein Modul beiträgt, steht in seiner `modul.json` und in seiner `haken.py`;
`wissen/module.py` liest beides und reicht es an die Stellen weiter, die es brauchen. `tests/test_module.py` prüft, dass der Kern mit allen
Modulen aus läuft.

## modul.json

```json
{
  "id": "beispiel",                      Ordnername, zugleich Schlüssel in den Einstellungen (module.beispiel = an/aus)
  "name": "Beispiel", "beschreibung": "…", "en": {"name": "Example", "beschreibung": "…"},
  "standard": true,                      an bei neuer Einrichtung
  "reihenfolge": 40,                     Ordnung in Navigation, Menüleiste und Einstellungen
  "braucht": [], "optional": ["finanzen"],   braucht: ohne das andere Modul bleibt dieses aus; optional: nutzt es, wenn es an ist
  "einstellungen": {"schluessel": ""},   Vorgaben unter modul.beispiel in einstellungen.json
  "felder": [{"schluessel": "schluessel", "titel": "…", "hilfe": "…", "art": "domain", "en": {…}}],   Felder auf der Einstellungsseite
  "mcp": [{"name": "beispiel", "skript": "beispiel_mcp.py", "zweck": "…"}],   python: Kern-Umgebung, sonst "python": "<pfad>"
  "dienste": [{"name": "beispiel", "ordner": "dienst", "venv": "dienst", "befehl": ["{venv}", "-m", "…"], "pruefen": "http://…"}],
                                         "nur_eigene": true: Neustart nur bei Änderungen an diesem Modul, nicht bei jeder am Repository
  "leitstand": {"seiten": [{"route": "beispiel", "titel": "…", "ikon": "…", "beschreibung": "…", "skript": "leitstand/seite.js"}],
                "css": ["leitstand/seite.css"], "sprache_en": "leitstand/sprache-en.json"},
  "menueleiste": {"titel": "…", "titel_en": "…", "symbol": "SF-Symbol", "ziel": "#/beispiel", "hilfe": "…", "hilfe_en": "…"},
  "ablauf": {"abruf": "ablauf/abruf.sh"},   läuft im Ablagelauf neben dem Mail-Abruf; Exit 0 gut, 3 übersprungen, sonst Warnung
            {"nachlauf": ["{kern_python}", "{modul}/x.py"]},   läuft im letzten Schritt nach der Analyse (z.B. Gesundheit: neue Befunde, Finanzen: Kontoauszüge, Lohnabrechnungen und Vermögenswerte übernehmen)
  "sicherung": {"befehl": ["{kern_python}", "{modul}/x.py", "--sichern"], "wenn": "~/.local/share/…"},   nächtlich
  "eigene_dateien": ["~/.local/share/…"],   eigene Einstellungen, die die nächtliche Sicherung mitnimmt
  "haken": "haken.py", "tests": "tests"
}
```

Platzhalter in Befehlen: `{kern_python}`, `{modul}` (Modulordner), `{repo}`, `{venv}` (Python der Umgebung des Dienstes).

## haken.py

Jede Funktion ist freiwillig. Der Kern ruft sie nur für eingeschaltete Module auf, und ein Fehler darin verhindert nie die Antwort des Kerns.

| Haken | Wer ruft | Zweck |
|---|---|---|
| `wissen_tools(mcp, db)` | MCP «wissen» | eigene Tools anmelden (z.B. `kontostaende()`) |
| `anreichern(db, detail)` | `entitaet()` | Angaben an Graph-Einträge hängen (z.B. Zahlungen) |
| `status_text(db)` | `ziele_und_status()` | eigener Abschnitt im Status |
| `einstieg()`, `datenmodell(db)` | `datenmodell()` | Einstiegshilfen und Datenstand |
| `api(was, q, db)`, `api_post(was, daten)` | Leitstand `/api/<id>/<was>` | Daten für die eigenen Seiten; `ValueError` → 400 |
| `datei(q)` | Leitstand `/modul-datei/<id>` | lokale Datei des Moduls ausliefern |
| `programme(e)` | Einstellungen → Dieser Computer | `[(name, zweck, ok, hilfe)]` |
| `anlegen(e)` | Einrichtung | Grunddateien anlegen, liefert die neuen Pfade |
| `ANGEBOTE` | andere Module | `{name: funktion}`, z.B. Finanzen bietet `lohnverlauf` an, Karriere nutzt es über `module.angebot("lohnverlauf")` |

## Leitstand-Seiten

Ein Seitenskript ist ein ES-Modul unter `module/<id>/leitstand/`. Es exportiert die Seite als `default (main, q, t)` und optional `UNTER`
(zweite Navigationsebene `[{id, name, ikon}]`), `AKTIONEN` (Einträge für ⌘K) und `THEMA_NEU` (bei Hell/Dunkel neu zeichnen). Aus dem Kern importiert
es `/app.js` und `/sprache.js`, eigene Dateien relativ (`./…`). Englisch steht in `sprache-en.json` des Moduls; `tests/sprache_pruefen.mjs`
prüft auch die Modulseiten.

## Anschlüsse

Ein Anschluss bindet einen fremden Dienst an ein Modul (Tesla an Mobilität, Apple Health an Gesundheit) und liegt in `module/<id>/anschluesse/`.
Zugangsdaten nur im Schlüsselbund (`wissen/schluesselbund.py`), nie in Einstellungen oder Repository.

## Wissenspakete

`pakete/themen/<id>.json` beschreibt einen Lebensbereich: Unterkategorien (Reihenfolge zählt: der Graph ordnet jeden Eintrag genau einer zu),
welche Verträge dort meist Dauerverträge (`"dauer"`, `"*"` = ganzer Bereich) oder Buchungen (`"einmalig"`) sind, und ob «lange nichts gehört»
dort nie «ehemalig» heisst. `pakete/ablage/vorlage.json` schlägt die Ordnerstruktur vor. Eigene Pakete liegen ausserhalb des Repositorys:
`DOPPELOS_PAKETE=<ordner>` mit derselben Struktur; ein Thema mit gleichem Bereich ersetzt das mitgelieferte. Pakete gelten unabhängig von den
Modulen, damit der Graph immer dieselben Bereiche hat. Eine Änderung an den Bereichen ordnet neue Einträge anders ein; bestehende bleiben, bis
`wissen_aktualisieren.py --graph` sie neu einordnet.

### Länderpakete

`pakete/laender/<land>.json` beschreibt ein Land: Währung, Zeitzone, Zahlenformat und Fachbegriffe (`begriffe.je_person`,
`dauer`, `dauer_stark`: Regex-Teile, z.B. Säule 3a, Pensionskasse, Halbtax für die Schweiz). Einstellungen → Land und Region wählt
das Land (leer: aus dem Wohnort) und weitere Länder, aus denen Dokumente kommen; leere Felder füllt das Paket (`einstellungen.region()`).
Der Graph nutzt die Begriffe aller gewählten Länder, die Finanzen die Währung, Kalender und Gerätedaten die Zeitzone, alle Seiten das
Zahlenformat (`/region.js`). Mitgeliefert: `ch`, `de`, `at`. Ein neues Land ist eine Datei, kein Code.

### Konten im Finanzmodul

Der Monatsplan kennt keine Banken, nur Rollen: `main` (Lohnkonto: Gehalt herein, Rechnungen und Rücklage hinaus), `main card`
(Kreditkarte des Lohnkontos) und `spending` (Alltagskonto, bekommt den monatlichen Übertrag). Wie die Rollen heissen und welches
Konto das Lohnkonto ist, steht in `plan_settings.roles` (Planseite → Prüfungen & Einstellungen); ohne Angabe ist das Lohnkonto das,
auf dem das Gehalt eingeht. Bankanschlüsse (`module/finanzen/dienst/app/connectors/`) nennen die Bank so, wie der Auszug oder
die Einstellung sie nennt.

## Neues Modul

1. Ordner `module/<id>/` mit `modul.json` (mindestens id, name, beschreibung, en) anlegen.
2. Python-Dateien beginnen mit dem Kern-Pfad: `sys.path.insert(0, <repo>/wissen)`, dann `import module; module.einhaengen(alle_module=True)`.
3. Tests in `module/<id>/tests/`, zuerst `import umgebung` (erfundener Benutzer). `python -m unittest discover -s tests` findet sie.
4. Nichts Persönliches in Code, Tests und Wörterbuch (`tests/test_neutral.py`).
