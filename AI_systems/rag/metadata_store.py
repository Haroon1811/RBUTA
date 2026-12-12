from contextlib import contextmanager
from datetime import datetime, timezone
import json
import re
import sqlite3
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from rag.identifiers import chunk_id, content_hash, document_id, metadata_hash
from rag.loaders import TextChunk, TextDocument


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_METADATA_PATH = PROJECT_ROOT / "data" / "knowledge.sqlite3"


class SQLiteMetadataStore:
    def __init__(self, db_path: Path = DEFAULT_METADATA_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            access_table_exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'document_access'"
            ).fetchone() is not None
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    doc_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL UNIQUE,
                    file_type TEXT NOT NULL,
                    modified_at REAL,
                    title TEXT,
                    author TEXT,
                    domain TEXT,
                    created_at TEXT,
                    content_hash TEXT NOT NULL DEFAULT '',
                    metadata_hash TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    content_hash TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    UNIQUE(doc_id, chunk_index)
                );
                CREATE TABLE IF NOT EXISTS document_access (
                    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
                    group_name TEXT NOT NULL,
                    PRIMARY KEY(doc_id, group_name)
                );
                CREATE TABLE IF NOT EXISTS ingestion_runs (
                    run_id TEXT PRIMARY KEY,
                    profile_name TEXT NOT NULL,
                    source_dir TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('running', 'succeeded', 'partial', 'failed')),
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    counts_json TEXT NOT NULL DEFAULT '{}',
                    error TEXT
                );
                CREATE TABLE IF NOT EXISTS ingestion_errors (
                    run_id TEXT NOT NULL REFERENCES ingestion_runs(run_id) ON DELETE CASCADE,
                    source TEXT NOT NULL,
                    error TEXT NOT NULL,
                    PRIMARY KEY(run_id, source)
                );
                CREATE TABLE IF NOT EXISTS ingestion_jobs (
                    job_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    idempotency_scope TEXT NOT NULL DEFAULT '',
                    input_hash TEXT NOT NULL,
                    profile_name TEXT NOT NULL,
                    source_dir TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN (
                        'queued', 'running', 'retrying', 'succeeded',
                        'partial', 'quarantined'
                    )),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    lease_owner TEXT,
                    lease_until TEXT,
                    counts_json TEXT NOT NULL DEFAULT '{}',
                    error_type TEXT
                );
                CREATE TABLE IF NOT EXISTS ingestion_store_progress (
                    job_id TEXT NOT NULL REFERENCES ingestion_jobs(job_id) ON DELETE CASCADE,
                    store_name TEXT NOT NULL CHECK(store_name IN (
                        'vector', 'graph', 'relational', 'promotion'
                    )),
                    status TEXT NOT NULL CHECK(status IN (
                        'pending', 'running', 'retrying', 'succeeded', 'quarantined', 'skipped'
                    )),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    item_count INTEGER,
                    error_type TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(job_id, store_name)
                );
                CREATE INDEX IF NOT EXISTS idx_documents_type_source
                    ON documents(file_type, source);
                CREATE INDEX IF NOT EXISTS idx_chunks_document
                    ON chunks(doc_id, chunk_index);
                CREATE INDEX IF NOT EXISTS idx_document_access_group
                    ON document_access(group_name, doc_id);
                CREATE INDEX IF NOT EXISTS idx_ingestion_runs_started
                    ON ingestion_runs(started_at DESC);
                """
            )
            self._ensure_columns(connection, "documents", {
                "title": "TEXT",
                "author": "TEXT",
                "domain": "TEXT",
                "created_at": "TEXT",
                "content_hash": "TEXT NOT NULL DEFAULT ''",
                "metadata_hash": "TEXT NOT NULL DEFAULT ''",
                "metadata_json": "TEXT NOT NULL DEFAULT '{}'",
            })
            self._ensure_columns(connection, "chunks", {
                "content_hash": "TEXT NOT NULL DEFAULT ''",
                "metadata_json": "TEXT NOT NULL DEFAULT '{}'",
            })
            self._ensure_columns(connection, "ingestion_jobs", {
                "idempotency_scope": "TEXT NOT NULL DEFAULT ''",
            })
            fts_exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'chunks_fts'"
            ).fetchone()
            if not fts_exists:
                connection.execute(
                    "CREATE VIRTUAL TABLE chunks_fts USING fts5(chunk_id UNINDEXED, source UNINDEXED, content)"
                )
                connection.execute(
                    """
                    INSERT INTO chunks_fts(chunk_id, source, content)
                    SELECT c.chunk_id, d.source, c.content
                    FROM chunks AS c JOIN documents AS d ON d.doc_id = c.doc_id
                    """
                )
            if not access_table_exists:
                self._backfill_document_access(connection)

    @staticmethod
    def _normalized_access_groups(metadata: dict[str, object], source: str) -> list[str]:
        access_groups = metadata.get("access_groups", [])
        if isinstance(access_groups, str):
            access_groups = [access_groups]
        if not isinstance(access_groups, (list, tuple, set)) or not all(
            isinstance(group, str) and group.strip() for group in access_groups
        ):
            raise ValueError(
                f"Document {source} has invalid access_groups metadata; "
                "use a string or an array of non-empty strings"
            )
        return list(dict.fromkeys(group.strip().casefold() for group in access_groups))

    @classmethod
    def _backfill_document_access(cls, connection: sqlite3.Connection) -> None:
        rows = connection.execute(
            "SELECT doc_id, source, metadata_json FROM documents"
        ).fetchall()
        access_rows = []
        for row in rows:
            metadata = json.loads(row["metadata_json"] or "{}")
            access_rows.extend(
                (row["doc_id"], group)
                for group in cls._normalized_access_groups(metadata, row["source"])
            )
        connection.executemany(
            "INSERT OR IGNORE INTO document_access(doc_id, group_name) VALUES (?, ?)",
            access_rows,
        )

    @staticmethod
    def _ensure_columns(
        connection: sqlite3.Connection,
        table: str,
        columns: dict[str, str],
    ) -> None:
        existing = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
        for name, definition in columns.items():
            if name not in existing:
                connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def health_check(self) -> bool:
        with self._connect() as connection:
            return connection.execute("SELECT 1").fetchone()[0] == 1

    def replace_index(
        self,
        source_dir: Path,
        documents: list[TextDocument],
        chunks: list[TextChunk],
    ) -> int:
        previous_sources = set(self.get_index_state())
        current_sources = {document.source for document in documents}
        return self.sync_index(
            source_dir,
            documents,
            chunks,
            changed_sources=current_sources,
            removed_sources=previous_sources - current_sources,
        )

    def get_index_state(self) -> dict[str, dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                  SELECT d.source, d.content_hash AS document_hash, d.metadata_hash,
                       c.chunk_index, c.content_hash AS chunk_hash
                FROM documents AS d
                LEFT JOIN chunks AS c ON c.doc_id = d.doc_id
                ORDER BY d.source, c.chunk_index
                """
            ).fetchall()
        state: dict[str, dict[str, object]] = {}
        for row in rows:
            entry = state.setdefault(row["source"], {
                "content_hash": row["document_hash"],
                "metadata_hash": row["metadata_hash"],
                "chunk_hashes": [],
            })
            if row["chunk_index"] is not None:
                entry["chunk_hashes"].append((row["chunk_index"], row["chunk_hash"]))
        for entry in state.values():
            entry["chunk_hashes"] = tuple(entry["chunk_hashes"])
        return state

    def start_ingestion_run(self, profile_name: str, source_dir: Path) -> str:
        run_id = uuid4().hex
        started_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO ingestion_runs(run_id, profile_name, source_dir, status, started_at)
                VALUES (?, ?, ?, 'running', ?)
                """,
                (run_id, profile_name, str(Path(source_dir).resolve()), started_at),
            )
        return run_id

    def finish_ingestion_run(
        self,
        run_id: str,
        status: str,
        counts: dict[str, object] | None = None,
        error: str | None = None,
    ) -> None:
        if status not in {"succeeded", "partial", "failed"}:
            raise ValueError("An ingestion run can only finish as succeeded, partial, or failed")
        stored_status = "succeeded" if status == "partial" else status
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE ingestion_runs
                SET status = ?, finished_at = ?, counts_json = ?, error = ?
                WHERE run_id = ? AND status = 'running'
                """,
                (
                    stored_status,
                    datetime.now(timezone.utc).isoformat(),
                    json.dumps(counts or {}, sort_keys=True),
                    error[:2000] if error else None,
                    run_id,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"No running ingestion record found for {run_id}")

    def record_ingestion_errors(
        self,
        run_id: str,
        errors: list[dict[str, str]],
    ) -> None:
        with self._connect() as connection:
            connection.executemany(
                "INSERT OR REPLACE INTO ingestion_errors(run_id, source, error) VALUES (?, ?, ?)",
                (
                    (run_id, item["source"], item["error"][:2000])
                    for item in errors
                ),
            )

    def list_ingestion_runs(self, limit: int = 20) -> list[dict[str, object]]:
        if not 1 <= limit <= 1000:
            raise ValueError("Ingestion history limit must be between 1 and 1000")
        with self._connect() as connection:
            rows = connection.execute(
                """
                                SELECT run.run_id, run.profile_name, run.source_dir,
                                             CASE
                                                 WHEN run.status = 'succeeded' AND EXISTS (
                                                     SELECT 1 FROM ingestion_errors AS item
                                                     WHERE item.run_id = run.run_id
                                                 ) THEN 'partial'
                                                 ELSE run.status
                                             END AS status,
                      run.started_at, run.finished_at, run.counts_json, run.error,
                      (SELECT COUNT(*) FROM ingestion_errors AS item
                       WHERE item.run_id = run.run_id) AS quarantined_count
                  FROM ingestion_runs AS run
                  ORDER BY run.started_at DESC
                  LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "run_id": row["run_id"],
                "profile_name": row["profile_name"],
                "source_dir": row["source_dir"],
                "status": row["status"],
                "started_at": row["started_at"],
                "finished_at": row["finished_at"],
                "counts": json.loads(row["counts_json"] or "{}"),
                "error": row["error"],
                "quarantined_count": row["quarantined_count"],
                "quarantined_sources": self.list_ingestion_errors(row["run_id"]),
            }
            for row in rows
        ]

    def list_ingestion_errors(self, run_id: str) -> list[dict[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT source, error FROM ingestion_errors WHERE run_id = ? ORDER BY source",
                (run_id,),
            ).fetchall()
        return [{"source": row["source"], "error": row["error"]} for row in rows]

    def create_ingestion_job(
        self,
        idempotency_key: str,
        input_hash: str,
        profile_name: str,
        source_dir: Path,
        idempotency_scope: str = "",
    ) -> tuple[dict[str, object], bool]:
        if not idempotency_key or len(idempotency_key) > 200:
            raise ValueError("Ingestion idempotency key must be 1-200 characters")
        job_id = uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        stores = ("vector", "graph", "relational", "promotion")
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO ingestion_jobs(
                    job_id, idempotency_key, idempotency_scope, input_hash,
                    profile_name, source_dir,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'queued', ?, ?)
                """,
                (
                    job_id,
                    idempotency_key,
                    idempotency_scope,
                    input_hash,
                    profile_name,
                    str(Path(source_dir).resolve()),
                    now,
                    now,
                ),
            )
            created = cursor.rowcount == 1
            row = connection.execute(
                "SELECT * FROM ingestion_jobs WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if row["input_hash"] != input_hash or row["idempotency_scope"] != idempotency_scope:
                raise ValueError("Idempotency key was already used for different ingestion input")
            if created:
                connection.executemany(
                    """
                    INSERT INTO ingestion_store_progress(
                        job_id, store_name, status, updated_at
                    ) VALUES (?, ?, 'pending', ?)
                    """,
                    ((row["job_id"], store, now) for store in stores),
                )
        return self.get_ingestion_job(row["job_id"]), created

    def claim_ingestion_job(
        self,
        job_id: str,
        owner: str,
        lease_seconds: int = 3600,
    ) -> bool:
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        lease_until = datetime.fromtimestamp(
            now.timestamp() + lease_seconds, timezone.utc
        ).isoformat()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT status, lease_owner, lease_until FROM ingestion_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"No ingestion job found for {job_id}")
            if row["status"] in {"succeeded", "partial", "quarantined"}:
                return False
            lease_is_active = row["lease_until"] and row["lease_until"] > now_text
            if lease_is_active and row["lease_owner"] != owner:
                return False
            cursor = connection.execute(
                """
                UPDATE ingestion_jobs
                SET status = 'running', updated_at = ?, lease_owner = ?, lease_until = ?
                WHERE job_id = ? AND status IN ('queued', 'running', 'retrying')
                  AND (lease_until IS NULL OR lease_until <= ? OR lease_owner = ?)
                """,
                (now_text, owner, lease_until, job_id, now_text, owner),
            )
        return cursor.rowcount == 1

    def begin_ingestion_store_attempt(
        self,
        job_id: str,
        store_name: str,
        lease_owner: str,
        lease_seconds: int = 3600,
    ) -> int:
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        lease_until = datetime.fromtimestamp(
            now.timestamp() + lease_seconds, timezone.utc
        ).isoformat()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT attempts FROM ingestion_store_progress
                WHERE job_id = ? AND store_name = ?
                """,
                (job_id, store_name),
            ).fetchone()
            if row is None:
                raise ValueError(f"Unknown ingestion store {store_name!r}")
            attempts = row["attempts"] + 1
            connection.execute(
                """
                UPDATE ingestion_store_progress
                SET status = 'running', attempts = ?, error_type = NULL, updated_at = ?
                WHERE job_id = ? AND store_name = ?
                """,
                (attempts, now_text, job_id, store_name),
            )
            cursor = connection.execute(
                """
                UPDATE ingestion_jobs SET updated_at = ?, lease_until = ?
                WHERE job_id = ? AND lease_owner = ? AND lease_until > ?
                """,
                (now_text, lease_until, job_id, lease_owner, now_text),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Ingestion job lease expired before store attempt")
        return attempts

    def finish_ingestion_store_attempt(
        self,
        job_id: str,
        store_name: str,
        status: str,
        item_count: int | None = None,
        error_type: str | None = None,
    ) -> None:
        if status not in {"retrying", "succeeded", "quarantined"}:
            raise ValueError("Invalid ingestion store progress status")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE ingestion_store_progress
                SET status = ?, item_count = ?, error_type = ?, updated_at = ?
                WHERE job_id = ? AND store_name = ?
                """,
                (status, item_count, error_type, now, job_id, store_name),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"No progress record for {job_id}/{store_name}")
            connection.execute(
                "UPDATE ingestion_jobs SET status = 'retrying', updated_at = ? WHERE job_id = ?",
                (now, job_id),
            )

    def skip_ingestion_store(self, job_id: str, store_name: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE ingestion_store_progress
                SET status = 'skipped', updated_at = ?
                WHERE job_id = ? AND store_name = ? AND status = 'pending'
                """,
                (now, job_id, store_name),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"No pending progress record for {job_id}/{store_name}")

    def finish_ingestion_job(
        self,
        job_id: str,
        status: str,
        counts: dict[str, object] | None = None,
        error_type: str | None = None,
    ) -> None:
        if status not in {"succeeded", "partial", "quarantined"}:
            raise ValueError("Invalid terminal ingestion job status")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE ingestion_jobs
                SET status = ?, updated_at = ?, lease_owner = NULL, lease_until = NULL,
                    counts_json = ?, error_type = ?
                WHERE job_id = ? AND status IN ('running', 'retrying', 'queued')
                """,
                (status, now, json.dumps(counts or {}, sort_keys=True), error_type, job_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"No active ingestion job found for {job_id}")

    def get_ingestion_job(self, job_id: str) -> dict[str, object]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM ingestion_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"No ingestion job found for {job_id}")
            progress = connection.execute(
                """
                SELECT store_name, status, attempts, item_count, error_type, updated_at
                FROM ingestion_store_progress WHERE job_id = ? ORDER BY store_name
                """,
                (job_id,),
            ).fetchall()
        return {
            "job_id": row["job_id"],
            "idempotency_key": row["idempotency_key"],
            "idempotency_scope": row["idempotency_scope"],
            "input_hash": row["input_hash"],
            "profile_name": row["profile_name"],
            "source_dir": row["source_dir"],
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "counts": json.loads(row["counts_json"] or "{}"),
            "error_type": row["error_type"],
            "stores": {
                item["store_name"]: {
                    "status": item["status"],
                    "attempts": item["attempts"],
                    "item_count": item["item_count"],
                    "error_type": item["error_type"],
                    "updated_at": item["updated_at"],
                }
                for item in progress
            },
        }

    def list_ingestion_jobs(
        self,
        limit: int = 20,
        idempotency_scope: str | None = None,
    ) -> list[dict[str, object]]:
        if not 1 <= limit <= 1000:
            raise ValueError("Ingestion job limit must be between 1 and 1000")
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT job_id FROM ingestion_jobs
                WHERE (? IS NULL OR idempotency_scope = ?)
                ORDER BY created_at DESC LIMIT ?
                """,
                (idempotency_scope, idempotency_scope, limit),
            ).fetchall()
        return [self.get_ingestion_job(row["job_id"]) for row in rows]

    def delete_ingestion_jobs_for_scope(self, idempotency_scope: str) -> int:
        if not idempotency_scope:
            raise ValueError("A tenant scope is required to delete ingestion jobs")
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM ingestion_jobs WHERE idempotency_scope = ?",
                (idempotency_scope,),
            )
            return cursor.rowcount

    def sync_index(
        self,
        source_dir: Path,
        documents: list[TextDocument],
        chunks: list[TextChunk],
        changed_sources: set[str],
        removed_sources: set[str],
    ) -> int:
        source_dir = Path(source_dir)
        document_rows = []
        document_ids = {}
        for document in documents:
            doc_id = document_id(document.source)
            document_ids[document.source] = doc_id
            path = source_dir / document.source
            metadata = dict(document.metadata)
            modified_at = metadata.get("modified_at")
            if modified_at is None and path.exists():
                modified_at = path.stat().st_mtime
            metadata.setdefault("file_type", path.suffix.lower())
            metadata.setdefault("modified_at", modified_at)
            document_rows.append((
                doc_id,
                document.source,
                metadata.get("file_type", path.suffix.lower()),
                modified_at,
                metadata.get("title"),
                metadata.get("author"),
                metadata.get("domain"),
                metadata.get("created_at"),
                content_hash(document.text),
                metadata_hash(metadata),
                json.dumps(metadata, sort_keys=True, default=str),
            ))

        chunk_rows = [
            (
                chunk_id(chunk.source, chunk.chunk_index),
                document_ids[chunk.source],
                chunk.chunk_index,
                chunk.text,
                content_hash(chunk.text),
                json.dumps(chunk.metadata, sort_keys=True, default=str),
            )
            for chunk in chunks
            if chunk.source in changed_sources
        ]

        with self._connect() as connection:
            previous_metadata_hashes = {
                row["source"]: row["metadata_hash"]
                for row in connection.execute("SELECT source, metadata_hash FROM documents")
            }
            access_refresh_sources = {
                row[1]
                for row in document_rows
                if row[1] in changed_sources
                or previous_metadata_hashes.get(row[1]) != row[9]
            }
            sources_to_replace = changed_sources | removed_sources
            connection.executemany(
                "DELETE FROM chunks_fts WHERE source = ?",
                ((source,) for source in sources_to_replace),
            )
            connection.executemany(
                "DELETE FROM documents WHERE source = ?",
                ((source,) for source in sources_to_replace),
            )
            for row in document_rows:
                if row[1] in changed_sources:
                    connection.execute(
                        """
                        INSERT INTO documents(
                            doc_id, source, file_type, modified_at, title, author,
                            domain, created_at, content_hash, metadata_hash, metadata_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        row,
                    )
                else:
                    connection.execute(
                        """
                        UPDATE documents SET file_type = ?, modified_at = ?, title = ?,
                            author = ?, domain = ?, created_at = ?, metadata_hash = ?,
                            metadata_json = ?
                        WHERE source = ?
                        """,
                        (row[2], row[3], row[4], row[5], row[6], row[7], row[9], row[10], row[1]),
                    )
            for source in access_refresh_sources:
                connection.execute(
                    "DELETE FROM document_access WHERE doc_id = ?",
                    (document_ids[source],),
                )
            access_rows = [
                (document_ids[source], group)
                for document in documents
                if document.source in access_refresh_sources
                for group in self._normalized_access_groups(
                    document.metadata, document.source
                )
            ]
            connection.executemany(
                "INSERT OR IGNORE INTO document_access(doc_id, group_name) VALUES (?, ?)",
                access_rows,
            )
            connection.executemany(
                """
                INSERT INTO chunks(
                    chunk_id, doc_id, chunk_index, content, content_hash, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                chunk_rows,
            )
            connection.executemany(
                "INSERT INTO chunks_fts(chunk_id, source, content) VALUES (?, ?, ?)",
                (
                    (chunk_id(chunk.source, chunk.chunk_index), chunk.source, chunk.text)
                    for chunk in chunks
                    if chunk.source in changed_sources
                ),
            )
            return connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]

    def list_sources(
        self,
        file_type: str | None = None,
        source_contains: str | None = None,
        metadata_filters: dict[str, object] | None = None,
    ) -> list[str]:
        conditions = []
        parameters = []
        if file_type:
            normalized_type = file_type if file_type.startswith(".") else f".{file_type}"
            conditions.append("file_type = ?")
            parameters.append(normalized_type.lower())
        if source_contains:
            conditions.append("instr(lower(source), lower(?)) > 0")
            parameters.append(source_contains)
        self._append_metadata_filters(conditions, parameters, metadata_filters, "metadata_json")

        query = "SELECT source FROM documents"
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY source"
        with self._connect() as connection:
            return [row["source"] for row in connection.execute(query, parameters)]

    def list_authorized_sources(self, groups: frozenset[str] | set[str]) -> list[str]:
        accessible_groups = sorted({"public", *(group.casefold() for group in groups)})
        placeholders = ",".join("?" for _ in accessible_groups)
        query = f"""
            SELECT DISTINCT d.source
            FROM documents AS d
            JOIN document_access AS a ON a.doc_id = d.doc_id
            WHERE a.group_name IN ({placeholders})
            ORDER BY d.source
        """
        with self._connect() as connection:
            return [
                row["source"]
                for row in connection.execute(query, accessible_groups)
            ]

    @staticmethod
    def _append_metadata_filters(
        conditions: list[str],
        parameters: list[object],
        metadata_filters: dict[str, object] | None,
        metadata_column: str,
    ) -> None:
        for field, value in (metadata_filters or {}).items():
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field):
                raise ValueError(f"Invalid metadata filter field: {field}")
            conditions.append(f"json_extract({metadata_column}, ?) = ?")
            parameters.extend((f"$.{field}", value))

    def search_lexical(
        self,
        question: str,
        limit: int = 20,
        file_type: str | None = None,
        source_contains: str | None = None,
        source_allowlist: set[str] | None = None,
        metadata_filters: dict[str, object] | None = None,
    ) -> list[dict[str, object]]:
        terms = list(dict.fromkeys(re.findall(r"\w+", question, flags=re.UNICODE)))
        if not terms or limit < 1:
            return []

        fts_query = " OR ".join(f'"{term}"' for term in terms)
        conditions = ["chunks_fts MATCH ?"]
        parameters: list[object] = [fts_query]
        if file_type:
            normalized_type = file_type if file_type.startswith(".") else f".{file_type}"
            conditions.append("d.file_type = ?")
            parameters.append(normalized_type.lower())
        if source_contains:
            conditions.append("instr(lower(d.source), lower(?)) > 0")
            parameters.append(source_contains)
        if source_allowlist is not None:
            if not source_allowlist:
                return []
            placeholders = ",".join("?" for _ in source_allowlist)
            conditions.append(f"d.source IN ({placeholders})")
            parameters.extend(sorted(source_allowlist))
        self._append_metadata_filters(
            conditions, parameters, metadata_filters, "d.metadata_json"
        )
        parameters.append(limit)
        query = f"""
            SELECT chunks_fts.chunk_id, bm25(chunks_fts) AS lexical_score
            FROM chunks_fts
            JOIN chunks AS c ON c.chunk_id = chunks_fts.chunk_id
            JOIN documents AS d ON d.doc_id = c.doc_id
            WHERE {' AND '.join(conditions)}
            ORDER BY lexical_score
            LIMIT ?
        """
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [
            {"id": row["chunk_id"], "score": row["lexical_score"]}
            for row in rows
        ]

    def get_chunks(
        self,
        chunk_ids: list[str],
        file_type: str | None = None,
        source_contains: str | None = None,
        source_allowlist: set[str] | None = None,
        metadata_filters: dict[str, object] | None = None,
    ) -> dict[str, dict[str, object]]:
        if not chunk_ids or source_allowlist == set():
            return {}

        placeholders = ",".join("?" for _ in chunk_ids)
        conditions = [f"c.chunk_id IN ({placeholders})"]
        parameters: list[object] = list(chunk_ids)
        if file_type:
            normalized_type = file_type if file_type.startswith(".") else f".{file_type}"
            conditions.append("d.file_type = ?")
            parameters.append(normalized_type.lower())
        if source_contains:
            conditions.append("instr(lower(d.source), lower(?)) > 0")
            parameters.append(source_contains)
        if source_allowlist is not None:
            allowed_sources = sorted(source_allowlist)
            placeholders = ",".join("?" for _ in allowed_sources)
            conditions.append(f"d.source IN ({placeholders})")
            parameters.extend(allowed_sources)
        self._append_metadata_filters(
            conditions, parameters, metadata_filters, "d.metadata_json"
        )

        query = f"""
                 SELECT c.chunk_id, c.content, c.chunk_index, c.metadata_json AS chunk_metadata,
                     d.doc_id, d.source, d.file_type, d.modified_at, d.title, d.author,
                     d.domain, d.created_at, d.metadata_json AS document_metadata
            FROM chunks AS c
            JOIN documents AS d ON d.doc_id = c.doc_id
            WHERE {' AND '.join(conditions)}
        """
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return {
            row["chunk_id"]: {
                "text": row["content"],
                "metadata": {
                    **json.loads(row["document_metadata"] or "{}"),
                    **json.loads(row["chunk_metadata"] or "{}"),
                    "doc_id": row["doc_id"],
                    "source": row["source"],
                    "chunk_index": row["chunk_index"],
                    "file_type": row["file_type"],
                    "modified_at": row["modified_at"],
                    "title": row["title"],
                    "author": row["author"],
                    "domain": row["domain"],
                    "created_at": row["created_at"],
                },
            }
            for row in rows
        }

    def get_documents(
        self,
        sources: list[str],
        source_allowlist: set[str] | None = None,
        metadata_filters: dict[str, object] | None = None,
    ) -> dict[str, dict[str, object]]:
        if not sources or source_allowlist == set():
            return {}
        requested_sources = set(sources)
        if source_allowlist is not None:
            requested_sources &= source_allowlist
        if not requested_sources:
            return {}
        source_values = sorted(requested_sources)
        placeholders = ",".join("?" for _ in source_values)
        conditions = [f"source IN ({placeholders})"]
        parameters: list[object] = list(source_values)
        self._append_metadata_filters(
            conditions, parameters, metadata_filters, "metadata_json"
        )
        query = f"""
                 SELECT source, file_type, modified_at, title, author, domain, created_at,
                     metadata_json
            FROM documents
            WHERE {' AND '.join(conditions)}
        """
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return {
            row["source"]: {
                **json.loads(row["metadata_json"] or "{}"),
                "file_type": row["file_type"],
                "modified_at": row["modified_at"],
                "title": row["title"],
                "author": row["author"],
                "domain": row["domain"],
                "created_at": row["created_at"],
            }
            for row in rows
        }