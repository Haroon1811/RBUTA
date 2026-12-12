import os
from contextlib import contextmanager
from functools import lru_cache
from time import perf_counter
from typing import Any, Iterator

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")

from rag.profiles import RAGProfile


class QueryCancelledError(Exception):
    pass


def check_cancelled(cancellation_event: Any | None) -> None:
    if cancellation_event is not None and cancellation_event.is_set():
        raise QueryCancelledError("Query was cancelled")


@contextmanager
def cancellable_semaphore(semaphore: Any, cancellation_event: Any | None) -> Iterator[None]:
    while not semaphore.acquire(timeout=0.1):
        check_cancelled(cancellation_event)
    try:
        check_cancelled(cancellation_event)
        yield
    finally:
        semaphore.release()


def positive_int_setting(name: str, default: int, maximum: int) -> int:
    raw_value = os.environ.get(name)
    try:
        value = int(raw_value) if raw_value is not None else default
    except ValueError as error:
        raise RuntimeError(f"{name} must be an integer") from error
    if not 1 <= value <= maximum:
        raise RuntimeError(f"{name} must be between 1 and {maximum}")
    return value


def model_device() -> str:
    device = os.environ.get("RAG_MODEL_DEVICE", "cpu").strip().casefold()
    if device in {"cpu", "cuda"} or (
        device.startswith("cuda:") and device[5:].isdigit()
    ):
        return device
    raise RuntimeError("RAG_MODEL_DEVICE must be cpu, cuda, or cuda:N")


def validate_question(question: str) -> None:
    maximum = positive_int_setting("RAG_MAX_QUESTION_CHARACTERS", 10_000, 1_000_000)
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must be a non-empty string")
    if len(question) > maximum:
        raise ValueError("Question length limit exceeded")


def transformers_device(device: str) -> int:
    if device == "cpu":
        return -1
    if device == "cuda":
        return 0
    return int(device.split(":", 1)[1])


@lru_cache(maxsize=1)
def configure_torch_runtime() -> None:
    threads = positive_int_setting("RAG_TORCH_NUM_THREADS", 2, 64)
    import torch

    torch.set_num_threads(threads)


def warm_models(profile: RAGProfile) -> dict[str, float]:
    from rag.answer import _get_generator, run_generation
    from rag.store import _encode, _get_embedder

    configure_torch_runtime()
    device = model_device()

    started = perf_counter()
    embedder = _get_embedder(
        profile.embedding_model,
        profile.embedding_revision,
        device,
    )
    _encode(embedder, ["RAG model warm-up"], normalize_embeddings=True)
    embedding_warmup_ms = (perf_counter() - started) * 1000

    started = perf_counter()
    generator = _get_generator(
        profile.generation_model,
        profile.generation_revision,
        device,
    )
    run_generation(generator, "Reply with OK.", max_new_tokens=1)
    generation_warmup_ms = (perf_counter() - started) * 1000
    return {
        "embedding_warmup_ms": embedding_warmup_ms,
        "generation_warmup_ms": generation_warmup_ms,
    }