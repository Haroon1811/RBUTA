from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any

PASSWORD_ITERATIONS = 600_000
SESSION_HOURS = 24


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _password_digest(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)


class AccountConflictError(ValueError):
    pass


class InvalidCredentialsError(ValueError):
    pass


class AccountRepository:
    def __init__(self, path: str = ":memory:") -> None:
        if path != ":memory:":
            Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role = 'learner'),
                privacy_notice_version TEXT NOT NULL,
                privacy_notice_accepted_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS account_sessions (
                token_hash TEXT PRIMARY KEY,
                account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked_at TEXT
            );
            CREATE INDEX IF NOT EXISTS account_sessions_account_id
                ON account_sessions(account_id);
            CREATE TABLE IF NOT EXISTS learning_progress (
                account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                topic TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('started', 'completed')),
                updated_at TEXT NOT NULL,
                PRIMARY KEY (account_id, topic)
            );
            """
        )
        self._connection.commit()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def health_check(self) -> bool:
        with self._lock:
            return self._connection.execute("SELECT 1").fetchone()[0] == 1

    @staticmethod
    def _public_account(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "email": row["email"],
            "role": row["role"],
            "privacy_notice_version": row["privacy_notice_version"],
            "privacy_notice_accepted_at": row["privacy_notice_accepted_at"],
            "created_at": row["created_at"],
        }

    def create_account(self, email: str, password: str, notice_version: str) -> dict[str, Any]:
        normalized_email = email.strip().casefold()
        salt = secrets.token_bytes(16)
        account_id = str(uuid.uuid4())
        created_at = _iso(_now())
        try:
            with self._lock, self._connection:
                self._connection.execute(
                    """INSERT INTO accounts
                       (id, email, password_salt, password_hash, role,
                        privacy_notice_version, privacy_notice_accepted_at, created_at)
                       VALUES (?, ?, ?, ?, 'learner', ?, ?, ?)""",
                    (
                        account_id,
                        normalized_email,
                        salt.hex(),
                        _password_digest(password, salt).hex(),
                        notice_version,
                        created_at,
                        created_at,
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise AccountConflictError("An account with this email already exists.") from error
        return self.get_account(account_id) or {}

    def get_account(self, account_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
        return self._public_account(row) if row else None

    def accept_privacy_notice(self, account_id: str, notice_version: str) -> dict[str, Any] | None:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """UPDATE accounts SET privacy_notice_version = ?, privacy_notice_accepted_at = ?
                   WHERE id = ?""",
                (notice_version, _iso(_now()), account_id),
            )
            if not cursor.rowcount:
                return None
        return self.get_account(account_id)

    def login(self, email: str, password: str) -> tuple[str, str, dict[str, Any]]:
        normalized_email = email.strip().casefold()
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM accounts WHERE email = ?", (normalized_email,)
            ).fetchone()
        if row is None:
            _password_digest(password, bytes(16))
            raise InvalidCredentialsError("Invalid email or password.")
        salt = bytes.fromhex(row["password_salt"])
        expected = bytes.fromhex(row["password_hash"])
        if not hmac.compare_digest(_password_digest(password, salt), expected):
            raise InvalidCredentialsError("Invalid email or password.")

        token = secrets.token_urlsafe(32)
        created_at = _now()
        expires_at = created_at + timedelta(hours=SESSION_HOURS)
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO account_sessions (token_hash, account_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (_token_hash(token), row["id"], _iso(created_at), _iso(expires_at)),
            )
        return token, _iso(expires_at), self._public_account(row)

    def account_for_token(self, token: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                """SELECT a.* FROM account_sessions s
                   JOIN accounts a ON a.id = s.account_id
                   WHERE s.token_hash = ? AND s.revoked_at IS NULL AND s.expires_at > ?""",
                (_token_hash(token), _iso(_now())),
            ).fetchone()
        return self._public_account(row) if row else None

    def revoke_token(self, token: str) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE account_sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
                (_iso(_now()), _token_hash(token)),
            )

    def export_account(self, account_id: str) -> dict[str, Any] | None:
        account = self.get_account(account_id)
        if account is None:
            return None
        with self._lock:
            sessions = self._connection.execute(
                """SELECT created_at, expires_at, revoked_at FROM account_sessions
                   WHERE account_id = ? ORDER BY created_at""",
                (account_id,),
            ).fetchall()
            progress = self._connection.execute(
                """SELECT topic, status, updated_at FROM learning_progress
                   WHERE account_id = ? ORDER BY updated_at DESC""",
                (account_id,),
            ).fetchall()
        account["sessions"] = [dict(session) for session in sessions]
        account["learning_progress"] = [dict(item) for item in progress]
        return account

    def list_learning_progress(self, account_id: str) -> list[dict[str, str]]:
        with self._lock:
            rows = self._connection.execute(
                """SELECT topic, status, updated_at FROM learning_progress
                   WHERE account_id = ? ORDER BY updated_at DESC""",
                (account_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_learning_progress(self, account_id: str, topic: str) -> dict[str, str] | None:
        normalized_topic = topic.strip().casefold()
        with self._lock:
            row = self._connection.execute(
                """SELECT topic, status, updated_at FROM learning_progress
                   WHERE account_id = ? AND topic = ?""",
                (account_id, normalized_topic),
            ).fetchone()
        return dict(row) if row else None

    def set_learning_progress(
        self, account_id: str, topic: str, status: str
    ) -> dict[str, str]:
        normalized_topic = topic.strip().casefold()
        if status not in {"started", "completed"}:
            raise ValueError("Learning status must be started or completed.")
        if self.get_account(account_id) is None:
            raise ValueError("Account not found.")
        with self._lock, self._connection:
            existing = self._connection.execute(
                "SELECT 1 FROM learning_progress WHERE account_id = ? AND topic = ?",
                (account_id, normalized_topic),
            ).fetchone()
            if existing is None:
                count = self._connection.execute(
                    "SELECT COUNT(*) FROM learning_progress WHERE account_id = ?",
                    (account_id,),
                ).fetchone()[0]
                if count >= 100:
                    raise ValueError("An account can track at most 100 learning topics.")
            self._connection.execute(
                """INSERT INTO learning_progress (account_id, topic, status, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(account_id, topic) DO UPDATE SET
                       status = excluded.status, updated_at = excluded.updated_at""",
                (account_id, normalized_topic, status, _iso(_now())),
            )
        return self.get_learning_progress(account_id, normalized_topic) or {}

    def delete_account(self, account_id: str, password: str) -> bool:
        with self._lock:
            row = self._connection.execute(
                "SELECT password_salt, password_hash FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
        if row is None:
            return False
        salt = bytes.fromhex(row["password_salt"])
        expected = bytes.fromhex(row["password_hash"])
        if not hmac.compare_digest(_password_digest(password, salt), expected):
            raise InvalidCredentialsError("Invalid password.")
        with self._lock, self._connection:
            cursor = self._connection.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        return cursor.rowcount > 0
