# PersonalAccountManager

A local app that brings bank statements and transactions from your banks into one place
and shows them on a dashboard, with a monthly plan built on two account roles: the **salary account** (salary in, bills
and a reserve for annual payments out) and the **everyday account** (gets a monthly transfer). Which bank plays which role
and how it is called on screen is set on the plan page (Checks & settings). Amounts are shown in the base currency
of the DoppelOS region setting (or `BASE_CURRENCY` / `NUMBER_LOCALE` in `.env`).

Bank connectors (pick what your banks offer): **camt.053** (ISO 20022, used by most Swiss and many European banks),
**Enable Banking** (PSD2 aggregator for thousands of European banks, built and tested with Revolut), the **Revolut CSV**
export, the **UBS PDF** transaction list and **your own readers** for the PDF statements of any other bank. Everything stays on your machine: SQLite database plus an archive of
every raw file and API response in `DATA_DIR` (default `data/`, recommended `~/.local/share/PersonalAccountManager`).

### Where the data lives
- `DATA_DIR` holds `finance.db`, `archive/` and `inbox/`. Keep it on a **local disk** outside the repo. Never run the
  live SQLite file inside Google Drive/iCloud/Dropbox: the sync client can copy it mid-write and corrupt it.
- `BACKUP_PATH` (optional) gets a consistent snapshot after every sync (SQLite backup API + atomic rename), so it is
  safe to point it into a synced folder. If `finance.db` is missing (e.g. new Mac), the app restores it from there on start.
  Manual backup: `uv run python -m app.cli backup`.
- `data/`, `.env` and `*.pem` are git-ignored, so the repo never contains bank data or keys.

```
./start.sh          # opens http://localhost:8000
```
Or from the macOS menu bar: the app → **Finances** starts the server in the background (if needed) and opens the site.

Click **Sync all**. That does two things:
1. Scans `DATA_DIR/inbox/` and every folder in `WATCH_DIRS` (e.g. `~/Downloads`) for new bank files.
   It recognises camt.053 (`.xml`/`.zip`), Revolut CSVs and UBS PDFs, skips files it has already imported
   (by SHA-256) and ignores everything else.
2. Fetches new transactions through Enable Banking, if you have connected it. Each fetch re-reads 7 days of overlap so late bookings are caught.

Duplicates are dropped by a stable transaction id, so syncing again is always safe.

## Data sources

The notes below describe the banks the connectors were built with; camt.053 and Enable Banking work the same way for other banks.

| Bank | Route | Status |
|---|---|---|
| UBS | **camt.053** (ISO 20022 end-of-day statement) | Parser done. Works with E-Banking downloads now, and with the same files delivered via bLink later. |
| UBS | **PDF "Account transactions"** (Digital Banking → Transactions → PDF) | Parser done (`ubs_pdf.py`, needs `brew install poppler`). Self-check on every import: balance chain + footer totals. Overlapping exports are deduplicated. **Routine:** export now and then, save the PDF into the UBS folder listed in `WATCH_DIRS` and click **Sync all**, or use **Import files**. |
| UBS | **bLink** (SIX) | Not a direct connection: bLink only delivers to registered *bLink participant* software. See below. |
| Any other bank | **PDF statements** | Put a small reader into `DATA_DIR/statement_layouts/<name>.py`; it stays on your computer (contract in `app/connectors/own_layouts.py`, example in `tests/test_own_layouts.py`). Add the folder with the PDFs to `WATCH_DIRS`. |
| Revolut | **Enable Banking** (licensed AIS aggregator, PSD2) | Connector done: one-time consent of up to 180 days, then automatic. |
| Revolut | CSV statement export | Parser done. Use it for backfill or as a fallback. |

### UBS: camt.053 now, bLink later
1. In UBS E-Banking go to *Payments → Report settings* and activate the **camt.053 end-of-day report**
   for your accounts. bLink also requires this step.
