# Technik

Aufbau, Regeln und Datenwege im Detail. Überblick, Einrichtung und Demo: [README](../README.md).
**Im Repository liegt nur Code.** Gearbeitet wird im Ablageordner; Daten, Regeln, Protokolle und Sicherungen bleiben dort.

```
Ablage:         laut Einstellungen (überschreibbar mit ABLAGE_DRIVE; unten «Drive» genannt)
Einstellungen:  ~/.local/share/doppelos/einstellungen.json und profilbild.jpg (überschreibbar mit DOPPELOS_EINSTELLUNGEN)
```

«Nora» steht in Kommentaren und Werkzeugtexten für die Person, der die Installation gehört. Vor der Ausgabe an ein Modell setzt
`einstellungen.persoenlich()` dort den Rufnamen aus dem Profil ein.

## Einstellungen

Wer DoppelOS benutzt und wo alles liegt, steht nicht im Code, sondern in den Einstellungen: Profil mit Foto, Sprache, Ablageordner mit Bereichen und
Eingängen, Ordner zum Abholen, Mail- und Finanzschritt, eigene Mailregeln, Modelle, Ort der Wissensdatenbank, Regeln für den Graph. Gepflegt werden sie
im Leitstand unter `#/einstellungen` (Profilfoto oben rechts, auch in der Menüleisten-App). Vorgaben, Prüfung und Schutzregeln: `wissen/einstellungen.py`.
Name, Ablage, Wissensdatenbank und Graph-Regeln übernehmen die Module beim Start; nach einer Änderung startet `ablageupdate` die Dienste neu. Während ein
Lauf läuft, lassen sie sich nicht ändern. Offene Claude- und Codex-Sitzungen danach neu starten.

**App und Module:** `app.name` ist der angezeigte Name (Menüleiste, Website; im Code steht überall DoppelOS, `server.mit_namen()` tauscht ihn beim Ausliefern).
`app.kennung` ist der Vorsatz der LaunchAgents und die Bundle-ID der App; sie steht nur in der Datei und sollte nach der Einrichtung gleich bleiben, sonst
vergisst macOS die erteilten Rechte. `module` schaltet Finanzen, Gesundheit und Tesla ab: Seite, Knopf, Dienst und MCP-Server fehlen dann, Daten bleiben.

**Eigenes ausserhalb des Codes:** Was aus den eigenen Dokumenten und Buchungen stammt, kommt nie ins Repository: gelernte Verben (Tabelle `g_verben`),
`woerter-en.json` (Übersetzungen eigener Rollen und Dokumentarten) und `regeln.gruppen_stopp` neben bzw. in den Einstellungen, `merchant_rules.json` und
`payslip_layouts/` (Lohnabrechnungen) und `statement_layouts/` (PDF-Kontoauszüge weiterer Banken) bei den Finanzdaten. Die nächtliche Sicherung legt sie nach `_System/Einstellungen/`.

**MCP-Server:** `wissen/mcp_liste.py`; Einträge in `.mcp.json`, Schalter in `.claude/settings.local.json`, beides im Ablageordner. Die Läufe nutzen einen eigenen Zugang.

## Bestandteile

