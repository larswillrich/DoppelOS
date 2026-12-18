"""Runtime configuration, loaded from environment / .env."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data")).expanduser()
DB_PATH = DATA_DIR / "finance.db"
ARCHIVE_DIR = DATA_DIR / "archive"  # copies of every imported file / raw API payload
INBOX_DIR = DATA_DIR / "inbox"
# Optional: consistent copy of the database after every sync (e.g. into Google Drive). Empty = no backup.
# Keep DATA_DIR itself on a local disk; never run the live SQLite file inside a cloud-synced folder.
BACKUP_PATH = Path(os.environ["BACKUP_PATH"]).expanduser() if os.getenv("BACKUP_PATH") else None

# Extra folders scanned on every sync (e.g. ~/Downloads), comma-separated.
WATCH_DIRS = [INBOX_DIR] + [
    Path(p.strip()).expanduser()
    for p in os.getenv("WATCH_DIRS", "").split(",")
    if p.strip()
]

# Names used to recognise transfers between your own accounts / with family (comma-separated full names).
OWNER_NAMES = [n.strip() for n in os.getenv("OWNER_NAMES", "").split(",") if n.strip()]
FAMILY_NAMES = [n.strip() for n in os.getenv("FAMILY_NAMES", "").split(",") if n.strip()]
# Extra regexes (separated by ";;") for money you put aside, e.g. your rental-deposit account or 3a provider.
# Extra regexes (";;"-separated) for payments made for family members, e.g. their landlord. Label only.
FAMILY_PATTERNS = [p.strip() for p in os.getenv("FAMILY_PATTERNS", "").split(";;") if p.strip()]
SAVINGS_PATTERNS = [p.strip() for p in os.getenv("SAVINGS_PATTERNS", "").split(";;") if p.strip()]

# --- Region: base currency and number format ------------------------------------
# From the DoppelOS settings (region), overridable here. All plan and wealth figures are shown in the base currency.
def _region() -> dict:
    """Region of DoppelOS (wissen/einstellungen.py, defaults from the country package); empty when run on its own."""
    import sys
    kern = ROOT.parents[2] / "wissen"
    if not (kern / "einstellungen.py").is_file():
        return {}
    sys.path.insert(0, str(kern))
    try:
        import einstellungen
        return einstellungen.region()
    except Exception:
        return {}
    finally:
        sys.path.remove(str(kern))


BASE_CURRENCY = (os.getenv("BASE_CURRENCY") or _region().get("waehrung") or "CHF").upper()
NUMBER_LOCALE = os.getenv("NUMBER_LOCALE") or _region().get("zahlenformat") or "de-CH"

# --- Enable Banking (regulated AIS aggregator for many European banks) ----------
ENABLE_BANKING_APP_ID = os.getenv("ENABLE_BANKING_APP_ID", "")
ENABLE_BANKING_KEY_PATH = os.getenv("ENABLE_BANKING_KEY_PATH", "")
ENABLE_BANKING_REDIRECT_URL = os.getenv(
    "ENABLE_BANKING_REDIRECT_URL",
    "http://localhost:8000/api/connect/enablebanking/callback",
)
ENABLE_BANKING_ASPSP_NAME = os.getenv("ENABLE_BANKING_ASPSP_NAME", "")      # bank as Enable Banking names it
ENABLE_BANKING_ASPSP_COUNTRY = os.getenv("ENABLE_BANKING_ASPSP_COUNTRY", "")
# How far back the API sync reaches right after a new consent (days). Banks hand out older history only in the
# first minutes after you log in (PSD2); later syncs get ~90 days. Default ~15 years = everything the bank has.
INITIAL_HISTORY_DAYS = int(os.getenv("INITIAL_HISTORY_DAYS", "5500"))


def ensure_dirs() -> None:
    for d in (DATA_DIR, ARCHIVE_DIR, INBOX_DIR):
        d.mkdir(parents=True, exist_ok=True)
