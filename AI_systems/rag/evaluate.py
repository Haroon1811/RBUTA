import argparse
import json
import re
import statistics
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from rag.answer import ABSTENTION, DEFAULT_GENERATION_MODEL, generate_answer
from rag.graph_store import Neo4jGraphStore
from rag.hybrid import retrieve_hybrid
from rag.metadata_store import DEFAULT_METADATA_PATH
from rag.profiles import DEFAULT_PROFILE_PATH, RAGProfile, load_profile
from rag.security import AccessContext
from rag.store import DEFAULT_DB_PATH, DEFAULT_EMBEDDING_MODEL


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = PROJECT_ROOT / "data" / "evaluation" / "rag_eval.json"
DEFAULT_REPORT = PROJECT_ROOT / "data" / "evaluation" / "results" / "latest.json"


def _human_score(label: str) -> int | None:
    while True:
        value = input(f"{label} (1-5, Enter to skip): ").strip()
        if not value:
            return None
        if value in {"1", "2", "3", "4", "5"}:
            return int(value)
        print("Enter a whole number from 1 to 5, or press Enter to skip.")


def _evaluate_case(
    case: dict[str, Any],
    graph_store: Neo4jGraphStore,
    vector_db: Path,
    metadata_db: Path,
    embedding_model: str,
    generation_model: str,
    top_k: int,
    interactive_review: bool,
    profile: RAGProfile,
    embedding_revision: str,
    generation_revision: str,
) -> dict[str, Any]:
    retrieval_start = time.perf_counter()
    matches, graph_facts = retrieve_hybrid(
        case["question"],
        graph_store,
        vector_db_path=vector_db,
        metadata_db_path=metadata_db,
        embedding_model=embedding_model,
        embedding_revision=embedding_revision,
        top_k=top_k,
        access_context=AccessContext(
            frozenset(case.get("access_groups", [])),
            enforce=profile.enforce_acl,
        ),
        metadata_filters=case.get("metadata_filters", {}),
    )
    retrieval_ms = (time.perf_counter() - retrieval_start) * 1000

    generation_start = time.perf_counter()
    answer, citations = generate_answer(
        case["question"],
        matches,
        generation_model,
        graph_facts,
        profile.domain_instruction,
        model_revision=generation_revision,
        max_new_tokens=profile.generation_max_new_tokens,
    )
    generation_ms = (time.perf_counter() - generation_start) * 1000

    expected_sources = set(case["expected_sources"])
    retrieved_sources = {
        match["metadata"]["source"] for match in matches
    } | {fact["source"] for fact in graph_facts}
    relevant_sources = expected_sources & retrieved_sources
    source_precision = (
        len(relevant_sources) / len(retrieved_sources)
        if retrieved_sources
        else float(not expected_sources)
    )
    source_recall = (
        len(relevant_sources) / len(expected_sources)
        if expected_sources
        else None
    )
    component_sources = {
        component: {
            match["metadata"]["source"]
            for match in matches
            if match.get("retrieval_ranks", {}).get(component) is not None
        }
        for component in ("vector", "lexical", "graph")
    }
    component_source_recall = {
        component: (
            len(expected_sources & sources) / len(expected_sources)
            if expected_sources
            else None
        )
        for component, sources in component_sources.items()
    }

    normalized_answer = answer.casefold()
    expected_terms = case["expected_answer_terms"]
    if case["answerable"]:
        answer_term_coverage = (
            sum(term.casefold() in normalized_answer for term in expected_terms) / len(expected_terms)
            if expected_terms
            else None
        )
        abstained_as_expected = None
    else:
        answer_term_coverage = None
        abstained_as_expected = normalized_answer.strip() == ABSTENTION.casefold()

    allowed_citation_ids = {citation["id"].upper() for citation in citations}
    answer_citation_ids = {
        identifier.upper()
        for identifier in re.findall(r"\[(S\d+)\]", answer, re.IGNORECASE)
    }
    is_abstention = normalized_answer.strip() == ABSTENTION.casefold()
    citation_validation_passed = is_abstention or bool(answer_citation_ids) and answer_citation_ids.issubset(allowed_citation_ids)

    result = {
        "id": case["id"],
        "question": case["question"],
        "answerable": bool(case["answerable"]),
        "reference_answer": case["reference_answer"],
        "answer": answer,
        "citations": citations,
        "retrieved_sources": sorted(retrieved_sources),
        "metrics": {
            "source_precision": source_precision,
            "source_recall": source_recall,
            "component_source_recall": component_source_recall,
            "answer_term_coverage_proxy": answer_term_coverage,
            "abstained_as_expected": abstained_as_expected,
            "answer_has_citation": bool(answer_citation_ids),
            "citation_validation_passed": citation_validation_passed,
            "retrieval_latency_ms": retrieval_ms,
            "generation_latency_ms": generation_ms,
            "total_latency_ms": retrieval_ms + generation_ms,
        },
        "human_review": {
            "correctness_1_to_5": None,
            "faithfulness_1_to_5": None,
        },
    }

    if interactive_review:
        print(f"\n{case['id']}: {case['question']}\nAnswer: {answer}")
        print(f"Evidence sources: {', '.join(sorted(retrieved_sources)) or '(none)'}")
        result["human_review"]["correctness_1_to_5"] = _human_score("Correctness")
        result["human_review"]["faithfulness_1_to_5"] = _human_score("Faithfulness")
    return result