| Pfad | Zweck |
|---|---|
| `Ablage-Komplett.command` | Kompletter Lauf: Mails + Finanz-Sync → Ordner abholen + einsortieren → indexieren → Graph & Analyse |
| `Mails-Nachholen.command` | Mail-Rückstand nachholen (Startdatum in den Einstellungen), Claude/Haiku, fortsetzbar |
| `Claude-Sitzung.command` | Claude-Code-CLI im Drive-Ordner (MCP `wissen` + `finanzen`); Rechtsklick aufs Menüsymbol bietet CLI oder Desktop-App |
| `Leitstand.command` | Lokale Website auf `http://127.0.0.1:8787` |
| `Todos-Abarbeiten.command` | Claude-Sitzung, die die To-dos für Claude abarbeitet (Liste `#/todos`, Code `wissen/todos.py`) |
| `scan_sortieren.py` | Einsortieren aus `scanned/`, `ScannerPro/`, `Input/` (Claude) |
| `wissen_aktualisieren.py` | Index (Ollama bge-m3, sqlite-vec + FTS5), `--graph`, `--vertiefen`, `--fristen` … |
| `wissen/` | Kernmodule: `wissen.py` (Index/Suche), `graph.py`, `llm.py` (Claude/Codex), `mail_abruf.py` (Gmail-API, nur Leserecht), `google_api.py` (OAuth-Zugang), `google_mcp.py` (MCP `google`: Mail, Kalender, Aufgaben lesen/schreiben, Kontakte lesen), `tesla_api.py`/`tesla_mcp.py` (MCP `tesla`: Fahrzeugdaten, nur lesend), `finanzen.py`, `fortschritt.py`, `mcp_server.py` (MCP `wissen`), `einstellungen.py` (Profil, Ordner, Regeln), `einrichtung.py` (neuer Computer), `pfade.py` (zentrale Pfade) |
| `scan_sortierer/` | `ordner_holen.py` (Abholordner → Haupteingang), `zusammenfassung.py` (Analyse gegen Ziele/Status), `ocr.swift` (Vision-OCR) |
| `leitstand/` | `server.py` + `static/` (Bibliotheken lokal in `static/vendor/`; Sprache DE/EN: `sprache.js`, Wörterbuch `sprache-en.js`; Seiten der Module aus `module/<id>/leitstand/` unter `/modul/<id>/`, Finanzen eingebettet: `finanzseite.js`, deren Deutsch: `module/finanzen/dienst/static/sprache-de.js`; gemeinsame Gestaltung: `design.css` der Finanz-App) |
| `menueleiste/` | Menüleisten-App `DoppelOS` (SwiftUI), startet `Ablage-Komplett.command` ohne Terminal |
| `pakete/` | Wissenspakete (`docs/MODULE.md`): Lebensbereiche, Vertragsregeln und Ordnerstruktur als JSON, gelesen von `wissen/pakete.py` |
| `module/` | Module (`docs/MODULE.md`): `finanzen/dienst/` ist die Finanz-App (FastAPI, eigene `.venv`): Plan, Konten, Ausgaben, Vermögen, Gehalt auf `http://127.0.0.1:8000`, MCP-Server `finanzen`; Bankdaten lokal in `~/.local/share/PersonalAccountManager` |
| `sicherung/` | Nächtliche Sicherung ins Drive (LaunchAgent `<Kennung>.sicherung`, 3:15): Finanz-DB + Archiv, Index (Wissen + Graph) und Gesundheitsdatenbank (verschlüsselt), nur wenn geändert; Protokoll `~/.local/share/wissen/sicherung.log` |
| `demo/` | Demo mit erfundenen Daten in einem eigenen Benutzerordner |

**Lesen aus der Cloud** (`wissen/lesen.py`): Programme aus einem LaunchAgent dürfen unter macOS von sich aus keine Cloud-Platzhalter nachladen, Lesen endet
mit `EDEADLK`. `pfade.py` schaltet das Nachladen für jeden Lauf ein. Vor dem Einsortieren und Indexieren wird jede Datei einmal ganz gelesen, mit Wiederholung;
was nicht lesbar ist, bleibt im Eingang bzw. kommt beim nächsten Lauf wieder dran. Die Texterkennung hat ein Zeitlimit und startet bei Hängern neu.
Dateien in `99_Archive/Nicht erkennbar` meldet die Ablage am Ende als offen.

## Was im Drive bleibt (`_System/…`)

