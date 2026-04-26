"""
reqtrace — Lightweight request tracing for Python (Streamlit/FastAPI).

Wraps httpx/requests calls to measure per-request timing, detect N+1
patterns, and log slow/duplicate API calls during development.

Usage (Streamlit):
    from reqtrace import traced_get, traced_post
    data = traced_get("http://localhost:8090/api/v1/search", params={"q": "test"})

Usage (FastAPI middleware):
    from reqtrace import ReqTraceMiddleware
    app.add_middleware(ReqTraceMiddleware)

Remove by switching back to plain requests/httpx. No server dependency.
"""

import json
import logging
import os
import time
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any

logger = logging.getLogger("reqtrace")

# Thresholds
SLOW_THRESHOLD_MS = 1000
N1_THRESHOLD = 3
WINDOW_SEC = 2.0

_recent_lock = Lock()
_recent_calls: list[dict[str, Any]] = []


@dataclass
class TraceSummary:
    url: str
    method: str
    dur_ms: int
    status: int
    timestamp: float = field(default_factory=time.time)
    findings: list[dict[str, Any]] = field(default_factory=list)


def _detect_patterns(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect N+1, slow, and error patterns."""
    findings: list[dict[str, Any]] = []
    cutoff = time.time() - WINDOW_SEC

    with _recent_lock:
        # Prune old entries
        while _recent_calls and _recent_calls[0]["timestamp"] < cutoff:
            _recent_calls.pop(0)
        _recent_calls.append(entry)

        # N+1 detection
        import re
        pattern = re.sub(r"/[0-9a-f-]{8,}", "/:id", entry["url"])
        count = sum(
            1 for c in _recent_calls
            if re.sub(r"/[0-9a-f-]{8,}", "/:id", c["url"]) == pattern
        )
        if count >= N1_THRESHOLD:
            findings.append({
                "type": "n_plus_1",
                "pattern": pattern,
                "count": count,
                "suggestion": "Batch these calls into a single request",
            })

    # Slow request
    if entry["dur_ms"] > SLOW_THRESHOLD_MS:
        findings.append({
            "type": "slow_request",
            "dur_ms": entry["dur_ms"],
            "suggestion": "Investigate backend latency or add caching",
        })

    # HTTP error
    if entry.get("status", 0) >= 500:
        findings.append({
            "type": "server_error",
            "status": entry["status"],
            "suggestion": "Check server logs for this endpoint",
        })

    return findings


def _log_findings(entry: dict[str, Any], findings: list[dict[str, Any]]) -> None:
    for f in findings:
        logger.warning(
            "reqtrace: %s — %s %s — %s",
            f["type"], entry["method"], entry["url"], f["suggestion"],
        )


def _save_trace(entry: dict[str, Any], findings: list[dict[str, Any]]) -> None:
    """Append trace to .logs/traces.jsonl (best-effort)."""
    try:
        log_dir = Path(".logs")
        log_dir.mkdir(exist_ok=True)
        record = {**entry, "findings": findings}
        with open(log_dir / "traces.jsonl", "a") as fh:
            fh.write(json.dumps(record) + "\n")
    except Exception:
        pass  # Best-effort, never crash the app


def traced_get(url: str, **kwargs: Any) -> Any:
    """Traced wrapper around requests.get."""
    import requests
    start = time.monotonic()
    resp = requests.get(url, **kwargs)
    dur_ms = int((time.monotonic() - start) * 1000)
    entry = {"url": url, "method": "GET", "dur_ms": dur_ms, "status": resp.status_code, "timestamp": time.time()}
    findings = _detect_patterns(entry)
    _log_findings(entry, findings)
    _save_trace(entry, findings)
    return resp


def traced_post(url: str, **kwargs: Any) -> Any:
    """Traced wrapper around requests.post."""
    import requests
    start = time.monotonic()
    resp = requests.post(url, **kwargs)
    dur_ms = int((time.monotonic() - start) * 1000)
    entry = {"url": url, "method": "POST", "dur_ms": dur_ms, "status": resp.status_code, "timestamp": time.time()}
    findings = _detect_patterns(entry)
    _log_findings(entry, findings)
    _save_trace(entry, findings)
    return resp


# ASGI middleware for FastAPI/Starlette (optional)
class ReqTraceMiddleware:
    """ASGI middleware that traces every request."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.monotonic()
        status_code = 200

        async def traced_send(message: Any) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message.get("status", 200)
            await send(message)

        await self.app(scope, receive, traced_send)

        dur_ms = int((time.monotonic() - start) * 1000)
        path = scope.get("path", "/")
        method = scope.get("method", "GET")
        entry = {"url": path, "method": method, "dur_ms": dur_ms, "status": status_code, "timestamp": time.time()}
        findings = _detect_patterns(entry)
        _log_findings(entry, findings)
        _save_trace(entry, findings)
