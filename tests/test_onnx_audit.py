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
        report = audit_head(model, x, np.zeros(60))
        self.assertLess(report["fp32"]["max_probability_delta"], 1e-4)
        self.assertEqual(report["int8"]["accepted"], 0)
        self.assertTrue(report["review_preserved"])
        with self.assertRaises(ValueError):
            audit_head(model, x, [1])