Daten und Konfiguration, die man selbst pflegt oder die Läufe schreiben:
`Scan-Sortierer/Ablage-Regeln.md`, `log.csv`, `laufprotokoll.log`, `Ablage-Zusammenfassungen.md`, `offen_*.json` ·
`Wissen/nicht_im_graph.txt`, `index-backup.sqlite` · `Leitstand/ziele_zuordnung.json` ·
`Mail/mail_status.json`, `mail_log.csv` · `Ziele/Ziele.md`, `Status.md` · `Finanzen/finance-backup.sqlite` + `Finanzen/archive/` ·
im Drive-Root `.mcp.json` und `.claude/CLAUDE.md` (Anweisungen für Claude-Sitzungen).

Im Drive-Root liegt kein Code; `scan_sortieren.py` und `wissen_aktualisieren.py` startet man aus diesem Repository.
Bedient wird alles über die Menüleisten-App: „Starten“ (Ablage komplett), „Leitstand“, „Finanzen“ (Leitstand-Seite `#/finanzen`), „Gesundheit“ (Leitstand-Seite `#/gesundheit`), „Mails nachholen“.
Der Lauf startet auch von selbst: Warten beim Öffnen einer Leitstand-Seite neue Dateien in Abholordnern oder Eingängen, legt `wissen/ablauf.py` die Datei `ablage_anfrage` neben die Statusdatei, und die Menüleisten-App startet. Die Seite zeigt Fortschritt und Restzeit (`leitstand/static/ablauf.js`, Schätzung aus den letzten Läufen im Laufprotokoll).
Die `.command`-Dateien hier lassen sich weiterhin per Doppelklick starten.

Leitstand und Personal Account Manager laufen ab der macOS-Anmeldung als lokale Dienste. Der LaunchAgent `<Kennung>.ablageupdate` prüft alle zwei Sekunden den Quellstand. Nach einer Änderung startet er Menüleiste und beide Webserver neu. Änderungen am Swift-Code lösen einen Neubau aus. Finanzdaten, Dokumente und Laufprotokolle lösen keinen Neustart aus. Die neue Version wird freigegeben, sobald die Menüleisten-App läuft und beide Webseiten antworten. Offene Seiten laden dann neu. Nach einer Eingabe erscheint ein Knopf zum manuellen Neuladen. Startfehler zeigt die Menüleiste an. Ein erneuter Aufruf von `./einrichten.sh` stellt auch fehlende native Programme wieder her. Das Update-Protokoll liegt unter `~/.local/share/wissen/ablageupdate.log`.

## Zuordnung im Graph

Neue Dokumente ordnet `graph.resolve()` zu: erst nach Nummer (führende Nullen zählen nicht), dann nach Name. Der Name allein reicht nicht,
wenn Nummern gleicher Art abweichen (→ Vorschlag im Leitstand) oder nur einer der beiden «Bedingungen» bzw. «Expertise» ist.

Davor prüft `wissen/pruefung.py` jede Extraktion gegen `wissen/ontologie.yaml` (Klassen, erlaubte Beziehungen, Nummernarten):

| Fall | Regel |
|---|---|
| Nummer an Person/Firma notiert | findet nur noch Einträge der gleichen Klasse; Policen-, Vertrags-, Konto-, Fahrzeugnummern gehen zum einzigen passenden Eintrag im Dokument |
| Kundennummer, Endziffern | gelten für mehrere Verträge: nur zusammen mit ähnlichem Namen |
| Datum, Betrag, maskierte Nummer | kein Schlüssel |
| Nummer steht nicht im Dokument | vom Modell aus der Liste abgeschrieben: findet den Eintrag, gilt aber nicht als Beleg |
| Gleicher Name, andere Haushaltsperson (Krankenkasse, Vorsorge, Arbeit …) | eigener Eintrag «… – Name» plus Vorschlag; gemeinsame Verträge wie Miete bleiben einer |
| Einmaliges oder Jährliches mit gleichem Namen (Flug, Fahrkarte, Offerte, Steuerjahr) | anderer Tag bzw. anderes Jahr = eigener Eintrag; gleicher Termin = bekannter Eintrag, auch anders benannt; ein Termin, der nicht im Dokument steht, gilt nicht |
| Bekannter Eintrag steht nicht wörtlich im Text | `_namensnah` zeigt dem Modell Einträge, deren Wörter und Daten zum Text passen, mit Stand, Beteiligten und Feldnamen |
| Beziehung verkehrt herum oder zwischen falschen Klassen | umdrehen, sonst `ersatz` in der Ontologie, sonst `bezug` mit Vermerk; Person–Firma wird beidseitig an den einzigen Vertrag gehängt |
| Gleiche Angabe, anderer Feldname | neuer Wert ersetzt den alten (`feldname`); spät eingescannte alte Dokumente überschreiben nichts |
| Neuer Vertrag löst alten ab (`ersetzt`) | `zeit.py` beendet den alten, außer es kommen weiter Rechnungen |
| Dokumentdatum in der Zukunft | Datum der Ablage gilt (außer sie nennt es auch, z.B. Bordkarte) |

