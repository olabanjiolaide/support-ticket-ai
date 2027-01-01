from importlib.util import find_spec
import unittest
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from support_ticket_ai.experiments.onnx_audit import audit_head


@unittest.skipUnless(find_spec("onnxruntime") and find_spec("onnx"), "optional ONNX audit")
class Audit(unittest.TestCase):
    def test_fitted_head(self):
        x = csr_matrix(np.random.default_rng(42).normal(size=(60, 40)))
        model = LogisticRegression().fit(x, np.arange(60) % 3)
        report = audit_head(model, x[:40], np.zeros(40), calibration_features=x[40:])
        self.assertLess(report["fp32"]["max_probability_delta"], 1e-4)
        self.assertEqual(report["int8"]["accepted"], 0)
        self.assertTrue(report["review_preserved"])
        self.assertEqual(report["int8"]["calibrated_review"]["calibration_rows"], 20)
        self.assertEqual(report["int8"]["calibrated_review"]["lost_reviews"], 0)
        with self.assertRaises(ValueError):
            audit_head(model, x, [1])


class MarginTests(unittest.TestCase):
    def test_calibration_partition_and_review_loss(self):
        from support_ticket_ai.experiments.onnx_audit import review_margin, review_outcomes
        calibration = np.array([[.48, .30, .22], [.70, .20, .10]])
        quantized = np.array([[.54, .26, .20], [.69, .21, .10]])
        margin = review_margin(calibration, quantized)
        self.assertAlmostEqual(margin, .06)
        reference = np.array([[.48, .30, .22], [.80, .10, .10], [.60, .30, .10]])
        candidate = np.array([[.53, .27, .20], [.10, .80, .10], [.60, .30, .10]])
        unadjusted = review_outcomes(reference, candidate, np.ones(3), .5, .5, 0.)
        self.assertEqual(unadjusted["lost_reviews"], 1)
        adjusted = review_outcomes(reference, candidate, np.ones(3), .5, .5, margin)
        self.assertEqual(adjusted["lost_reviews"], 0)
        self.assertEqual(adjusted["accepted_label_changes"], 1)
        self.assertFalse(adjusted["review_preserved"])
        self.assertLessEqual(adjusted["accepted"], unadjusted["accepted"])

    def test_invalid_calibration(self):
        from support_ticket_ai.experiments.onnx_audit import review_margin
        with self.assertRaises(ValueError):
            review_margin([[float("nan"), .5]], [[.5, .5]])
