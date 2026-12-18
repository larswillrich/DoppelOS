# DoppelOS

**Your private digital twin, running on your own Mac.**

DoppelOS files your documents, reads them, and turns them into one picture of your life: contracts, deadlines, money, health, people and how they
belong together. You ask questions in plain words and get answers with sources. Documents, databases and accounts stay on your computer.

![Overview with invented demo data](docs/bilder/lage.png)

| | |
|---|---|
| **Filing** | Collects downloads, scans and (optionally) mail attachments, reads them with OCR and sorts them into your folder structure |
| **Search** | Meaning and keywords over every document, with a local embedding model |
| **Knowledge graph** | People, companies, contracts, accounts and deadlines, each with its source document |
| **Cockpit** | Local website: overview, graph, timeline, library, deadlines, goals, to-dos. German and English |
| **Mail and calendar** *(module)* | Mail attachments into the filing (read-only), Gmail, calendar, tasks and contacts for Claude |
| **Finances** *(module)* | Accounts, spending, monthly plan, assets and salary from bank files or a read-only bank connection |
| **Career** *(module)* | Current job, applications, recruiters, CV and salary history |
| **Health** *(module)* | Lab values, devices, Apple Health export, diagnoses and a plan, in an encrypted backup |
| **Mobility** *(module)* | Vehicles with leasing, insurance and deadlines; read-only Tesla connection |
| **MCP servers** | Claude can use all of the above in a session in your document folder; each server can be switched on or off |

![Knowledge graph](docs/bilder/graph.png)

## Try it with invented data

Runs next to a real installation and never touches it: the demo gets its own home folder `~/DoppelOS-Demo`.

```sh
git clone <this repository> ~/dev/DoppelOS && cd ~/dev/DoppelOS
brew install uv poppler
uv venv --python 3.13 ~/.local/share/wissen/venv
uv pip install --python ~/.local/share/wissen/venv/bin/python -r pyproject.toml
(cd module/finanzen/dienst && uv sync)                       # optional, for the finance pages
~/.local/share/wissen/venv/bin/python demo/demo.py           # http://127.0.0.1:18787
```

## Install

You need a Mac with Apple's command line tools and [Homebrew](https://brew.sh), and a [Claude Code](https://claude.com/claude-code) login: Claude reads and files
the documents. Ollama with `bge-m3` is recommended for searching by meaning.

1. `git clone` the repository to `~/dev/DoppelOS` (outside any cloud folder) and run `./einrichten.sh`. It installs what is missing, builds the menu bar
   app, registers the local services and a nightly backup, and opens the settings page.
2. Enter your name, your document folder and the folders to collect from. “Save and set up” creates missing folders and basic files; what exists stays as it is.
3. Under “App and modules” you choose the app's name and switch off what you don't need. “This computer” lists missing programs and access, each with its command.
4. Put a few files into `Input/` and press **Start** in the menu bar.

Moving to a new Mac: copy `einstellungen.json` and `profilbild.jpg` from `~/.local/share/doppelos/`. Access stored in the keychain has to be set up again.

## Building blocks

The core (filing, search, graph, timeline, deadlines, goals, cockpit) always runs. Modules plug into it and can be switched on and off; connections
(Tesla, Apple Health, Google) belong to a module; knowledge packages are plain data: life areas, contract rules and the folder template.

```
wissen/ leitstand/ menueleiste/ …   core
module/<id>/modul.json              what a module adds: MCP server, service, pages, menu button, fetch and backup steps
module/<id>/haken.py                optional hooks into the core (tools, graph details, status, setup checks)
pakete/themen/*.json                one life area per file
```

A new module needs a folder with a `modul.json`; nothing in the core names it. See [docs/MODULE.md](docs/MODULE.md).

## Make it yours

Nothing personal lives in the code. Everything comes from places you own:

| What | Where |
|---|---|
| Name, folders, mail rules, modules, models | Settings page (`~/.local/share/doppelos/einstellungen.json`) |
| How documents are filed, your goals | `_System/Scan-Sortierer/Ablage-Regeln.md` and `_System/Ziele/Ziele.md` in your document folder |
| Bank access, names for transfers | `module/finanzen/dienst/.env` (see `.env.example`) |
| Shops and how to categorise them | Finance pages, or `~/.local/share/PersonalAccountManager/merchant_rules.json` |
| Payslip layouts of your employers | `~/.local/share/PersonalAccountManager/payslip_layouts/` |

## Privacy

- All servers listen on `127.0.0.1` only and refuse requests from other websites. Databases live in `~/.local/share`, credentials in the macOS keychain or the git-ignored `.env`.
- Text of documents (and mails, if enabled) goes to the model that files and analyses them: Claude, and Codex if you choose it for mails.
  Those runs have no access to connectors or other tools. Search and text recognition run locally.
- `tests/test_neutral.py` stops paths, addresses, account numbers and keys from getting into the repository. Add your own terms, one pattern per line, to
  `~/.local/share/doppelos/privat.txt`.

## Good to know

- Early and personal in origin: it runs every day on one Mac. Setting it up on a second one has not been tested yet, so expect rough edges.
- It shows what your documents say. It gives no medical, legal, tax or financial advice, and text recognition and models make mistakes: check the source.
- macOS only. Country packages exist for Switzerland, Germany and Austria (`pakete/laender/`); the region setting picks currency, time zone and number format. The finance module reads camt.053, Enable Banking, Revolut CSV and UBS PDF; its monthly plan works with two account roles (salary account, everyday account) you name yourself.
- Code and comments are German, the interface is German and English.
- Details: [docs/TECHNIK.md](docs/TECHNIK.md), modules and knowledge packages in [docs/MODULE.md](docs/MODULE.md) (both German), finance app in [module/finanzen/dienst/README.md](module/finanzen/dienst/README.md).

```sh
~/.local/share/wissen/venv/bin/python -m unittest discover -s tests
(cd module/finanzen/dienst && .venv/bin/python -m pytest -q)
```

## Licence

[MIT](LICENSE). Bundled libraries: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