Neue Fallart: Regel in `ontologie.yaml`/`pruefung.py`, Test in `tests/test_fallarten.py`.

Danach, alles automatisch im letzten Ablage-Schritt:

- `angebote_abschliessen`: Liegt eine Police (oder ein ausdrücklich unterschriebener Vertrag) vor, wird aus «… (Angebot)» der Vertrag; Angebotswerte gelten als überholt.
- `umhaengen`: Die Analyse darf ein falsch zugeordnetes Dokument dem richtigen Eintrag zuordnen. Das gilt auch, wenn dieselbe Datei neu gelesen wird.
- `korrigieren`: Verbindliche Belege (Police, Vertrag, Rechnung, Amtliches) gehen bis 30 Tage auch gegen etwas neuere Mails und Erinnerungen vor.
- `nachbereitung.nachfuehren`: Bereich, Firmengruppe, Zugehörigkeit und Zeitstatus; läuft nach der Ablage und nach `--graph`.

`wissen_aktualisieren.py --aenderungen` zeigt Umhängungen und abgeschlossene Angebote, `--zuruecknehmen ID` macht eine rückgängig.
Im Bericht unter «KORRIGIERT DURCH NEUE DOKUMENTE» steht nur, was wirklich übernommen wurde.

Tests (ohne Modell, erfundene Daten): `~/.local/share/wissen/venv/bin/python -m unittest discover -s tests`

## Lokale Abhängigkeiten

- Python-Umgebung `~/.local/share/wissen/venv` (Python 3.13; direkt genutzt: `mcp`, `sqlite-vec`, `pyyaml`, `olefile`, `segno`, siehe `pyproject.toml`)
- Index `~/.local/share/wissen/index.sqlite`, Status/Ausgabe der Menüleisten-App ebenda
- Ollama mit `bge-m3`; Homebrew `poppler` (`pdftotext`, `pdftoppm`)
- `claude` CLI, Codex (ChatGPT.app oder `codex`), macOS `textutil`, `security`
- Schlüsselbund: Google-OAuth (`wissen-google`; einrichten mit `google_api.py --einrichten client_secret.json`, testen mit `--pruefen`), PDF-Passwörter (`wissen-pdf`)
- MCP-Server lassen sich in den Einstellungen dazuschalten; von Hand geht es so. `google` nur für den Drive-Ordner: `claude mcp add --scope local google -- <venv-python> module/google/google_mcp.py` (im Drive-Ordner ausführen); ebenso `tesla` mit `module/mobilitaet/anschluesse/tesla_mcp.py`
- MCP `gesundheit` für alle Ordner: `claude mcp add --scope user gesundheit -- <venv-python> <repo>/module/gesundheit/gesundheit_mcp.py`; schreibende Tools unter `permissions.ask` in `~/.claude/settings.json`
- Schlüsselbund `wissen-tesla`: Client, Anmeldung und privater Schlüssel der Tesla Fleet API; der öffentliche liegt auf der eigenen Website (Einstellung `tesla_domain`) unter `.well-known/`
- QR-Einzahlungsscheine: `module/finanzen/scheine.py` (Ablagelauf, Schritt 4) meldet neue PDFs, `dienst/app/slips.py` liest den Swiss-QR-Code (ohne Modell),
  ordnet ihn über `match` einem Planposten zu und wählt den nächsten unbenutzten Schein. Die Planseite zeigt ihn je Rechnung und vermerkt «bezahlt»
  (Tabelle `bill_payments`); bis zur Buchung in den Bankdaten bleibt der Betrag vom Saldo abgezogen. Nach einem neuen Planposten: `scheine.py --alle`.
  Ein Schein mit `standing = 1` (Tabelle `pay_slips`) gilt jeden Monat; ist sein Betrag offen, setzt der Code den Betrag aus dem Plan ein.
