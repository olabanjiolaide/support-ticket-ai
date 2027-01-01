import time
import unittest
from support_ticket_ai.core.tracing import build_span, spans_to_jsonl


class Redaction(unittest.TestCase):
    def test_nested_values_and_snapshots(self):
        data = {"rows": [{"Message": "private message", "note": "ask a@example.org"}]}
        span = build_span("triage", start_perf=time.perf_counter(), attributes=data)
        data["rows"].append("added later")
        report = spans_to_jsonl([span])
        for value in ("private message", "a@example.org", "added later"):
            self.assertNotIn(value, report)
        self.assertIn("private message", data["rows"][0]["Message"])

    def test_recursion_limit(self):
        data = {}
        data["self"] = data
        self.assertIn("[REDACTED]", spans_to_jsonl([build_span(
            "triage", start_perf=time.perf_counter(), attributes=data)]))
