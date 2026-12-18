"""Backup of the SQLite database to a synced folder (e.g. Google Drive) and restore on a new machine.

The live database must stay on a local disk: cloud sync clients can copy a SQLite file halfway through a write
and corrupt it. Instead, after every change (sync, import, anything saved on a page or through the MCP tools) a
consistent snapshot (SQLite online backup API) is written next to the target and then swapped in with one atomic
rename, so the sync client only ever sees a complete file. The archive of raw imported files and API answers is
mirrored next to it (`archive/`, new files only).
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import threading
from pathlib import Path

from . import config


def backup() -> Path | None:
    """Write a consistent copy of the database to BACKUP_PATH. Returns the path, or None if disabled."""
    target = config.BACKUP_PATH
    if not target or not config.DB_PATH.exists():
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    src = sqlite3.connect(config.DB_PATH)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    os.replace(tmp, target)
    _mirror(config.ARCHIVE_DIR, target.parent / "archive")
    return target


def _mirror(src: Path, dst: Path) -> int:
    """Copy files of `src` that `dst` does not have yet (archive files never change once written)."""
    n = 0
    if not src.is_dir():
        return n
    for f in src.rglob("*"):
        if not f.is_file():
            continue
        out = dst / f.relative_to(src)
        if out.exists() and out.stat().st_size == f.stat().st_size:
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".tmp")
        shutil.copy2(f, tmp)
        os.replace(tmp, out)
        n += 1
    return n


_timer: threading.Timer | None = None
_lock = threading.Lock()


def schedule(delay: float = 5.0) -> None:
    """Back up a few seconds after the last change (many quick edits, e.g. dragging tiles, give one backup)."""
    global _timer

    def run() -> None:
        try:
            backup()
        except Exception as e:  # never break the app over a backup; the next change or sync tries again
            print(f"backup failed: {e}")

    with _lock:
        if _timer:
            _timer.cancel()
        _timer = threading.Timer(delay, run)
        _timer.daemon = False  # let a pending backup finish when the server stops
        _timer.start()


def restore_if_missing() -> bool:
    """New machine / deleted data dir: take the database from the backup. Returns True if restored."""
    target = config.BACKUP_PATH
    if config.DB_PATH.exists() or not target or not target.exists():
        return False
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, config.DB_PATH)
    _mirror(target.parent / "archive", config.ARCHIVE_DIR)
    return True
