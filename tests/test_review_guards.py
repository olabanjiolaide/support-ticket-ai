import unittest
from unittest.mock import Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from support_ticket_ai.serving.privacy import RedactPII, review_prompt
from support_ticket_ai.experiments.evidence_first import evaluate


class Guards(unittest.TestCase):
    def test_nested_contact(self):
        app = FastAPI()
        app.add_middleware(RedactPII)

        @app.post("/")
        def echo(payload: dict):
            return payload

        with TestClient(app) as client:
            raw = "a@example.org +1 555 123 4567"
            masked = client.post("/", json={"rows": [raw]}).json()["rows"][0]
            self.assertEqual(len(masked), len(raw))
            self.assertNotIn("@", masked)
            self.assertNotIn("555", masked)
            self.assertEqual(client.post("/", content="bad").status_code, 415)

    def test_gate_before_classification(self):
        model = Mock()
        group = dict(parts=["part-1"], missing=["product version"], conflict=False)
        self.assertEqual(evaluate("Payment failed", [group], model)["gate"], "clarify")
        model.predict.assert_not_called()
        group["missing"] = []
        evaluate("Payment failed", [group], model)
        model.predict.assert_called_once_with("Payment failed")
        with self.assertRaises(ValueError):
            evaluate("Payment failed", [group, group], model)

    def test_review(self):
        for text in (
            "Great, charged twice again",
            "I'm desperate",
            "Unknown error code",
        ):
            self.assertTrue(review_prompt(text))
        self.assertIsNone(review_prompt("Send my invoice"))
