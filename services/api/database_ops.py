from __future__ import annotations

import argparse
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def _integrity_check(connection: sqlite3.Connection) -> None:
    result = connection.execute("PRAGMA integrity_check").fetchone()
    if result is None or result[0] != "ok":
        raise ValueError("SQLite integrity check failed.")


def _temporary_path(destination: Path) -> Path:
    descriptor, name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    os.close(descriptor)
    os.chmod(name, 0o600)
    return Path(name)


def backup_database(source: str | Path, destination: str | Path) -> Path:
    source_path = Path(source).expanduser().resolve()
    destination_path = Path(destination).expanduser().resolve()
    if not source_path.is_file():
        raise ValueError("Source database does not exist.")
    if source_path == destination_path:
        raise ValueError("Backup destination must differ from the source database.")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary_path(destination_path)
    try:
        with closing(sqlite3.connect(str(source_path))) as source_connection:
            _integrity_check(source_connection)
            with closing(sqlite3.connect(str(temporary))) as backup_connection:
                source_connection.backup(backup_connection)
                _integrity_check(backup_connection)
        os.replace(temporary, destination_path)
    finally:
        temporary.unlink(missing_ok=True)
    return destination_path


def restore_database(backup: str | Path, destination: str | Path) -> Path:
    backup_path = Path(backup).expanduser().resolve()
    destination_path = Path(destination).expanduser().resolve()
    if not backup_path.is_file():
        raise ValueError("Backup file does not exist.")
    if backup_path == destination_path:
        raise ValueError("Restore destination must differ from the backup file.")
    if Path(f"{destination_path}-wal").exists() or Path(f"{destination_path}-shm").exists():
        raise ValueError("Stop the service and resolve SQLite sidecar files before restoring.")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary_path(destination_path)
    try:
        with closing(sqlite3.connect(str(backup_path))) as backup_connection:
            _integrity_check(backup_connection)
            with closing(sqlite3.connect(str(temporary))) as restored_connection:
                backup_connection.backup(restored_connection)
                _integrity_check(restored_connection)
        os.replace(temporary, destination_path)
    finally:
        temporary.unlink(missing_ok=True)
    return destination_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Back up or restore a Rbuta SQLite database.")
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup")
    backup.add_argument("--database", required=True)
    backup.add_argument("--destination", required=True)
    restore = commands.add_parser("restore")
    restore.add_argument("--backup", required=True)
    restore.add_argument("--database", required=True)
    arguments = parser.parse_args(argv)

    try:
        path = (
            backup_database(arguments.database, arguments.destination)
            if arguments.command == "backup"
            else restore_database(arguments.backup, arguments.database)
        )
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.error(str(error))
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
