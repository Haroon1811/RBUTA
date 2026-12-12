import argparse
import json
from pathlib import Path
import statistics
from time import perf_counter
from typing import Any

from rag.answer import _MAX_GENERATION_TOKENS, _get_generator, run_generation
from rag.model_runtime import model_device, warm_models
from rag.profiles import DEFAULT_PROFILE_PATH, RAGProfile, load_profile
from rag.store import _encode, _get_embedder


def _summary(samples: list[float]) -> dict[str, float]:
    ordered = sorted(samples)
    p95_index = min(len(ordered) - 1, max(0, int(len(ordered) * 0.95 + 0.999) - 1))
    mean_ms = statistics.mean(samples)
    return {
        "mean_ms": mean_ms,
        "p50_ms": statistics.median(samples),
        "p95_ms": ordered[p95_index],
        "requests_per_second": 1000 / mean_ms if mean_ms else 0,
    }


def benchmark(profile: RAGProfile, iterations: int) -> dict[str, Any]:
    warmup = warm_models(profile)
    device = model_device()
    embedder = _get_embedder(
        profile.embedding_model,
        profile.embedding_revision,
        device,
    )
    generator = _get_generator(
        profile.generation_model,
        profile.generation_revision,
        device,
    )
    embedding_samples = []
    generation_samples = []
    for _ in range(iterations):
        started = perf_counter()
        _encode(embedder, ["synthetic model benchmark input"], normalize_embeddings=True)
        embedding_samples.append((perf_counter() - started) * 1000)
        started = perf_counter()
        run_generation(
            generator,
            "Summarize: synthetic model benchmark input.",
            min(profile.generation_max_new_tokens, 16, _MAX_GENERATION_TOKENS),
        )
        generation_samples.append((perf_counter() - started) * 1000)
    return {
        "profile": profile.name,
        "device": device,
        "embedding_model": profile.embedding_model,
        "embedding_revision": profile.embedding_revision,
        "generation_model": profile.generation_model,
        "generation_revision": profile.generation_revision,
        "iterations": iterations,
        "warmup": warmup,
        "embedding": _summary(embedding_samples),
        "generation": _summary(generation_samples),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark configured local RAG models")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE_PATH)
    parser.add_argument("--iterations", type=int, default=10)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 1 <= args.iterations <= 100:
        parser.error("--iterations must be between 1 and 100")
    result = benchmark(load_profile(args.profile), args.iterations)
    serialized = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized, encoding="utf-8")
    print(serialized)


if __name__ == "__main__":
    main()