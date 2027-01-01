"""Unit tests for standalone redacted step tracing helper."""

from __future__ import annotations

import json
import time

from support_ticket_ai.core.tracing import REDACTED_VALUE, build_span, spans_to_jsonl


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
