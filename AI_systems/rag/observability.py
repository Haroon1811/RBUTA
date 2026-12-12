from contextlib import contextmanager, nullcontext
import logging
import math
import re
from typing import Any, Iterator

from rag.contracts import EventSink


_EVENT_FIELDS: dict[str, dict[str, type]] = {
    "rag.identity.failed": {"tenant_key": str, "error_type": str},
    "rag.request.rejected": {
        "tenant_key": str, "request_id": str, "error_type": str,
    },
    "rag.authorization.allowed": {
        "tenant_key": str, "request_id": str, "decision": str,
    },
    "rag.retrieval.completed": {
        "tenant_key": str, "request_id": str,
        "retrieval_latency_ms": float, "passage_count": int,
        "graph_fact_count": int,
    },
    "rag.answer.completed": {
        "tenant_key": str, "request_id": str,
        "total_latency_ms": float, "citation_count": int,
    },
    "rag.request.failed": {
        "tenant_key": str, "request_id": str, "error_type": str,
    },
    "rag.ingestion.failed": {"tenant_key": str, "error_type": str},
    "rag.ingestion.completed": {
        "tenant_key": str, "run_id": str, "job_id": str, "document_count": int,
        "chunk_count": int, "quarantined_count": int,
    },
    "rag.models.warmed": {
        "tenant_key": str, "embedding_warmup_ms": float,
        "generation_warmup_ms": float,
    },
    "rag.models.warm_failed": {"tenant_key": str, "error_type": str},
}
_SAFE_IDENTIFIER = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")
_SAFE_TENANT_KEY = re.compile(r"[a-f0-9]{24}\Z")
_SAFE_ERROR_TYPE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,79}\Z")
_SENSITIVE_KEYS = {
    "question", "answer", "prompt", "document", "document_text", "text",
    "exception", "exception_message", "error", "path", "source",
    "subject", "groups", "token", "authorization", "api_key", "password",
}


def _safe_attributes(event_name: str, attributes: dict[str, Any]) -> dict[str, str | int | float]:
    schema = _EVENT_FIELDS.get(event_name)
    if schema is None:
        return {}
    safe: dict[str, str | int | float] = {}
    for key, expected_type in schema.items():
        value = attributes.get(key)
        if expected_type is str and isinstance(value, str):
            if key == "tenant_key" and _SAFE_TENANT_KEY.fullmatch(value):
                safe[key] = value
            elif key == "error_type" and _SAFE_ERROR_TYPE.fullmatch(value):
                safe[key] = value
            elif key in {"request_id", "run_id", "job_id"} and _SAFE_IDENTIFIER.fullmatch(value):
                safe[key] = value
            elif key == "decision" and value == "allow":
                safe[key] = value
        elif expected_type is int and isinstance(value, int) and not isinstance(value, bool):
            if 0 <= value <= 1_000_000_000:
                safe[key] = value
        elif expected_type is float and isinstance(value, (int, float)) and not isinstance(value, bool):
            numeric = float(value)
            if math.isfinite(numeric) and 0 <= numeric <= 86_400_000:
                safe[key] = numeric
    return safe


class OpenTelemetryEventSink:
    """Allowlisted structured events plus OpenTelemetry spans and low-cardinality metrics."""

    def __init__(
        self,
        logger: logging.Logger | None = None,
        tracer: Any = None,
        meter: Any = None,
    ):
        self.logger = logger or logging.getLogger("rag.events")
        self._trace_api = None
        try:
            from opentelemetry import metrics, trace
        except ImportError:
            self.tracer = tracer
            self.meter = meter
        else:
            self._trace_api = trace
            self.tracer = tracer or trace.get_tracer("rag")
            self.meter = meter or metrics.get_meter("rag")
        self._event_counter = (
            self.meter.create_counter("rag.events", description="RAG operational events")
            if self.meter is not None else None
        )
        self._latency_histogram = (
            self.meter.create_histogram(
                "rag.operation.duration", unit="ms", description="RAG operation duration"
            )
            if self.meter is not None else None
        )

    def emit(self, event_name: str, attributes: dict[str, Any]) -> None:
        safe = _safe_attributes(event_name, attributes)
        if event_name not in _EVENT_FIELDS:
            self.logger.warning("Rejected unregistered RAG event")
            return
        self.logger.info(
            "RAG event: %s",
            event_name,
            extra={"rag_event": event_name, "rag_attributes": safe},
        )
        if self._event_counter is not None:
            self._event_counter.add(1, {"event": event_name})
        if self._latency_histogram is not None:
            for field in (
                "retrieval_latency_ms",
                "total_latency_ms",
                "embedding_warmup_ms",
                "generation_warmup_ms",
            ):
                duration = safe.get(field)
                if isinstance(duration, (int, float)):
                    self._latency_histogram.record(
                        float(duration), {"event": event_name, "operation": field}
                    )
        if self.tracer is not None and self._trace_api is not None:
            span = self._trace_api.get_current_span()
            if span.is_recording():
                span.add_event(event_name, safe)

    @contextmanager
    def span(self, name: str, attributes: dict[str, Any] | None = None) -> Iterator[None]:
        if self.tracer is None:
            yield
            return
        safe = {
            key: value for key, value in (attributes or {}).items()
            if key in {"tenant_key", "request_id"}
            and isinstance(value, str)
            and _SAFE_IDENTIFIER.fullmatch(value)
        }
        with self.tracer.start_as_current_span(name, attributes=safe) as span:
            try:
                yield
            except Exception as error:
                span.set_attribute("error.type", type(error).__name__)
                try:
                    from opentelemetry.trace import Status, StatusCode
                    span.set_status(Status(StatusCode.ERROR))
                except ImportError:
                    pass
                raise


class LoggingEventSink(OpenTelemetryEventSink):
    """Backward-compatible name for the privacy-filtered operational sink."""


class NullEventSink:
    def emit(self, event_name: str, attributes: dict[str, Any]) -> None:
        return None

    @contextmanager
    def span(self, name: str, attributes: dict[str, Any] | None = None) -> Iterator[None]:
        yield


def operation_span(
    sink: EventSink,
    name: str,
    attributes: dict[str, Any] | None = None,
):
    span = getattr(sink, "span", None)
    return span(name, attributes) if callable(span) else nullcontext()


def emit_safely(sink: EventSink, event_name: str, attributes: dict[str, Any]) -> None:
    try:
        sink.emit(event_name, attributes)
    except Exception as error:
        logging.getLogger("rag.events").error(
            "Observer failed for event %s (error_type=%s)",
            event_name,
            type(error).__name__,
        )