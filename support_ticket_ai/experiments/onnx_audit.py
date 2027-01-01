"""Offline CPU comparison of a fitted multiclass hybrid head on identical features."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np


def review_margin(reference_calibration, quantized_calibration):
    """Bound observed upward confidence error on the calibration partition only."""
    reference = np.asarray(reference_calibration, dtype=float)
    quantized = np.asarray(quantized_calibration, dtype=float)
    if (reference.ndim != 2 or reference.shape != quantized.shape or not len(reference)
            or reference.shape[1] < 2 or not np.isfinite(reference).all()
            or not np.isfinite(quantized).all()
            or not np.allclose(reference.sum(axis=1), 1)
            or not np.allclose(quantized.sum(axis=1), 1)
            or (reference < 0).any() or (quantized < 0).any()):
        raise ValueError("Invalid calibration probabilities")
    return max(0., float((quantized.max(axis=1) - reference.max(axis=1)).max()))


def review_outcomes(reference, quantized, scope, category_cutoff, scope_cutoff, margin):
    """Measure review preservation; a margin never grants additional acceptance."""
    baseline = (reference.max(axis=1) >= category_cutoff) & (scope >= scope_cutoff)
    current = (quantized.max(axis=1) >= category_cutoff + margin) & (scope >= scope_cutoff)
    changed = reference.argmax(axis=1) != quantized.argmax(axis=1)
    lost = int((~baseline & current).sum())
    changed_accepted = int((current & changed).sum())
    return dict(accepted=int(current.sum()), lost_reviews=lost,
                new_reviews=int((baseline & ~current).sum()),
                accepted_label_changes=changed_accepted,
                review_preserved=lost == 0 and changed_accepted == 0)


def audit_head(model, features, scope_scores, category_cutoff=.5, scope_cutoff=.5,
               *, calibration_features=None):
    import onnx
    import onnxruntime as ort
    from onnx import TensorProto, helper, numpy_helper
    from onnxruntime.quantization import QuantType, quantize_dynamic

    weights = np.asarray(model.coef_.T, dtype=np.float32)
    bias = np.asarray(model.intercept_, dtype=np.float32)
    scope = np.asarray(scope_scores, dtype=float)
    n, width = features.shape
    classes = len(model.classes_)
    if (classes < 3 or not n or weights.shape != (width, classes)
            or bias.shape != (classes,) or scope.shape != (n,)
            or not np.isfinite(scope).all() or not ((0 <= scope) & (scope <= 1)).all()
            or not 0 <= category_cutoff <= 1 or not 0 <= scope_cutoff <= 1):
        raise ValueError("Expected aligned multiclass features, scope probabilities and cutoffs")
    reference = model.predict_proba(features)
    if not np.isfinite(reference).all():
        raise ValueError("Non-finite reference probabilities")
    graph = helper.make_graph([
        helper.make_node("MatMul", ["input", "weights"], ["products"]),
        helper.make_node("Add", ["products", "bias"], ["logits"]),
        helper.make_node("Softmax", ["logits"], ["probabilities"], axis=1),
    ], "hybrid_head", [helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, width])],
        [helper.make_tensor_value_info("probabilities", TensorProto.FLOAT, [1, classes])],
        [numpy_helper.from_array(weights, "weights"), numpy_helper.from_array(bias, "bias")])
    graph_model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9)
    onnx.checker.check_model(graph_model)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1

    def accepted(scores):
        return (scores.max(axis=1) >= category_cutoff) & (scope >= scope_cutoff)

    baseline = accepted(reference)

    def measure(path, *, calibration=False):
        session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        output, elapsed = [], []
        for i in range(n):
            row = features[i:i+1]
            values = np.asarray(row.toarray() if hasattr(row, "toarray") else row, dtype=np.float32)
            feed = {"input": values}
            if not i:
                for _ in range(5):
                    session.run(None, feed)
            start = perf_counter_ns()
            result = session.run(None, feed)[0]
            elapsed.append((perf_counter_ns()-start) / 1e6)
            output.append(result[0])
        scores = np.stack(output)
        if not np.isfinite(scores).all() or not np.allclose(scores.sum(axis=1), 1):
            raise ValueError("Invalid ONNX output")
        current = accepted(scores)
        changed = scores.argmax(axis=1) != reference.argmax(axis=1)
        report = dict(bytes=path.stat().st_size, p50_ms=float(np.median(elapsed)),
                    p95_ms=float(np.percentile(elapsed, 95)),
                    max_probability_delta=float(abs(scores-reference).max()),
                    label_changes=int(changed.sum()), accepted=int(current.sum()),
                    lost_reviews=int((~baseline & current).sum()),
                    new_reviews=int((baseline & ~current).sum()),
                    accepted_label_changes=int((changed & current & baseline).sum()))
        if calibration:
            values = []
            for i in range(calibration_features.shape[0]):
                row = calibration_features[i:i+1]
                row = np.asarray(row.toarray() if hasattr(row, "toarray") else row, dtype=np.float32)
                values.append(session.run(None, {"input": row})[0][0])
            reference_calibration = model.predict_proba(calibration_features)
            margin = review_margin(reference_calibration, np.stack(values))
            report["calibrated_review"] = dict(
                calibration_rows=len(values), margin=margin,
                adjusted_category_cutoff=category_cutoff + margin,
                **review_outcomes(reference, scores, scope, category_cutoff, scope_cutoff, margin))
        return report

    if calibration_features is not None:
        if (calibration_features is features or calibration_features.shape[0] == 0
                or calibration_features.shape[1] != width):
            raise ValueError("Expected a separate nonempty calibration matrix")

    with TemporaryDirectory() as folder:
        fp, quant = (Path(folder)/name for name in ("head.onnx", "head.int8.onnx"))
        onnx.save(graph_model, fp)
        full = measure(fp)
        if full["max_probability_delta"] > 1e-4 or full["label_changes"] or full["accepted"] != int(baseline.sum()) or full["lost_reviews"]:
            raise ValueError("FP32 export disagrees with sklearn")
        quantize_dynamic(str(fp), str(quant), per_channel=True, weight_type=QuantType.QInt8)
        if not any(node.op_type == "MatMulInteger" for node in onnx.load(quant).graph.node):
            raise ValueError("Missing integer matrix operation")
        reduced = measure(quant, calibration=calibration_features is not None)
    return dict(rows=n, reference_accepted=int(baseline.sum()), fp32=full, int8=reduced,
                review_preserved=reduced["lost_reviews"] == 0 and reduced["accepted_label_changes"] == 0, serving_changed=False,
                scope="Single-row category head only. Excludes embeddings, text processing and HTTP.",
                versions=dict(onnx=onnx.__version__, onnxruntime=ort.__version__))