- `module/finanzen/dienst/` (hier im Repository, eigene `.venv`: `uv sync`) für den Finanz-Sync; `finanzen.py` liest deren Datenbank
- MCP-Registrierung von `wissen/mcp_server.py`: `.mcp.json` im Ablageordner, `~/.claude.json`, `~/.codex/config.toml`

## Einrichten / neu bauen

```sh
./einrichten.sh        # neuer Computer: siehe oben; sonst: baut scan_sortierer/ocr und die Menüleisten-App (LaunchAgent <Kennung>.ablagemenue), richtet die nächtliche Sicherung ein (<Kennung>.sicherung)
```

## Gesundheitszwilling

`module/gesundheit/gesundheit.py` führt Messwerte, Diagnosen, Medikamente, Eingriffe und Untersuchungen in einer eigenen lokalen Datenbank
(`~/.local/share/gesundheit/gesundheit.sqlite`, Rechte 0600), je Eintrag mit Quelle. Befunde kommen als JSON hinein
(`--einlesen`, je Quelle ersetzend; Aufbau bei `befund_einlesen`). Originalwert und -einheit bleiben stehen, für den Verlauf gilt die feste
Einheit aus `KATALOG`; unbekannte Grössen und Einheiten lehnt das Einlesen ab. `--zeigen [suchwort]` gibt den Überblick als JSON aus.
`--apple-health export.zip` liest einen Export der Apple-Health-App (Regeln gegen Doppelzählung in `module/gesundheit/anschluesse/apple_health.py`); jeder neue
Export ersetzt den vorigen. Einzelwerte von Blutdruck und Gewicht bleiben erhalten, alles andere wird zu Tageswerten.
`--ausschliessen ZEIT GRUND` entfernt eine fremde Messung (z.B. andere Person am Gerät) dauerhaft, auch aus späteren Exporten.
Gesundheitsplan (Termine und To-dos auf `#/gesundheit`): `module/gesundheit/gesundheitsplan.py --einlesen plan.json` legt Punkte an oder aktualisiert sie, `--zeigen` gibt ihn aus. Inhalte liegen nur in der lokalen Gesundheitsdatenbank; abgehakte Schritte und selbst gesetzte Termine überstehen jedes Einlesen. Darstellung: `gesundheit-plan.js`/`.css`.
Körpermasse (Gruppe «Körpermasse» im `KATALOG`: Umfänge und Längen in cm) zeichnet `gesundheit-koerper.js` als Figur mit Massbändern; dieselbe Form nutzt die Figur oben auf der Seite, sobald Grösse und Masse erfasst sind. Ein Eintrag mit `daten.art = "koerper"` liefert gemessene Breiten, Höhen und die Nachmessung.
Aufnahmen und Dateien, die nicht ins Drive dürfen, liegen neben der Datenbank unter `dateien/` (Quelle mit `lokal` statt `pfad`); der Leitstand liefert sie über `/gesundheit-datei` aus. Sie sind nicht Teil der verschlüsselten Sicherung.
Die Seite besteht aus `gesundheitseite.js` (Aufbau), `gesundheit-basis.js` (Figur, Bereiche), `gesundheit-koerper.js` (Körpermasse), `gesundheit-diagramme.js` und `gesundheit.css` in `leitstand/static/`.
Die Sicherung im Drive ist verschlüsselt, der Schlüssel liegt im macOS-Schlüsselbund (Dienst `wissen-gesundheit`). Ohne ihn ist sie wertlos.
Echte Werte gehören nie ins Repository, auch nicht in Tests.

