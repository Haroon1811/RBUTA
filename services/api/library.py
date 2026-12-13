from __future__ import annotations

import io
import hashlib
import json
import math
import posixpath
import re
import sqlite3
import uuid
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import StrEnum
from html.parser import HTMLParser
from pathlib import Path
from threading import RLock
from typing import Mapping, Sequence
from xml.etree import ElementTree

from services.api.integrations import (
    DataMode,
    EmbeddingProvider,
    IntegrationResult,
    IntegrationStatus,
    Provenance,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_UNPACKED_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 1000
MAX_CHUNK_CHARS = 1000
MAX_EXCERPT_CHARS = 320


class SourceKind(StrEnum):
    BOOK = "book"
    ARTICLE = "article"
    TRANSCRIPT = "transcript"


@dataclass(frozen=True)
class SourceDraft:
    source_type: SourceKind
    title: str
    license_name: str | None
    rights_confirmed: bool
    language: str
    author: str | None = None
    source_url: str | None = None
    filename: str | None = None
    published_at: date | None = None
    mode: str = DataMode.LIVE.value
    trust_level: str = "unreviewed"


@dataclass(frozen=True)
class ExtractedPage:
    page: int | None
    text: str


class _HTMLTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        clean = data.strip()
        if clean:
            self.parts.append(clean)


def _extract_html(data: bytes) -> str:
    parser = _HTMLTextParser()
    parser.feed(data.decode("utf-8", errors="replace"))
    return "\n".join(parser.parts)


def _epub_pages(data: bytes) -> list[ExtractedPage]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES:
            raise ValueError("EPUB expands beyond the permitted size.")
        container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
        rootfile = container.find(".//{*}rootfile")
        if rootfile is None or not rootfile.attrib.get("full-path"):
            raise ValueError("EPUB package metadata is missing.")
        package_path = posixpath.normpath(rootfile.attrib["full-path"])
        package = ElementTree.fromstring(archive.read(package_path))
        base_path = posixpath.dirname(package_path)
        manifest = {
            item.attrib["id"]: item.attrib["href"]
            for item in package.findall(".//{*}manifest/{*}item")
            if item.attrib.get("id") and item.attrib.get("href")
        }
        pages: list[ExtractedPage] = []
        for item_ref in package.findall(".//{*}spine/{*}itemref"):
            href = manifest.get(item_ref.attrib.get("idref", ""))
            if not href:
                continue
            path = posixpath.normpath(posixpath.join(base_path, href.split("#", 1)[0]))
            if path.startswith("../") or path.startswith("/"):
                raise ValueError("EPUB contains an unsafe content path.")
            text = _extract_html(archive.read(path))
            if text:
                pages.append(ExtractedPage(None, text))
        return pages


def extract_uploaded_file(filename: str, data: bytes) -> list[ExtractedPage]:
    if not data:
        raise ValueError("The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("The uploaded file exceeds the 10 MB limit.")

    extension = Path(filename).suffix.lower()
    if extension in {".txt", ".md", ".markdown"}:
        text = data.decode("utf-8-sig", errors="strict").strip()
        pages = [ExtractedPage(None, text)] if text else []
    elif extension == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError("The PDF exceeds the 1000 page limit.")
        pages = [
            ExtractedPage(index + 1, page.extract_text() or "")
            for index, page in enumerate(reader.pages)
        ]
    elif extension == ".epub":
        pages = _epub_pages(data)
    else:
        raise ValueError("Supported uploads are .txt, .md, .markdown, .pdf, and .epub.")

    if not any(page.text.strip() for page in pages):
        raise ValueError("No readable text was found in the uploaded file.")
    return pages


def _split_text(text: str) -> list[str]:
    chunks: list[str] = []
    current = ""
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        while len(paragraph) > MAX_CHUNK_CHARS:
            split_at = paragraph.rfind(" ", 0, MAX_CHUNK_CHARS)
            if split_at < 1:
                split_at = MAX_CHUNK_CHARS
            piece, paragraph = paragraph[:split_at].strip(), paragraph[split_at:].strip()
            if current:
                chunks.append(current)
                current = ""
            chunks.append(piece)
        if current and len(current) + len(paragraph) + 2 > MAX_CHUNK_CHARS:
            chunks.append(current)
            current = ""
        current = f"{current}\n\n{paragraph}".strip()
    if current:
        chunks.append(current)
    return chunks


def _hash_embedding(text: str, dimensions: int = 256) -> list[float]:
    vector = [0.0] * dimensions
    words = re.findall(r"[\w]+", text.casefold(), flags=re.UNICODE)
    features: list[tuple[str, float]] = [(word, 1.0) for word in words]
    for word in words:
        padded = f"^{word}$"
        features.extend((padded[index : index + 3], 0.35) for index in range(max(1, len(padded) - 2)))
    for feature, weight in features:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        slot = int.from_bytes(digest[:4], "little") % dimensions
        vector[slot] += weight if digest[4] & 1 else -weight
    norm = math.sqrt(sum(value * value for value in vector))
    if norm:
        vector = [round(value / norm, 7) for value in vector]
    return vector


class LocalHashEmbeddingAdapter:
    model_name = "rbuta-hash-v1"

    def fetch(self, query: Mapping[str, str] | None = None) -> IntegrationResult[list[float]]:
        text = query.get("text", "") if query else ""
        if not text:
            return IntegrationResult(
                value=None,
                provenance=Provenance(self.model_name, DataMode.UNAVAILABLE, None),
                status=IntegrationStatus.PENDING_ACCESS,
                detail="Embedding text is required.",
            )
        return IntegrationResult(
            value=_hash_embedding(text),
            provenance=Provenance("Rbuta local hashed text features", DataMode.SAMPLE, date.today()),
            status=IntegrationStatus.ACTIVE,
        )


class LibraryRepository:
    def __init__(
        self,
        path: str = ":memory:",
        embedding_provider: EmbeddingProvider | None = None,
    ):
        if path != ":memory:":
            Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self.embedding_provider = embedding_provider or LocalHashEmbeddingAdapter()
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id TEXT PRIMARY KEY,
                source_type TEXT NOT NULL,
                title TEXT NOT NULL,
                author TEXT,
                source_url TEXT,
                filename TEXT,
                published_at TEXT,
                language TEXT NOT NULL,
                license_name TEXT,
                rights_confirmed INTEGER NOT NULL,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                as_of TEXT NOT NULL,
                content_hash TEXT,
                trust_level TEXT NOT NULL DEFAULT 'unreviewed'
            );
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                ordinal INTEGER NOT NULL,
                page INTEGER,
                content TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS source_payloads (
                source_id TEXT PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
                pages_json TEXT NOT NULL,
                mode TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ingestion_jobs (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                idempotency_key TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                error TEXT
            );
            CREATE TABLE IF NOT EXISTS chunk_vectors (
                chunk_id INTEGER PRIMARY KEY REFERENCES chunks(id) ON DELETE CASCADE,
                model TEXT NOT NULL,
                vector_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS chunks_source_id ON chunks(source_id);
            """
        )
        source_columns = {
            row["name"] for row in self._connection.execute("PRAGMA table_info(sources)").fetchall()
        }
        if "content_hash" not in source_columns:
            self._connection.execute("ALTER TABLE sources ADD COLUMN content_hash TEXT")
        if "trust_level" not in source_columns:
            self._connection.execute("ALTER TABLE sources ADD COLUMN trust_level TEXT NOT NULL DEFAULT 'unreviewed'")
        self._connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS sources_content_hash ON sources(content_hash) WHERE content_hash IS NOT NULL"
        )
        try:
            self._connection.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(chunk_id UNINDEXED, content, tokenize='unicode61')"
            )
            self._fts_enabled = True
        except sqlite3.OperationalError:
            self._fts_enabled = False
        self._connection.execute(
            "UPDATE ingestion_jobs SET status = 'queued' WHERE status = 'processing'"
        )
        self._rebuild_missing_indexes()
        self._connection.commit()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def health_check(self) -> bool:
        with self._lock:
            return self._connection.execute("SELECT 1").fetchone()[0] == 1

    def _rebuild_missing_indexes(self) -> None:
        rows = self._connection.execute(
            """SELECT c.id, c.content FROM chunks c
               LEFT JOIN chunk_vectors v ON v.chunk_id = c.id
               WHERE v.chunk_id IS NULL"""
        ).fetchall()
        if isinstance(self.embedding_provider, LocalHashEmbeddingAdapter):
            for row in rows:
                embedding = self.embedding_provider.fetch({"text": row["content"]})
                if embedding.value is not None:
                    self._connection.execute(
                        "INSERT OR IGNORE INTO chunk_vectors (chunk_id, model, vector_json) VALUES (?, ?, ?)",
                        (
                            row["id"],
                            self.embedding_provider.model_name,
                            json.dumps(embedding.value),
                        ),
                    )
        if self._fts_enabled:
            indexed = {
                int(row["chunk_id"])
                for row in self._connection.execute("SELECT chunk_id FROM chunks_fts").fetchall()
            }
            for row in self._connection.execute("SELECT id, content FROM chunks").fetchall():
                if int(row["id"]) not in indexed:
                    self._connection.execute(
                        "INSERT INTO chunks_fts (chunk_id, content) VALUES (?, ?)",
                        (str(row["id"]), row["content"]),
                    )

    def add(self, draft: SourceDraft, pages: Sequence[ExtractedPage]) -> dict[str, object]:
        rights_ok = bool(draft.rights_confirmed and draft.license_name and draft.license_name.strip())
        has_content = rights_ok and any(page.text.strip() for page in pages)
        content_hash = None
        if has_content:
            digest_input = json.dumps(
                {
                    "type": draft.source_type.value,
                    "title": draft.title,
                    "license": draft.license_name,
                    "source_url": draft.source_url,
                    "pages": [(page.page, page.text) for page in pages],
                },
                ensure_ascii=False,
                sort_keys=True,
            )
            content_hash = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()

        source_id = str(uuid.uuid4())
        as_of = datetime.now(timezone.utc).isoformat()
        mode = draft.mode if has_content else DataMode.UNAVAILABLE.value
        status = "queued" if has_content else IntegrationStatus.PENDING_ACCESS.value
        with self._lock, self._connection:
            if content_hash:
                existing = self._connection.execute(
                    "SELECT id FROM sources WHERE content_hash = ?", (content_hash,)
                ).fetchone()
                if existing:
                    return self.get_source(existing["id"]) or {}
            self._connection.execute(
                """INSERT INTO sources
                (id, source_type, title, author, source_url, filename, published_at,
                 language, license_name, rights_confirmed, mode, status, as_of, content_hash, trust_level)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    source_id,
                    draft.source_type.value,
                    draft.title,
                    draft.author,
                    draft.source_url,
                    draft.filename,
                    draft.published_at.isoformat() if draft.published_at else None,
                    draft.language,
                    draft.license_name,
                    int(rights_ok),
                    mode,
                    status,
                    as_of,
                    content_hash,
                    draft.trust_level,
                ),
            )
            if has_content:
                self._connection.execute(
                    "INSERT INTO source_payloads (source_id, pages_json, mode) VALUES (?, ?, ?)",
                    (
                        source_id,
                        json.dumps([{"page": page.page, "text": page.text} for page in pages], ensure_ascii=False),
                        draft.mode,
                    ),
                )
                now = datetime.now(timezone.utc).isoformat()
                self._connection.execute(
                    """INSERT INTO ingestion_jobs
                    (id, source_id, status, attempts, idempotency_key, created_at, updated_at)
                    VALUES (?, ?, 'queued', 0, ?, ?, ?)""",
                    (str(uuid.uuid4()), source_id, content_hash, now, now),
                )
        return self.get_source(source_id) or {}

    def get_source(self, source_id: str) -> dict[str, object] | None:
        with self._lock:
            row = self._connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        return dict(row) if row else None

    def list_sources(self, limit: int = 100) -> list[dict[str, object]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM sources ORDER BY as_of DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def list_jobs(self, limit: int = 100) -> list[dict[str, object]]:
        with self._lock:
            rows = self._connection.execute(
                """SELECT j.id, j.source_id, s.title, j.status, j.attempts,
                          j.created_at, j.updated_at, j.error
                   FROM ingestion_jobs j JOIN sources s ON s.id = j.source_id
                   ORDER BY j.created_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def preview_chunks(self, source_id: str) -> list[dict[str, object]]:
        with self._lock:
            rows = self._connection.execute(
                """SELECT c.ordinal, c.page, c.content, s.mode, s.as_of, s.title, s.trust_level,
                          s.license_name, s.source_url, s.filename
                   FROM chunks c JOIN sources s ON s.id = c.source_id
                   WHERE c.source_id = ? ORDER BY c.ordinal""",
                (source_id,),
            ).fetchall()
        return [
            {
                "ordinal": row["ordinal"],
                "page": row["page"],
                "preview": row["content"][:MAX_EXCERPT_CHARS],
                "title": row["title"],
                "source": row["source_url"] or row["filename"] or f"manual-source:{source_id}",
                "license": row["license_name"],
                "as_of": row["as_of"],
                "mode": row["mode"],
                "trust_level": row["trust_level"],
                "untrusted_text": True,
            }
            for row in rows
        ]

    def process_next_job(self) -> dict[str, object] | None:
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            job = self._connection.execute(
                "SELECT * FROM ingestion_jobs WHERE status = 'queued' ORDER BY created_at LIMIT 1"
            ).fetchone()
            if not job:
                self._connection.commit()
                return None
            now = datetime.now(timezone.utc).isoformat()
            self._connection.execute(
                "UPDATE ingestion_jobs SET status = 'processing', attempts = attempts + 1, updated_at = ? WHERE id = ?",
                (now, job["id"]),
            )
            self._connection.commit()

        try:
            with self._lock, self._connection:
                payload = self._connection.execute(
                    "SELECT pages_json, mode FROM source_payloads WHERE source_id = ?", (job["source_id"],)
                ).fetchone()
                if payload is None:
                    raise ValueError("Queued source payload is missing.")
                pages = json.loads(payload["pages_json"])
                ordinal = 0
                for page in pages:
                    for content in _split_text(page["text"]):
                        cursor = self._connection.execute(
                            "INSERT INTO chunks (source_id, ordinal, page, content) VALUES (?, ?, ?, ?)",
                            (job["source_id"], ordinal, page["page"], content),
                        )
                        chunk_id = cursor.lastrowid
                        embedding = self.embedding_provider.fetch({"text": content})
                        if embedding.value is not None:
                            model_name = getattr(self.embedding_provider, "model_name", "configured-embedding")
                            self._connection.execute(
                                "INSERT INTO chunk_vectors (chunk_id, model, vector_json) VALUES (?, ?, ?)",
                                (chunk_id, model_name, json.dumps(embedding.value)),
                            )
                        if self._fts_enabled:
                            self._connection.execute(
                                "INSERT INTO chunks_fts (chunk_id, content) VALUES (?, ?)",
                                (str(chunk_id), content),
                            )
                        ordinal += 1
                if ordinal == 0:
                    raise ValueError("No indexable text was found in the source.")
                self._connection.execute(
                    "UPDATE sources SET status = 'active', mode = ? WHERE id = ?",
                    (payload["mode"], job["source_id"]),
                )
                self._connection.execute(
                    "UPDATE ingestion_jobs SET status = 'completed', updated_at = ?, error = NULL WHERE id = ?",
                    (datetime.now(timezone.utc).isoformat(), job["id"]),
                )
                self._connection.execute(
                    "DELETE FROM source_payloads WHERE source_id = ?", (job["source_id"],)
                )
        except Exception as error:
            with self._lock, self._connection:
                message = str(error)[:300]
                self._connection.execute(
                    "UPDATE ingestion_jobs SET status = 'failed', updated_at = ?, error = ? WHERE id = ?",
                    (datetime.now(timezone.utc).isoformat(), type(error).__name__, job["id"]),
                )
                self._connection.execute(
                    "UPDATE sources SET status = 'failed', mode = 'unavailable' WHERE id = ?",
                    (job["source_id"],),
                )

        with self._lock:
            row = self._connection.execute("SELECT * FROM ingestion_jobs WHERE id = ?", (job["id"],)).fetchone()
        return dict(row) if row else None

    def process_all_jobs(self, limit: int = 100) -> list[dict[str, object]]:
        processed: list[dict[str, object]] = []
        while len(processed) < limit:
            job = self.process_next_job()
            if job is None:
                break
            processed.append(job)
        return processed

    def retry_job(self, job_id: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """UPDATE ingestion_jobs SET status = 'queued', error = NULL, updated_at = ?
                   WHERE id = ? AND status = 'failed'""",
                (now, job_id),
            )
            if cursor.rowcount:
                self._connection.execute(
                    """UPDATE sources SET status = 'queued', mode = 'unavailable' WHERE id = (
                        SELECT source_id FROM ingestion_jobs WHERE id = ?
                    )""",
                    (job_id,),
                )
            return bool(cursor.rowcount)

    def search(
        self,
        query: str,
        source_type: SourceKind | None = None,
        source_types: Sequence[SourceKind] | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        trust_level: str | None = None,
        mode: DataMode | None = None,
    ) -> list[dict[str, object]]:
        terms = list(dict.fromkeys(re.findall(r"[^\W_]+", query.casefold(), flags=re.UNICODE)))
        if not terms:
            return []
        sql = """SELECT s.*, c.id AS chunk_id, c.ordinal, c.page, c.content,
                          v.model AS embedding_model, v.vector_json
            FROM sources s JOIN chunks c ON c.source_id = s.id
            LEFT JOIN chunk_vectors v ON v.chunk_id = c.id
            WHERE s.status = 'active' AND s.rights_confirmed = 1"""
        values: list[object] = []
        if source_type:
            sql += " AND s.source_type = ?"
            values.append(source_type.value)
        elif source_types:
            placeholders = ", ".join("?" for _ in source_types)
            sql += f" AND s.source_type IN ({placeholders})"
            values.extend(source.value for source in source_types)
        if date_from:
            sql += " AND date(COALESCE(s.published_at, s.as_of)) >= date(?)"
            values.append(date_from.isoformat())
        if date_to:
            sql += " AND date(COALESCE(s.published_at, s.as_of)) <= date(?)"
            values.append(date_to.isoformat())
        if trust_level:
            sql += " AND s.trust_level = ?"
            values.append(trust_level)
        if mode:
            sql += " AND s.mode = ?"
            values.append(mode.value)
        with self._lock:
            rows = self._connection.execute(sql, values).fetchall()

        lexical_ranks: dict[int, int] = {}
        if self._fts_enabled:
            match_query = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
            try:
                with self._lock:
                    matches = self._connection.execute(
                        "SELECT chunk_id FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT 100",
                        (match_query,),
                    ).fetchall()
                lexical_ranks = {int(row["chunk_id"]): rank for rank, row in enumerate(matches, start=1)}
            except sqlite3.OperationalError:
                lexical_ranks = {}

        try:
            query_embedding = self.embedding_provider.fetch({"text": query})
            query_vector = query_embedding.value or []
        except Exception:
            query_vector = []
        query_model = getattr(self.embedding_provider, "model_name", "configured-embedding")
        vector_scores: dict[int, float] = {}
        for row in rows if query_vector else []:
            if not row["vector_json"] or row["embedding_model"] != query_model:
                continue
            stored_vector = json.loads(row["vector_json"])
            if len(stored_vector) != len(query_vector):
                continue
            vector_scores[int(row["chunk_id"])] = sum(
                left * right for left, right in zip(query_vector, stored_vector)
            )
        vector_ranks = {
            chunk_id: rank
            for rank, (chunk_id, _) in enumerate(
                sorted(vector_scores.items(), key=lambda item: item[1], reverse=True), start=1
            )
        }

        candidates = set(lexical_ranks)
        candidates.update(
            chunk_id for chunk_id, score in vector_scores.items() if score >= 0.2
        )
        hits: list[dict[str, object]] = []
        for row in rows:
            chunk_id = int(row["chunk_id"])
            if chunk_id not in candidates:
                continue
            content = str(row["content"])
            content_lower = content.casefold()
            matched = [term for term in terms if term in content_lower]
            bm25_rank = lexical_ranks.get(chunk_id)
            vector_rank = vector_ranks.get(chunk_id)
            fused_score = (0.65 / (60 + bm25_rank) if bm25_rank else 0.0) + (
                0.35 / (60 + vector_rank) if vector_rank else 0.0
            )
            start = min((content_lower.find(term) for term in matched), default=0)
            excerpt_start = max(0, start - 80)
            excerpt = content[excerpt_start : excerpt_start + MAX_EXCERPT_CHARS].strip()
            hits.append(
                {
                    "excerpt": excerpt,
                    "score": round(fused_score, 8),
                    "retrieval": {
                        "strategy": "hybrid-bm25-vector" if query_vector else "bm25-fallback",
                        "bm25_rank": bm25_rank,
                        "vector_rank": vector_rank,
                        "vector_similarity": round(vector_scores.get(chunk_id, 0.0), 6),
                        "embedding_model": row["embedding_model"] or "unavailable",
                    },
                    "citation": {
                        "title": row["title"],
                        "author": row["author"],
                        "source": row["source_url"] or row["filename"] or f"manual-source:{row['id']}",
                        "source_type": row["source_type"],
                        "page": row["page"],
                        "license": row["license_name"],
                        "trust_level": row["trust_level"],
                        "as_of": row["published_at"] or row["as_of"],
                        "mode": row["mode"],
                        "untrusted_text": True,
                    },
                }
            )
        hits.sort(key=lambda hit: (float(hit["score"]), str(hit["citation"]["as_of"])), reverse=True)
        return hits[:5]


class ManualDocumentSourceAdapter:
    def __init__(self, repository: LibraryRepository):
        self.repository = repository

    def ingest(self, draft: SourceDraft, pages: Sequence[ExtractedPage]) -> dict[str, object]:
        if draft.source_type not in {SourceKind.BOOK, SourceKind.ARTICLE}:
            raise ValueError("DocumentSource accepts books and articles.")
        return self.repository.add(draft, pages)

    def fetch(self, query: Mapping[str, str] | None = None) -> IntegrationResult[list[dict[str, object]]]:
        if not query or not query.get("q"):
            return _unavailable_result("manual-document-library")
        hits = self.repository.search(
            query["q"],
            source_types=(SourceKind.BOOK, SourceKind.ARTICLE),
            date_from=date.fromisoformat(query["date_from"]) if query.get("date_from") else None,
            date_to=date.fromisoformat(query["date_to"]) if query.get("date_to") else None,
            trust_level=query.get("trust_level"),
            mode=DataMode(query["mode"]) if query.get("mode") else None,
        )
        return _search_result("manual-document-library", hits)


class ManualTranscriptSourceAdapter:
    def __init__(self, repository: LibraryRepository):
        self.repository = repository

    def ingest(self, draft: SourceDraft, pages: Sequence[ExtractedPage]) -> dict[str, object]:
        if draft.source_type is not SourceKind.TRANSCRIPT:
            raise ValueError("TranscriptSource accepts transcripts.")
        return self.repository.add(draft, pages)

    def fetch(self, query: Mapping[str, str] | None = None) -> IntegrationResult[list[dict[str, object]]]:
        if not query or not query.get("q"):
            return _unavailable_result("manual-transcript-library")
        hits = self.repository.search(
            query["q"],
            SourceKind.TRANSCRIPT,
            date_from=date.fromisoformat(query["date_from"]) if query.get("date_from") else None,
            date_to=date.fromisoformat(query["date_to"]) if query.get("date_to") else None,
            trust_level=query.get("trust_level"),
            mode=DataMode(query["mode"]) if query.get("mode") else None,
        )
        return _search_result("manual-transcript-library", hits)


def _unavailable_result(source: str) -> IntegrationResult[list[dict[str, object]]]:
    return IntegrationResult(
        value=None,
        provenance=Provenance(source, DataMode.UNAVAILABLE, None),
        status=IntegrationStatus.PENDING_ACCESS,
        detail="No reliable licensed source was found.",
    )


def _search_result(
    source: str,
    hits: list[dict[str, object]],
) -> IntegrationResult[list[dict[str, object]]]:
    if not hits:
        return _unavailable_result(source)
    as_of = date.fromisoformat(str(hits[0]["citation"]["as_of"])[:10])
    mode = DataMode(str(hits[0]["citation"]["mode"]))
    return IntegrationResult(
        value=hits,
        provenance=Provenance(source, mode, as_of),
        status=IntegrationStatus.ACTIVE,
    )


class LibraryService:
    def __init__(self, repository: LibraryRepository):
        self.repository = repository
        self.documents = ManualDocumentSourceAdapter(repository)
        self.transcripts = ManualTranscriptSourceAdapter(repository)

    def ingest(self, draft: SourceDraft, pages: Sequence[ExtractedPage]) -> dict[str, object]:
        if draft.source_type is SourceKind.TRANSCRIPT:
            return self.transcripts.ingest(draft, pages)
        return self.documents.ingest(draft, pages)

    def register_url(self, draft: SourceDraft) -> dict[str, object]:
        return self.ingest(draft, [])

    def process_all_jobs(self, limit: int = 100) -> list[dict[str, object]]:
        return self.repository.process_all_jobs(limit)

    def retry_job(self, job_id: str) -> bool:
        return self.repository.retry_job(job_id)

    def search(
        self,
        query: str,
        source_type: SourceKind | None = None,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        trust_level: str | None = None,
        mode: DataMode | None = None,
    ) -> dict[str, object]:
        if source_type is SourceKind.TRANSCRIPT:
            adapters = [self.transcripts]
        elif source_type in {SourceKind.BOOK, SourceKind.ARTICLE}:
            adapters = [self.documents]
        else:
            adapters = [self.documents, self.transcripts]
        hits = [
            hit
            for adapter in adapters
            for result in [
                adapter.fetch(
                    {
                        "q": query,
                        **({"date_from": date_from.isoformat()} if date_from else {}),
                        **({"date_to": date_to.isoformat()} if date_to else {}),
                        **({"trust_level": trust_level} if trust_level else {}),
                        **({"mode": mode.value} if mode else {}),
                    }
                )
            ]
            if result.value is not None
            for hit in result.value
        ]
        if source_type:
            hits = [
                hit
                for hit in hits
                if hit["citation"]["source_type"] == source_type.value
            ]
        if not hits:
            return {
                "answer": "I don't have a reliable source for this.",
                "confidence": "low",
                "results": [],
                "sources": [],
                "source": "Rbuta licensed-source library",
                "as_of": None,
                "mode": DataMode.UNAVAILABLE.value,
            }
        hits.sort(key=lambda hit: (float(hit["score"]), str(hit["citation"]["as_of"])), reverse=True)
        hits = hits[:5]
        first = hits[0]
        return {
            "answer": first["excerpt"],
            "confidence": "medium",
            "results": hits,
            "sources": [hit["citation"] for hit in hits],
            "source": str(first["citation"]["source"]),
            "as_of": str(first["citation"]["as_of"]),
            "mode": str(first["citation"]["mode"]),
            "retrieval": first["retrieval"],
        }


def seed_starter_library(library: LibraryService) -> list[dict[str, object]]:
    fixture_path = Path(__file__).parent / "fixtures" / "starter_library.jsonl"
    seeded: list[dict[str, object]] = []
    for line in fixture_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        fixture = json.loads(line)
        draft = SourceDraft(
            source_type=SourceKind(fixture["source_type"]),
            title=fixture["title"],
            license_name="Rbuta project-authored sample content",
            rights_confirmed=True,
            language=fixture["language"],
            author="Rbuta",
            mode=DataMode.SAMPLE.value,
            trust_level="educational",
        )
        seeded.append(library.ingest(draft, [ExtractedPage(None, fixture["content"])]))
    return seeded