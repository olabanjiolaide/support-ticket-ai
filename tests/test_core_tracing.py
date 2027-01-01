"""Unit tests for standalone redacted step tracing helper."""

from __future__ import annotations

import json
import time

from support_ticket_ai.core.tracing import (
    REDACTED_VALUE,
    REQUIRED_GEN_AI_KEYS,
    build_gen_ai_span,
    build_span,
    spans_to_jsonl,
    validate_gen_ai_span,
)


def test_build_span_redacts_keys_and_contacts() -> None:
    start = time.perf_counter()
    span = build_span(
        "classify_ticket",
        start_perf=start,
        attributes={
            "gen_ai.operation.name": "classify",
            "ticket_text": "Private ticket body",
            "summary": "Reach me at alice@example.com or 514-555-0199",
            "confidence": 0.91,
        },
    )
    assert span.step_name == "classify_ticket"
    assert span.status == "ok"
    assert span.latency_ms >= 0.0
    assert span.attributes["ticket_text"] == REDACTED_VALUE
    assert "alice@example.com" not in span.attributes["summary"]
    assert "514-555-0199" not in span.attributes["summary"]
    assert span.attributes["confidence"] == 0.91

    payload = json.loads(spans_to_jsonl([span]))
    assert payload["trace_id"] == span.trace_id


def test_build_gen_ai_span_schema_and_redaction() -> None:
    start = time.perf_counter()
    span = build_gen_ai_span(
        "classify_ticket",
        start_perf=start,
        finish_reasons=["abstain"],
        input_tokens=42,
        output_tokens=7,
        attributes={
            "ticket_text": "Confidential customer refund request",
            "email": "bob@example.org",
            "phone": "514-555-0142",
            "summary": "Contact bob@example.org or 514-555-0142 about order",
        },
    )
    assert validate_gen_ai_span(span) == []
    assert REQUIRED_GEN_AI_KEYS.issubset(span.attributes.keys())
    assert span.attributes["gen_ai.operation.name"] == "classify"
    assert span.attributes["gen_ai.system"] == "support_ticket_ai"
    assert span.attributes["gen_ai.request.model"] == "tfidf-baseline"
    assert isinstance(span.attributes["gen_ai.response.finish_reasons"], list)
    assert span.attributes["gen_ai.response.finish_reasons"] == ["abstain"]
    assert span.attributes["gen_ai.usage.input_tokens"] == 42
    assert span.attributes["gen_ai.usage.output_tokens"] == 7

    serialized = spans_to_jsonl([span])
    assert span.attributes["ticket_text"] == REDACTED_VALUE
    assert span.attributes["email"] == REDACTED_VALUE
    assert span.attributes["phone"] == REDACTED_VALUE
    assert "Confidential customer refund request" not in serialized
    assert "bob@example.org" not in serialized
    assert "514-555-0142" not in serialized


def test_validate_gen_ai_span_reports_missing_keys() -> None:
    span = build_span(
        "classify_ticket",
        start_perf=time.perf_counter(),
        attributes={"gen_ai.operation.name": "classify"},
    )
    missing = validate_gen_ai_span(span)
    assert "gen_ai.operation.name" not in missing
    assert "gen_ai.system" in missing
    assert "gen_ai.request.model" in missing
    assert "gen_ai.response.finish_reasons" in missing
    assert "gen_ai.usage.input_tokens" in missing
    assert "gen_ai.usage.output_tokens" in missing
