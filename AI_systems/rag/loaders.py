import csv
from dataclasses import asdict
import json
import os
from shutil import which
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from contextlib import closing
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Protocol


SUPPORTED_EXTENSIONS = {
    ".txt", ".md", ".pdf", ".html", ".htm", ".csv", ".xlsx", ".docx",
    ".db", ".sqlite", ".sqlite3",
}
CHUNK_SEPARATORS = ("\n\n", "\n", ". ", "? ", "! ", " ", "")
SQLITE_ROW_LIMIT = 5000
PROJECT_ROOT = Path(__file__).resolve().parents[1]
_OOXML_EXTENSIONS = {".docx", ".xlsx"}
_SECRET_ENV_MARKERS = ("PASSWORD", "TOKEN", "SECRET", "API_KEY", "CREDENTIAL")


@dataclass(frozen=True)
class LoadLimits:
    max_files: int = 1000
    max_file_bytes: int = 25 * 1024 * 1024
    max_total_bytes: int = 250 * 1024 * 1024
    max_archive_entries: int = 10000
    max_archive_uncompressed_bytes: int = 100 * 1024 * 1024
    max_archive_ratio: int = 100
    max_extracted_characters: int = 5_000_000
    parser_timeout_seconds: int = 45
    scanner_timeout_seconds: int = 30

    def __post_init__(self) -> None:
        if any(value < 1 for value in (
            self.max_files,
            self.max_file_bytes,
            self.max_total_bytes,
            self.max_archive_entries,
            self.max_archive_uncompressed_bytes,
            self.max_archive_ratio,
            self.max_extracted_characters,
            self.parser_timeout_seconds,
            self.scanner_timeout_seconds,
        )):
            raise ValueError("All ingestion limits must be positive integers")

    @classmethod
    def from_environment(cls) -> "LoadLimits":
        names = {
            "max_files": "RAG_MAX_FILES",
            "max_file_bytes": "RAG_MAX_FILE_BYTES",
            "max_total_bytes": "RAG_MAX_TOTAL_BYTES",
            "max_archive_entries": "RAG_MAX_ARCHIVE_ENTRIES",
            "max_archive_uncompressed_bytes": "RAG_MAX_ARCHIVE_BYTES",
            "max_archive_ratio": "RAG_MAX_ARCHIVE_RATIO",
            "max_extracted_characters": "RAG_MAX_EXTRACTED_CHARACTERS",
            "parser_timeout_seconds": "RAG_PARSER_TIMEOUT_SECONDS",
            "scanner_timeout_seconds": "RAG_SCANNER_TIMEOUT_SECONDS",
        }
        defaults = cls()
        values = {
            field_name: int(os.environ.get(env_name, getattr(defaults, field_name)))
            for field_name, env_name in names.items()
        }
        return cls(**values)


class FileScanner(Protocol):
    def scan(self, path: Path) -> None: ...


