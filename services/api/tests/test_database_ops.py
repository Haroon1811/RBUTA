import sqlite3
import stat

import pytest

from services.api.database_ops import backup_database, restore_database


def test_backup_and_restore_preserve_a_consistent_database(tmp_path) -> None:
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backups" / "snapshot.sqlite3"
    restored = tmp_path / "restored.sqlite3"
    connection = sqlite3.connect(source)
    connection.execute("CREATE TABLE entries (value TEXT NOT NULL)")
    connection.execute("INSERT INTO entries VALUES ('before-backup')")
    connection.commit()
    connection.close()

    backup_database(source, backup)
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600

    connection = sqlite3.connect(source)
    connection.execute("UPDATE entries SET value = 'after-backup'")
    connection.commit()
    connection.close()
    restore_database(backup, restored)

    connection = sqlite3.connect(restored)
    assert connection.execute("SELECT value FROM entries").fetchone()[0] == "before-backup"
    connection.close()


def test_backup_rejects_source_as_its_own_destination(tmp_path) -> None:
    database = tmp_path / "source.sqlite3"
    sqlite3.connect(database).close()

    with pytest.raises(ValueError, match="must differ"):
        backup_database(database, database)


def test_restore_rejects_unresolved_sqlite_sidecars(tmp_path) -> None:
    backup = tmp_path / "backup.sqlite3"
    destination = tmp_path / "target.sqlite3"
    sqlite3.connect(backup).close()
    (tmp_path / "target.sqlite3-wal").touch()

    with pytest.raises(ValueError, match="sidecar"):
        restore_database(backup, destination)
