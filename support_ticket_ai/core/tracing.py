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
REQUIRED_GEN_AI_KEYS: frozenset[str] = frozenset(
    {
        "gen_ai.operation.name",
        "gen_ai.system",
        "gen_ai.request.model",
        "gen_ai.response.finish_reasons",
        "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens",
    }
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
    private = {name.casefold() for name in redact_keys}

    def clean(value: Any, depth: int = 0) -> Any:
        if depth > 12:
            return REDACTED_VALUE
        if isinstance(value, dict):
            return {
                redact_text(str(key)): REDACTED_VALUE
                if str(key).casefold() in private
                else clean(item, depth + 1)
                for key, item in value.items()
            }
        if isinstance(value, (tuple, list)):
            return [clean(item, depth + 1) for item in value]
        return redact_text(value) if isinstance(value, str) else value

    cleaned = clean(attributes or {})
    return TraceSpan(
        trace_id=trace_id or uuid.uuid4().hex,
        span_id=uuid.uuid4().hex[:16],
        step_name=redact_text(step_name),
        status=redact_text(status),
        latency_ms=elapsed_ms,
        attributes=cleaned,
    )


def build_gen_ai_span(
    step_name: str,
    *,
    start_perf: float,
    operation_name: str = "classify",
    system: str = "support_ticket_ai",
    request_model: str = "tfidf-baseline",
    finish_reasons: list[str] | tuple[str, ...] = ("stop",),
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    status: str = "ok",
    trace_id: str | None = None,
    attributes: dict[str, Any] | None = None,
    redact_text: Callable[[str], str] = default_redact_text,
    redact_keys: frozenset[str] = DEFAULT_REDACT_KEYS,
) -> TraceSpan:
    """Create a redacted OTel span populated with standard gen_ai.* attributes."""
    merged: dict[str, Any] = dict(attributes or {})
    merged.update(
        {
            "gen_ai.operation.name": operation_name,
            "gen_ai.system": system,
            "gen_ai.request.model": request_model,
            "gen_ai.response.finish_reasons": list(finish_reasons),
            "gen_ai.usage.input_tokens": input_tokens,
            "gen_ai.usage.output_tokens": output_tokens,
        }
    )
    return build_span(
        step_name,
        start_perf=start_perf,
        status=status,
        trace_id=trace_id,
        attributes=merged,
        redact_text=redact_text,
        redact_keys=redact_keys,
    )


def validate_gen_ai_span(span: TraceSpan) -> list[str]:
    """Return sorted list of required gen_ai.* attribute keys missing from span."""
    return sorted(key for key in REQUIRED_GEN_AI_KEYS if key not in span.attributes)


def spans_to_jsonl(spans: list[TraceSpan]) -> str:
    """Serialize trace spans as newline-delimited JSON."""
    return "\n".join(json.dumps(asdict(span), sort_keys=True) for span in spans)
