from typing import Any

from rag.contracts import RAGBackends


def readiness_report(
    backends: RAGBackends | None = None,
    models_ready: bool | None = None,
) -> dict[str, Any]:
    checks: dict[str, str] = {}
    if backends is not None:
        for name in ("vector", "metadata", "graph"):
            backend = getattr(backends, name)
            probe = getattr(backend, "health_check", None)
            if not callable(probe):
                checks[name] = "unsupported"
                continue
            try:
                checks[name] = "ready" if probe() is not False else "unavailable"
            except Exception:
                checks[name] = "unavailable"
    if models_ready is not None:
        checks["models"] = "ready" if models_ready else "not_ready"
    ready = bool(checks) and all(status == "ready" for status in checks.values())
    return {"status": "ready" if ready else "not_ready", "checks": checks}