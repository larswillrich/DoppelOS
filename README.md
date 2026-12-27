<div align="center">

# DoppelOS

### Your life's paperwork, understood. On your own Mac.

DoppelOS turns the documents of your life into a private digital twin.<br>
It files them, reads them and links them into one picture: contracts, deadlines, money, health, people.<br>
Then you just ask.

![macOS](https://img.shields.io/badge/macOS-only-000000?logo=apple&logoColor=white)
![Local first](https://img.shields.io/badge/data-stays%20on%20your%20Mac-2ea44f)
![Claude](https://img.shields.io/badge/works%20with-Claude%20Code-D97757)
![MCP](https://img.shields.io/badge/MCP-servers%20included-5A45FF)
![Licence MIT](https://img.shields.io/badge/licence-MIT-blue)

![Overview with invented demo data](docs/bilder/lage.png)

<sub>All screenshots show the built-in demo: Nora Muster and her invented paperwork.</sub>

</div>

---

## Ask your life a question

> *Am I covered if my bike gets stolen?*<br>
> *When can I cancel my health insurance, and what did it cost last year?*<br>
> *Which contracts am I still paying for that I no longer use?*<br>
> *What is due in the next 30 days?*<br>
> *How has my blood pressure changed since spring?*<br>
> *How much can I move to my everyday account today without missing a bill?*

DoppelOS answers from **your documents, your bank data and your health records**, and every answer names its source file.
No upload to a cloud service, no new account and no subscription. The databases live on your Mac, and your documents stay in a folder you choose.

## What it does

<table>
<tr>
<td width="50%" valign="top">

### 📥 Files everything for you
Drop downloads, scans and mail attachments into one inbox. DoppelOS reads them (OCR included), names them
`YYYY-MM-DD_Type_Sender.pdf` and sorts them into your folder structure. It also unpacks ZIPs and catches duplicates.

### 🔎 Finds anything
Hybrid search by meaning and by keyword across every page you own, with a local embedding model.
Policy numbers, IBANs and plate numbers are matched exactly, whatever the separators.

### 🕸️ Connects the dots
A knowledge graph of people, companies, contracts, accounts, vehicles and proceedings, built from the text,
each fact pointing to its document. New documents correct old facts instead of piling up.

</td>
<td width="50%" valign="top">

### ⏰ Never misses a deadline
Notice periods, payment dates and appointments are pulled out of letters and policies, then shown on one
board next to your own to-do list. Stale items fall asleep on their own.

### 🎯 Thinks with your goals
Write down what matters to you in `Ziele.md`. Every new document is checked against those goals and your
current situation, and DoppelOS tells you what changed and what to do next.

### 🧩 Plugs into Claude
MCP servers for documents, graph, finances, health, mail and calendar. Open Claude Code in your document folder
and it can work with all of them. Tools that change something are separate from the ones that read.

</td>
</tr>
</table>

![Knowledge graph](docs/bilder/graph.png)

## Modules: take what you need

The core always runs. Everything else is a module you switch on or off in the settings.

| | Module | What you get |
|---|---|---|
| 💶 | **Finances** | Accounts, spending, monthly plan, assets and salary history. Reads camt.053 (most Swiss and many European banks), any PSD2 bank via Enable Banking, the Revolut CSV and the UBS PDF |
| ❤️ | **Health** | Lab values, blood pressure, sleep and weight from your Apple Health export, plus diagnoses, medication and a prevention plan. Encrypted backup |
| 💼 | **Career** | Current contract, applications with their status, recruiters, a CV built from your documents, salary over the years |
| 🚗 | **Mobility** | Vehicles with leasing, insurance, service dates and costs; optional read-only Tesla connection |
| 💬 | **WhatsApp** | Lets Claude search, read and (after asking) send your WhatsApp messages. Off by default: an unofficial linked device, WhatsApp may ban the account |
| ✉️ | **Mail & calendar** | Pulls relevant attachments out of Gmail (read-only), and gives Claude your calendar, tasks and contacts |

<table>
<tr>
<td width="50%"><img src="docs/bilder/finanzen.png" alt="Monthly plan"><br><sub><b>Finances:</b> the monthly plan says what can move to your everyday account today</sub></td>
<td width="50%"><img src="docs/bilder/gesundheit.png" alt="Health"><br><sub><b>Health:</b> your values on a body map, with reference ranges</sub></td>
</tr>
<tr>
<td colspan="2"><img src="docs/bilder/zeit.png" alt="Timeline"><br><sub><b>Time:</b> work, homes, education, insurance and accounts over the years, derived from your documents</sub></td>
</tr>
</table>

## How it works

```mermaid
flowchart LR
    A["Downloads, scans,<br>mail attachments"] --> B["Filing<br>OCR · naming · sorting"]
    B --> C[("Your document folder<br>(any folder, also a cloud drive)")]
    C --> D["Index<br>local embeddings + full text"]
    D --> E["Knowledge graph<br>entities · relations · deadlines"]
    E --> F["Analysis against<br>your goals"]
    E --> G["Cockpit<br>127.0.0.1"]
    E --> H["MCP servers<br>for Claude"]
    I["Bank files / bank API"] --> J["Finances"] --> G
    K["Apple Health export"] --> L["Health"] --> G
```

One click on **Start** in the menu bar runs the whole chain: fetch, file, index, update the graph and analyse.
Claude reads and files the documents, while search, OCR and embeddings run locally.

## Try it in two minutes

The demo runs next to a real installation and never touches it: it gets its own home folder, `~/DoppelOS-Demo`.

```sh
git clone <this-repository-url> ~/dev/DoppelOS && cd ~/dev/DoppelOS
brew install uv poppler
uv venv --python 3.13 ~/.local/share/wissen/venv
uv pip install --python ~/.local/share/wissen/venv/bin/python -r pyproject.toml
(cd module/finanzen/dienst && uv sync)                  # optional: the finance pages
~/.local/share/wissen/venv/bin/python demo/demo.py      # → http://127.0.0.1:18787
```

## Install for real

You need a Mac with Apple's command line tools, [Homebrew](https://brew.sh) and a [Claude Code](https://claude.com/claude-code) login.
[Ollama](https://ollama.com) with `bge-m3` is recommended for search by meaning.

1. Clone to `~/dev/DoppelOS` (outside any cloud folder) and run `./einrichten.sh`. It installs what is missing, builds the menu bar app,
   registers the local services and a nightly backup, and opens the settings.
2. Enter your name, your document folder and the folders to collect from, then pick your country.
   **Save and set up** creates whatever is missing and leaves existing files alone.
3. Under **App and modules**, name your app (it becomes *NoraOS*, *BenOS* …) and switch off what you don't need.
   **This computer** lists any missing program or access, with the command that fixes it.
4. Drop a few files into `Input/` and press **Start** in the menu bar.

Moving to a new Mac: copy `einstellungen.json` and `profilbild.jpg` from `~/.local/share/doppelos/`. Keychain access has to be set up again.

## Make it yours

Nothing personal lives in the code. Everything comes from places you own:

| What | Where |
|---|---|
| Name, folders, country, modules, mail rules, models | Settings page (`~/.local/share/doppelos/einstellungen.json`) |
| Country: currency, time zone, number format, local terms | `pakete/laender/` (Switzerland, Germany and Austria included; one JSON file per country) |
| Life areas and contract rules | `pakete/themen/`, or your own folder via `DOPPELOS_PAKETE` |
| How documents are filed, your goals | `_System/Scan-Sortierer/Ablage-Regeln.md` and `_System/Ziele/Ziele.md` in your document folder |
| Bank access | `module/finanzen/dienst/.env` (see `.env.example`) |
| Salary account and everyday account | Plan page of the finance module (roles, not bank names) |

## Built as a kit

```
wissen/ leitstand/ menueleiste/ scan_sortierer/   core: filing, search, graph, timeline, deadlines, goals, cockpit, menu bar
module/<id>/modul.json                            a module declares its MCP server, service, pages, menu button and backup steps
module/<id>/haken.py                              optional hooks into the core: tools, graph details, status, setup checks
module/<id>/anschluesse/                          connections to outside services (Tesla, Apple Health, Google …)
pakete/themen/  pakete/laender/                   knowledge as data: life areas, contract rules, countries
```

A new module is a folder with a `modul.json`, and nothing in the core names it. Read [docs/MODULE.md](docs/MODULE.md) to build one.

## Privacy, by design

- **Local only.** Every server listens on `127.0.0.1` and refuses requests from other websites. Databases live in `~/.local/share`,
  never in a synced folder; backups into your cloud folder are consistent snapshots, and the health backup is encrypted.
- **Secrets in the keychain.** Credentials go into the macOS keychain or a git-ignored `.env`.
- **Models without tools.** The text of your documents goes to the model that files and analyses them (Claude, or Codex for mail
  if you choose it). Those runs have no access to connectors or other tools, so nothing in a document can make them act.
- **Reading and writing are separate tools.** Let Claude Code ask before every change with `permissions.ask`.
- **The repository stays clean.** `tests/test_neutral.py` keeps paths, addresses, account numbers and keys out of the code.
  Add your own words to `~/.local/share/doppelos/privat.txt`.

## Good to know

- **Early and personal in origin.** It runs every day on one Mac. A second Mac has not been tried yet, so expect rough edges and
  [open an issue](../../issues) when you hit one.
- **It shows what your documents say.** It gives no medical, legal, tax or financial advice. OCR and models make mistakes, so check the source.
- **Built for German-speaking countries.** The interface is in German and English; code, comments and internal docs are German.
- **Under the hood:** [docs/TECHNIK.md](docs/TECHNIK.md) (German) and the finance app in [module/finanzen/dienst/README.md](module/finanzen/dienst/README.md).

```sh
~/.local/share/wissen/venv/bin/python -m unittest discover -s tests     # core and modules
(cd module/finanzen/dienst && .venv/bin/python -m pytest -q)           # finance app
```

## Licence

[MIT](LICENSE). Bundled libraries: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