**MCP `karriere`** (`module/karriere/karriere_mcp.py`, Logik in `module/karriere/bewerbung.py`): `bewerbung_beginnen` legt die Ausschreibung ab und liefert Stamm-Lebenslauf,
belegte Zusatzangaben (`fakten.json`) und Schreibregeln; das Modell der Sitzung schreibt; `bewerbung_erstellen` baut mit Chrome (ohne Netz) Lebenslauf (gestaltet und einspaltig für
ATS) und Anschreiben als PDF und prüft: Zahlen und Namen ohne Beleg, vertrauliche Namen, Begriffe der Ausschreibung, Seitenzahl, Lesbarkeit als Text. Die Prüfung erkennt keine falschen
Aussagen ohne Zahl oder Namen, darum vor dem Versand lesen. Firma, Ort und Zeitraum sind gesperrt, der CV-Builder (Ordner mit `index.html`, `app.js`, `styles.css`, `data.js`) bleibt unverändert,
verschickt wird nichts. Ordner: Einstellungen → Karriere.

**WhatsApp** (`module/whatsapp/`, bei neuer Einrichtung aus): `installieren.sh` holt und baut [whatsapp-mcp](https://github.com/verygoodplugins/whatsapp-mcp) in fester Version nach
`~/.local/share/whatsapp-mcp/app`; Kopplung und Nachrichten liegen dort unter `whatsapp-bridge/store/` (unverschlüsselt, nicht gesichert). `bruecke.py` läuft als Dienst `<Kennung>.whatsapp`
(Port 8794, nur lokal, mit Token) und startet nur bei Änderungen am Modul neu (`nur_eigene`). Ins Protokoll `~/.local/share/wissen/whatsapp.log` kommen nur Warnungen und Fehler, keine Nachrichten.
Koppeln und Zustand: `#/whatsapp`. Die Tools `send_*` und `mark_messages_read` gehören in Claude Code unter `permissions.ask`. Es ist eine inoffizielle Anbindung: keine Massen- oder automatischen Nachrichten.

**MCP `gesundheit`** (`module/gesundheit/gesundheit_mcp.py`, Logik in `module/gesundheit/gesundheitspflege.py`): lesen (`ueberblick`, `werte`, `eintraege`, `plan`, `datenmodell`, `sql` nur lesend), erfassen und korrigieren,
Plan pflegen, Apple-Health-Export einlesen. Jede Änderung steht mit dem Stand davor und danach in der Tabelle `aenderungen` und lässt sich zurücknehmen, danach folgt die verschlüsselte Sicherung.
Einträge aus Apple Health sind schreibgeschützt, weil der nächste Export sie ersetzt. Ein Export mit deutlich weniger Werten als bisher wird abgelehnt. Neue Messgrössen kommen in `eigene_groessen`.
Erwartete Fehler gehen als `ToolError` hinaus: mcp 2.x verschluckt den Text aller anderen Ausnahmen.

**Signalnetz** (`module/gesundheit/gesundheitssignale.py`, Anzeige `module/gesundheit/leitstand/gesundheit-signale.js`): Geräte, Basissignale und Ergebnisse mit ihren Verbindungen, dazu der Stand jedes Signals aus den vorhandenen Werten. Die Inhalte liegen nur lokal: `gesundheitssignale.py --einlesen signale.json` ersetzt das Netz, der Aufbau steht im Kopf der Datei.
