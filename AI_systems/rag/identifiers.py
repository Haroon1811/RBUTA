import json
from hashlib import sha256
from pathlib import PurePosixPath


def document_id(source: str) -> str:
    normalized_source = PurePosixPath(source.replace("\\", "/")).as_posix()
    return sha256(normalized_source.encode("utf-8")).hexdigest()


def chunk_id(source: str, chunk_index: int) -> str:
    return f"{document_id(source)}:{chunk_index}"


def content_hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def metadata_hash(metadata: dict[str, object]) -> str:
    serialized = json.dumps(metadata, sort_keys=True, ensure_ascii=False, default=str)
    return sha256(serialized.encode("utf-8")).hexdigest()