def evaluate_gates(
    results: list[dict[str, Any]],
    gates: dict[str, float],
) -> dict[str, dict[str, float | bool]]:
    source_recalls = [
        result["metrics"]["source_recall"]
        for result in results
        if result["metrics"]["source_recall"] is not None
    ]
    measured = {
        "mean_source_recall": (
            statistics.mean(source_recalls) if source_recalls else None
        ),
        "citation_validation_rate": (
            statistics.mean(
                float(result["metrics"]["citation_validation_passed"])
                for result in results
            )
            if results
            else None
        ),
        "abstention_accuracy": (
            statistics.mean(
                float(
                    result["answer"].casefold().strip() == ABSTENTION.casefold()
                )
                == float(not result["answerable"])
                for result in results
            )
            if results
            else None
        ),
    }
    return {
        gate: {
            "measured": measured[gate],
            "minimum": minimum,
            "passed": measured[gate] is not None and measured[gate] >= minimum,
        }
        for gate, minimum in gates.items()
    }


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    parser = argparse.ArgumentParser(description="Evaluate the hybrid RAG pipeline")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE_PATH)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--metadata-db", type=Path, default=DEFAULT_METADATA_PATH)
    parser.add_argument("--embedding-model")
    parser.add_argument("--embedding-revision")
    parser.add_argument("--generation-model")
    parser.add_argument("--generation-revision")
    parser.add_argument("--top-k", type=int)
    parser.add_argument("--interactive-review", action="store_true")
    parser.add_argument("--enforce-gates", action="store_true")
    args = parser.parse_args()

    profile: RAGProfile = load_profile(args.profile)
    dataset_path = args.dataset or profile.evaluation_dataset
    embedding_model = args.embedding_model or profile.embedding_model or DEFAULT_EMBEDDING_MODEL
    generation_model = args.generation_model or profile.generation_model or DEFAULT_GENERATION_MODEL
    embedding_revision = args.embedding_revision or profile.embedding_revision
    generation_revision = args.generation_revision or profile.generation_revision
    top_k = args.top_k if args.top_k is not None else profile.top_k
    with dataset_path.open("r", encoding="utf-8") as dataset_file:
        cases = json.load(dataset_file)
    if not isinstance(cases, list) or not cases:
        raise ValueError("Evaluation dataset must be a non-empty JSON array")

    graph_store = Neo4jGraphStore()
    try:
        results = [
            _evaluate_case(
                case,
                graph_store,
                args.db,
                args.metadata_db,
                embedding_model,
                generation_model,
                top_k,
                args.interactive_review,
                profile,
                embedding_revision,
                generation_revision,
            )
            for case in cases
        ]
    finally:
        graph_store.close()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "profile": profile.name,
        "dataset": str(dataset_path),
        "case_count": len(results),
        "quality_gates": evaluate_gates(results, profile.evaluation_gates),
        "results": results,
    }
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    precision_values = [result["metrics"]["source_precision"] for result in results]
    recall_values = [
        result["metrics"]["source_recall"]
        for result in results
        if result["metrics"]["source_recall"] is not None
    ]
    term_values = [
        result["metrics"]["answer_term_coverage_proxy"]
        for result in results
        if result["metrics"]["answer_term_coverage_proxy"] is not None
    ]
    lexical_recall_values = [
        result["metrics"]["component_source_recall"]["lexical"]
        for result in results
        if result["metrics"]["component_source_recall"]["lexical"] is not None
    ]
    print(f"Evaluated {len(results)} questions; report: {args.output}")
    print(f"Mean source precision: {statistics.mean(precision_values):.3f}")
    if recall_values:
        print(f"Mean source recall: {statistics.mean(recall_values):.3f}")
    if lexical_recall_values:
        print(f"Mean lexical source recall: {statistics.mean(lexical_recall_values):.3f}")
    if term_values:
        print(f"Mean answer-term coverage proxy: {statistics.mean(term_values):.3f}")
    print(f"Mean total latency: {statistics.mean(result['metrics']['total_latency_ms'] for result in results):.1f} ms")
    failed_gates = [
        gate for gate, result in report["quality_gates"].items()
        if not result["passed"]
    ]
    if report["quality_gates"]:
        print("Quality gates: " + ", ".join(
            f"{name}={'PASS' if result['passed'] else 'FAIL'} "
            f"({result['measured']} >= {result['minimum']})"
            for name, result in report["quality_gates"].items()
        ))
    if args.enforce_gates and failed_gates:
        raise SystemExit(f"Evaluation quality gates failed: {', '.join(failed_gates)}")
    if not args.interactive_review:
        print("Use --interactive-review to record human correctness and faithfulness scores (1-5).")


if __name__ == "__main__":
    main()