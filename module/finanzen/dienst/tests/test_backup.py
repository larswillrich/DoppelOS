import sqlite3

from app import backup, config


def _db(path, rows):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE t (x)")
    c.executemany("INSERT INTO t VALUES (?)", [(r,) for r in rows])
    c.commit()
    c.close()


def test_backup_writes_consistent_copy_and_restore_brings_it_back(tmp_path, monkeypatch):
    live, bak = tmp_path / "local" / "finance.db", tmp_path / "drive" / "finance-backup.sqlite"
    live.parent.mkdir()
    _db(live, [1, 2, 3])
    monkeypatch.setattr(config, "DB_PATH", live)
    monkeypatch.setattr(config, "BACKUP_PATH", bak)
    monkeypatch.setattr(config, "ARCHIVE_DIR", tmp_path / "local" / "archive")

    assert backup.backup() == bak
    assert not bak.with_name(bak.name + ".tmp").exists()
    assert sqlite3.connect(bak).execute("SELECT COUNT(*) FROM t").fetchone()[0] == 3

    assert backup.restore_if_missing() is False  # live DB present: never overwritten
    live.unlink()
    assert backup.restore_if_missing() is True
    assert sqlite3.connect(live).execute("SELECT COUNT(*) FROM t").fetchone()[0] == 3


def test_backup_disabled_without_path(monkeypatch):
    monkeypatch.setattr(config, "BACKUP_PATH", None)
    assert backup.backup() is None
    assert backup.restore_if_missing() is False


def test_archive_is_mirrored_and_restored(tmp_path, monkeypatch):
    live, bak = tmp_path / "local" / "finance.db", tmp_path / "drive" / "finance-backup.sqlite"
    arch = tmp_path / "local" / "archive"
    (arch / "ubs").mkdir(parents=True)
    (arch / "ubs" / "a.xml").write_text("one")
    _db(live, [1])
    monkeypatch.setattr(config, "DB_PATH", live)
    monkeypatch.setattr(config, "BACKUP_PATH", bak)
    monkeypatch.setattr(config, "ARCHIVE_DIR", arch)

    backup.backup()
    assert (bak.parent / "archive" / "ubs" / "a.xml").read_text() == "one"
    (arch / "ubs" / "b.xml").write_text("two")
    backup.backup()  # only the new file is copied
    assert sorted(p.name for p in (bak.parent / "archive" / "ubs").iterdir()) == ["a.xml", "b.xml"]

    live.unlink()
    for f in (arch / "ubs").iterdir():
        f.unlink()
    assert backup.restore_if_missing() is True
    assert (arch / "ubs" / "b.xml").read_text() == "two"