class ClamAVScanner:
    def __init__(self, executable: str = "clamscan", timeout_seconds: int = 30):
        self.executable = executable
        self.timeout_seconds = timeout_seconds

    def scan(self, path: Path) -> None:
        try:
            result = subprocess.run(
                [self.executable, "--no-summary", "--", str(path)],
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise TimeoutError("Malware scan timed out") from error
        if result.returncode == 1:
            raise ValueError("Malware scanner rejected the file")
        if result.returncode != 0:
            raise RuntimeError("Malware scanner failed")


def scanner_from_environment(limits: LoadLimits | None = None) -> FileScanner | None:
    executable = os.environ.get("RAG_CLAMSCAN_PATH")
    required = os.environ.get("RAG_REQUIRE_MALWARE_SCAN", "0").casefold() in {
        "1", "true", "yes",
    }
    if not executable:
        if required:
            raise RuntimeError("RAG_REQUIRE_MALWARE_SCAN is set but RAG_CLAMSCAN_PATH is missing")
        return None
    if not Path(executable).is_file() and which(executable) is None:
        raise RuntimeError("Configured ClamAV executable was not found")
    timeout = (limits or LoadLimits.from_environment()).scanner_timeout_seconds
    return ClamAVScanner(executable, timeout)


class IngestionLimitError(ValueError):
    pass


def _validate_archive(path: Path, limits: LoadLimits) -> None:
    if path.suffix.casefold() not in _OOXML_EXTENSIONS:
        return
    try:
        with zipfile.ZipFile(path) as archive:
            entries = [item for item in archive.infolist() if not item.is_dir()]
    except (OSError, zipfile.BadZipFile) as error:
        raise ValueError("Invalid OOXML archive") from error
    if len(entries) > limits.max_archive_entries:
        raise IngestionLimitError("Archive entry limit exceeded")
    total_uncompressed = 0
    for entry in entries:
        normalized_name = entry.filename.replace("\\", "/")
        if normalized_name.startswith("/") or ".." in Path(normalized_name).parts:
            raise ValueError("Unsafe archive path")
        total_uncompressed += entry.file_size
        if entry.file_size > limits.max_archive_uncompressed_bytes:
            raise IngestionLimitError("Archive member size limit exceeded")
        ratio = entry.file_size / max(entry.compress_size, 1)
        if ratio > limits.max_archive_ratio:
            raise IngestionLimitError("Archive compression ratio limit exceeded")
    if total_uncompressed > limits.max_archive_uncompressed_bytes:
        raise IngestionLimitError("Archive expanded size limit exceeded")


def _parse_isolated(
    path: Path,
    extension: str,
    adapter_modules: tuple[str, ...],
    limits: LoadLimits,
) -> tuple[str, dict[str, Any]]:
    request = {
        "path": str(path.resolve()),
        "extension": extension,
        "adapter_modules": list(adapter_modules),
        "limits": asdict(limits),
    }
    with tempfile.TemporaryDirectory(prefix="rag-parse-") as temporary_directory:
        child_environment = {
            key: value for key, value in os.environ.items()
            if not any(marker in key.upper() for marker in _SECRET_ENV_MARKERS)
        }
        for key in ("TEMP", "TMP", "TMPDIR"):
            child_environment[key] = temporary_directory
        child_environment["PYTHONPATH"] = str(PROJECT_ROOT)
        try:
            result = subprocess.run(
                [sys.executable, "-m", "rag.parse_worker"],
                input=json.dumps(request),
                capture_output=True,
                text=True,
                timeout=limits.parser_timeout_seconds,
                cwd=PROJECT_ROOT,
                env=child_environment,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise TimeoutError("Document parser timed out") from error
    if result.returncode != 0:
        raise RuntimeError("Document parser process failed")
    try:
        response = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError("Document parser returned invalid output") from error
    if response.get("error_type"):
        raise RuntimeError(f"Document parser failed: {response['error_type']}")
    text = response.get("text")
    metadata = response.get("metadata")
    if not isinstance(text, str) or not isinstance(metadata, dict):
        raise RuntimeError("Document parser returned an invalid result")
    return text, metadata


@dataclass(frozen=True)
class TextDocument:
    text: str
    source: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TextChunk:
    text: str
    source: str
    chunk_index: int
    metadata: dict[str, Any] = field(default_factory=dict)


class SourceAdapter(Protocol):
    def __call__(self, path: Path) -> tuple[str, dict[str, Any]]: ...


class _HTMLTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text_parts = []
        self.title_parts = []
        self.metadata = {}
        self._in_title = False
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag in {"script", "style", "noscript"}:
            self._skip_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "meta" and attributes.get("name", "").casefold() in {"author", "description"}:
            key = attributes["name"].casefold()
            value = attributes.get("content")
            if value:
                self.metadata[key] = value.strip()

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data.strip())
        if not self._skip_depth and data.strip():
            self.text_parts.append(data.strip())


def _base_metadata(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "title": path.stem,
        "author": None,
        "domain": path.parent.name,
        "file_type": path.suffix.lower(),
        "modified_at": stat.st_mtime,
    }


def _load_text(path: Path) -> tuple[str, dict[str, Any]]:
    return path.read_text(encoding="utf-8", errors="replace"), {}


def _load_pdf(path: Path) -> tuple[str, dict[str, Any]]:
    from pypdf import PdfReader

    reader = PdfReader(path)
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    metadata = {}
    if reader.metadata:
        for source_key, metadata_key in (
            ("/Title", "title"),
            ("/Author", "author"),
            ("/CreationDate", "created_at"),
        ):
            value = reader.metadata.get(source_key)
            if value:
                metadata[metadata_key] = str(value)
    return text, metadata


def _load_html(path: Path) -> tuple[str, dict[str, Any]]:
    parser = _HTMLTextExtractor()
    parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    metadata = {}
    title = " ".join(part for part in parser.title_parts if part)
    if title:
        metadata["title"] = title
    metadata.update({
        "author" if key == "author" else "description": value
        for key, value in parser.metadata.items()
    })
    return "\n".join(parser.text_parts), metadata


def _load_csv(path: Path) -> tuple[str, dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row_number, row in enumerate(reader, start=1):
            values = [f"{key}: {value}" for key, value in row.items() if value]
            if values:
                records.append(f"Row {row_number}\n" + "\n".join(values))
    return "\n\n".join(records), {"row_count": len(records)}


def _load_xlsx(path: Path) -> tuple[str, dict[str, Any]]:
    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise RuntimeError("Install openpyxl to parse .xlsx files") from error

    workbook = load_workbook(path, read_only=True, data_only=True)
    sheets = []
    for worksheet in workbook.worksheets:
        rows = worksheet.iter_rows(values_only=True)
        headers = next(rows, ())
        headers = [str(value) if value is not None else f"column_{index + 1}" for index, value in enumerate(headers)]
        sheet_lines = [f"Sheet: {worksheet.title}"]
        for row_number, row in enumerate(rows, start=2):
            values = [
                f"{headers[index]}: {value}"
                for index, value in enumerate(row)
                if value is not None and index < len(headers)
            ]
            if values:
                sheet_lines.append(f"Row {row_number}: " + "; ".join(values))
        sheets.append("\n".join(sheet_lines))
    sheet_names = [worksheet.title for worksheet in workbook.worksheets]
    workbook.close()
    return "\n\n".join(sheets), {"sheet_names": sheet_names}


def _load_docx(path: Path) -> tuple[str, dict[str, Any]]:
    try:
        from docx import Document
    except ImportError as error:
        raise RuntimeError("Install python-docx to parse .docx files") from error

    document = Document(path)
    text_parts = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table_index, table in enumerate(document.tables, start=1):
        text_parts.append(f"Table {table_index}")
        text_parts.extend(
            " | ".join(cell.text.strip() for cell in row.cells)
            for row in table.rows
        )
    properties = document.core_properties
    metadata = {}
    if properties.title:
        metadata["title"] = properties.title
    if properties.author:
        metadata["author"] = properties.author
    if properties.created:
        metadata["created_at"] = properties.created.isoformat()
    return "\n\n".join(text_parts), metadata


def _quote_sqlite_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _load_sqlite(path: Path) -> tuple[str, dict[str, Any]]:
    database_uri = f"{path.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(database_uri, uri=True)) as connection:
        table_names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        table_parts = []
        for table_name in table_names:
            quoted_table = _quote_sqlite_identifier(table_name)
            columns = [
                row[1]
                for row in connection.execute(f"PRAGMA table_info({quoted_table})")
            ]
            table_lines = [f"Table: {table_name}", "Columns: " + ", ".join(columns)]
            rows = connection.execute(
                f"SELECT * FROM {quoted_table} LIMIT ?",
                (SQLITE_ROW_LIMIT + 1,),
            ).fetchall()
            for row_number, row in enumerate(rows[:SQLITE_ROW_LIMIT], start=1):
                values = [
                    f"{column}: {str(value)[:1000]}"
                    for column, value in zip(columns, row)
                    if value is not None
                ]
                table_lines.append(f"Row {row_number}: " + "; ".join(values))
            if len(rows) > SQLITE_ROW_LIMIT:
                table_lines.append(f"Additional rows omitted after {SQLITE_ROW_LIMIT} rows.")
            table_parts.append("\n".join(table_lines))
    return "\n\n".join(table_parts), {"table_names": table_names}


SOURCE_ADAPTERS: dict[str, SourceAdapter] = {
    ".txt": _load_text,
    ".md": _load_text,
    ".pdf": _load_pdf,
    ".html": _load_html,
    ".htm": _load_html,
    ".csv": _load_csv,
    ".xlsx": _load_xlsx,
    ".docx": _load_docx,
    ".db": _load_sqlite,
    ".sqlite": _load_sqlite,
    ".sqlite3": _load_sqlite,
}
SUPPORTED_EXTENSIONS = set(SOURCE_ADAPTERS)


def register_source_adapter(
    extension: str,
    adapter: SourceAdapter,
    *,
    replace: bool = False,
) -> None:
    normalized_extension = extension.casefold()
    if not normalized_extension.startswith("."):
        normalized_extension = f".{normalized_extension}"
    if not normalized_extension[1:] or not callable(adapter):
        raise ValueError("A source adapter needs a file extension and callable loader")
    if normalized_extension in SOURCE_ADAPTERS and not replace:
        raise ValueError(f"An adapter is already registered for {normalized_extension}")
    SOURCE_ADAPTERS[normalized_extension] = adapter
    SUPPORTED_EXTENSIONS.add(normalized_extension)


def load_documents(
    source_dir: Path,
    required_metadata: tuple[str, ...] | list[str] = (),
    errors: list[dict[str, str]] | None = None,
    skip_invalid: bool = False,
    *,
    limits: LoadLimits | None = None,
    scanner: FileScanner | None = None,
    adapter_modules: tuple[str, ...] = (),
) -> list[TextDocument]:
    source_dir = Path(source_dir)
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Document folder does not exist: {source_dir}")

    limits = limits or LoadLimits.from_environment()
    candidate_paths = [
        path for path in sorted(source_dir.rglob("*"))
        if path.is_file() and path.suffix.casefold() in SOURCE_ADAPTERS
    ]
    if any(path.is_symlink() for path in candidate_paths):
        raise ValueError("Symbolic-link sources are not supported")
    if len(candidate_paths) > limits.max_files:
        raise IngestionLimitError("Supported file count limit exceeded")
    total_bytes = sum(path.stat().st_size for path in candidate_paths)
    if total_bytes > limits.max_total_bytes:
        raise IngestionLimitError("Aggregate source size limit exceeded")

    documents = []
    for path in candidate_paths:
        source = path.relative_to(source_dir).as_posix()
        try:
            suffix = path.suffix.casefold()
            if path.stat().st_size > limits.max_file_bytes:
                raise IngestionLimitError("Per-file size limit exceeded")
            _validate_archive(path, limits)
            if scanner is not None:
                scanner.scan(path)
            text, metadata = _parse_isolated(
                path,
                suffix,
                tuple(adapter_modules),
                limits,
            )
            if not text.strip():
                raise ValueError("No readable text extracted")
            missing_metadata = [
                key for key in required_metadata
                if key not in metadata or metadata[key] in (None, "", [], {})
            ]
            if missing_metadata:
                raise ValueError(
                    f"{path.relative_to(source_dir).as_posix()} is missing required metadata: "
                    f"{', '.join(missing_metadata)}"
                )
            documents.append(TextDocument(
                text=text,
                source=source,
                metadata=metadata,
            ))
        except Exception as error:
            if not skip_invalid:
                raise ValueError(
                    f"Could not load {source} ({type(error).__name__})"
                ) from None
            if errors is not None:
                errors.append({
                    "source": source,
                    "error": type(error).__name__,
                })

    if not documents:
        extensions = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"No readable documents found in {source_dir} ({extensions})")
    return documents


def chunk_text(text: str, chunk_size: int = 900, chunk_overlap: int = 150) -> list[str]:
    if chunk_size < 1:
        raise ValueError("chunk_size must be greater than zero")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap must be between zero and chunk_size - 1")

    text = text.strip()
    if not text:
        return []

    pieces = _split_recursively(text, chunk_size, chunk_overlap, CHUNK_SEPARATORS)
    chunks = []
    current = ""
    for piece in pieces:
        if len(current) + len(piece) <= chunk_size:
            current += piece
            continue

        if current.strip():
            chunks.append(current.strip())
        max_overlap = min(
            chunk_overlap,
            len(current),
            max(0, chunk_size - len(piece)),
        )
        overlap_start = len(current) - max_overlap
        if max_overlap:
            previous_boundary = max(
                current.rfind(" ", 0, overlap_start),
                current.rfind("\n", 0, overlap_start),
            )
            if previous_boundary >= 0:
                candidate_start = previous_boundary + 1
                if len(current) - candidate_start <= chunk_size - len(piece):
                    overlap_start = candidate_start
        overlap = current[overlap_start:] if max_overlap else ""
        current = overlap + piece

    if current.strip():
        chunks.append(current.strip())
    return chunks


def _split_recursively(
    text: str,
    chunk_size: int,
    chunk_overlap: int,
    separators: tuple[str, ...],
) -> list[str]:
    if len(text) <= chunk_size:
        return [text] if text else []
    fallback_size = max(1, chunk_size - chunk_overlap)
    if not separators:
        return [text[index:index + fallback_size] for index in range(0, len(text), fallback_size)]

    separator = separators[0]
    if not separator:
        return [text[index:index + fallback_size] for index in range(0, len(text), fallback_size)]
    if separator not in text:
        return _split_recursively(text, chunk_size, chunk_overlap, separators[1:])

    parts = text.split(separator)
    separated_parts = [part + separator for part in parts[:-1]] + [parts[-1]]
    pieces = []
    for part in separated_parts:
        if len(part) <= chunk_size:
            pieces.append(part)
        else:
            pieces.extend(
                _split_recursively(part, chunk_size, chunk_overlap, separators[1:])
            )
    return pieces


def make_chunks(
    documents: list[TextDocument], chunk_size: int = 900, chunk_overlap: int = 150
) -> list[TextChunk]:
    chunks = []
    for document in documents:
        for index, text in enumerate(chunk_text(document.text, chunk_size, chunk_overlap)):
            chunks.append(TextChunk(
                text=text,
                source=document.source,
                chunk_index=index,
                metadata={**document.metadata, "chunk_index": index},
            ))
    return chunks