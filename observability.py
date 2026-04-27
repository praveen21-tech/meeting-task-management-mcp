"""
Observability — structured logging, tracing, and monitoring.

Provides:
- Structured JSON logging for all tool invocations
- Simple in-process trace spans for latency tracking
- Event counters for monitoring tool usage
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

LOG_DIR = Path(__file__).parent / "data" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ── Structured logger ─────────────────────────────────────────────────────────

_struct_logger = logging.getLogger("meeting_mcp.structured")
_file_handler = logging.FileHandler(LOG_DIR / "events.jsonl", encoding="utf-8")
_file_handler.setFormatter(logging.Formatter("%(message)s"))
_struct_logger.addHandler(_file_handler)
_struct_logger.setLevel(logging.DEBUG)
_struct_logger.propagate = False


def log_event(event_type: str, data: dict[str, Any]) -> None:
    """Write a structured JSON event to the event log."""
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event_type,
        **data,
    }
    _struct_logger.info(json.dumps(record, default=str))


# ── In-process tracing ────────────────────────────────────────────────────────

_active_traces: dict[str, dict] = {}


@contextmanager
def trace(operation: str, metadata: dict[str, Any] | None = None) -> Generator[dict, None, None]:
    """
    Context manager that records a trace span with duration.

    Usage:
        with trace("ingest_meeting", {"title": title}) as span:
            # do work
            span["meeting_id"] = result_id
    """
    trace_id = str(uuid.uuid4())[:8]
    span: dict[str, Any] = {
        "trace_id": trace_id,
        "operation": operation,
        "started_at": datetime.now(timezone.utc).isoformat(),
        **(metadata or {}),
    }
    _active_traces[trace_id] = span
    start = time.perf_counter()

    log_event("trace.start", {"trace_id": trace_id, "operation": operation})

    try:
        yield span
        span["status"] = "ok"
    except Exception as e:
        span["status"] = "error"
        span["error"] = str(e)
        raise
    finally:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        span["duration_ms"] = duration_ms
        _active_traces.pop(trace_id, None)
        log_event("trace.end", span)


# ── Counters ──────────────────────────────────────────────────────────────────

_counters: dict[str, int] = {}


def increment(metric: str, value: int = 1) -> None:
    """Increment a named counter."""
    _counters[metric] = _counters.get(metric, 0) + value
    log_event("metric.increment", {"metric": metric, "value": value, "total": _counters[metric]})


def get_metrics() -> dict[str, int]:
    """Return all current counter values."""
    return dict(_counters)


# ── Tool invocation decorator ─────────────────────────────────────────────────

def observe_tool(tool_name: str):
    """Decorator that adds tracing and metrics to an MCP tool function."""
    def decorator(fn):
        def wrapper(*args, **kwargs):
            increment(f"tool.{tool_name}.calls")
            with trace(tool_name, {"args_keys": list(kwargs.keys())}) as span:
                result = fn(*args, **kwargs)
                if isinstance(result, dict) and "error" in result:
                    increment(f"tool.{tool_name}.errors")
                    span["error"] = result["error"]
                else:
                    increment(f"tool.{tool_name}.success")
                return result
        wrapper.__name__ = fn.__name__
        wrapper.__doc__ = fn.__doc__
        return wrapper
    return decorator