2. Download the camt.053 files (single XML or ZIP) into `~/Downloads` or `DATA_DIR/inbox/`, then click **Sync all**.
3. **bLink.** UBS releases data via bLink only to software that SIX has registered as a bLink participant
   (accounting tools, multibanking apps). You approve it in the UBS Access App. A personal app cannot join
   bLink without its own SIX participation contract. The realistic options are:
   - find a registered participant that hands you the camt.053 files (or exposes them via API) and feed those into this app, or
   - ask UBS or SIX whether a private-client service user with technical API access is available.
   The parser does not change in either case. Only the delivery mechanism does.

### Revolut: Enable Banking
1. Sign up at enablebanking.com and create an application. *Restricted production*, which links your own
   accounts, is free for personal use. Download the generated private key `.pem`.
2. Register the redirect URL `http://localhost:8000/api/connect/enablebanking/callback`. If only https is
   accepted, use an https tunnel, or register any https URL and copy the `code` parameter manually.
3. Copy `.env.example` to `.env` and fill in `ENABLE_BANKING_APP_ID` and `ENABLE_BANKING_KEY_PATH`.
4. Check the exact bank name and country for your Swiss Revolut (Revolut Bank UAB) account:
   `uv run python -m app.cli aspsps LT`. Adjust `ENABLE_BANKING_ASPSP_*` if needed.
5. Click **Connect Revolut** and log in at Revolut. Right after the login the app fetches the **full history** in the
   background (banks release older data only in the first minutes after a login, later syncs get ~90 days; see
   `INITIAL_HISTORY_DAYS`). After that, **Sync all** fetches what is new. To pull the full history again later,
   click **Connect Revolut** again (or right after it: `uv run python -m app.cli backfill 2015-01-01`).

> Don't mix CSV and API for the **same period** of the same Revolut pocket. The two sources produce
> different transaction ids, so overlapping imports would double-count. Use the CSV only for history
> older than the API window.

## Salary history
Page **/salary**: pay per year and per month since the first job, career steps per employer, year table,
and every stored payment with its source document. Shown in CHF or EUR (yearly average rates, `app/salary.py`).
The data lives only in the app database (table `salary_entries`, backed up after every change).
New months: **Add payslips** on the page, `uv run python -m app.cli payslips <pdf…>`, or the form under “Payments & sources”.
Built in are Swiss wage sheets with wage type numbers (500 BRUTTOLOHN, 800 NETTOLOHN). For any other employer put a small reader into
`DATA_DIR/payslip_layouts/<name>.py`; it stays on your computer (see `own_layouts` in `app/salary.py` and the example in `tests/test_salary.py`).

## Layout
```
app/
  main.py                # FastAPI: sync, upload, consent flow, read API
  sync.py                # orchestrates one-click sync
  backup.py              # snapshot to BACKUP_PATH after each sync, restore when DB is missing
  db.py / models.py      # SQLite schema + common data model
  connectors/
    camt053.py           # any bank's camt.053 (any version, ZIP or XML, splits collective bookings)
    revolut_csv.py       # Revolut CSV export
    own_layouts.py       # loads your own PDF statement readers from DATA_DIR
    enable_banking.py    # bank API via Enable Banking (bank set in .env)
static/                  # dashboard (vanilla JS + Chart.js)
tests/                   # parser + sync tests with synthetic fixtures
```

Tests: `uv run python -m pytest`  ·  Headless sync: `uv run python -m app.cli sync`

## MCP server "finanzen"
`app/mcp_server.py` exposes the app to Claude (stdio, mcp 2.x): `heute` (how much can go to the everyday account now), `monatsplan`,
`prognose_lohnkonto`, `jahreszahlungen`, `pruefergebnisse`, `konten`, `buchungen`, `monatsuebersicht`, `ausgabenanalyse`,
`frei_verfuegbar_vs_ausgaben`, `vermoegen`, and the write actions `kontostand_eintragen`, `kontostand_zuruecksetzen`,
`plan_posten_aendern`, `haendler_kategorie_setzen`, `synchronisieren`. Switch it on in the app's settings (MCP servers) or register it by hand:
```json
"finanzen": {"type": "stdio", "command": "<repo>/.venv/bin/python", "args": ["<repo>/app/mcp_server.py"]}
```
