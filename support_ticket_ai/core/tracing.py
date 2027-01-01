"""Standalone OpenTelemetry-compatible step tracing with contact/PII redaction."""

from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

REDACTED_VALUE = "[REDACTED]"
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}\b")
DEFAULT_REDACT_KEYS: frozenset[str] = frozenset(
    {"email", "phone", "ticket_text", "raw_text", "message", "contact"}
)


def default_redact_text(text: str) -> str:
    """Mask email addresses and phone numbers inside free-text span fields."""
    masked = _EMAIL_RE.sub(REDACTED_VALUE, text)
    return _PHONE_RE.sub(REDACTED_VALUE, masked)


@dataclass(frozen=True)
class TraceSpan:
    """Structured OTel-style span record emitted without external SDK dependencies."""

    trace_id: str
    span_id: str
    step_name: str
    status: str
    latency_ms: float
    attributes: dict[str, Any] = field(default_factory=dict)


def build_span(
    step_name: str,
    *,
    start_perf: float,
    status: str = "ok",
    trace_id: str | None = None,
    attributes: dict[str, Any] | None = None,
    redact_text: Callable[[str], str] = default_redact_text,
    redact_keys: frozenset[str] = DEFAULT_REDACT_KEYS,
) -> TraceSpan:
    """Create a redacted OTel-compatible span record from a step start timestamp."""
    elapsed_ms = round(max(0.0, (time.perf_counter() - start_perf) * 1000.0), 3)
    cleaned: dict[str, Any] = {}
    for key, value in (attributes or {}).items():
        if key.lower() in redact_keys:
            cleaned[key] = REDACTED_VALUE
        elif isinstance(value, str):
            cleaned[key] = redact_text(value)
        else:
            cleaned[key] = value
    return TraceSpan(
        trace_id=trace_id or uuid.uuid4().hex,
        span_id=uuid.uuid4().hex[:16],
        step_name=step_name,
        status=status,
        latency_ms=elapsed_ms,
        attributes=cleaned,
    )


def spans_to_jsonl(spans: list[TraceSpan]) -> str:
    """Serialize trace spans as newline-delimited JSON."""
    return "\n".join(json.dumps(asdict(span), sort_keys=True) for span in spans)
