"""Offline ablation. A reviewer supplies the proposed groups and unresolved slots."""

from ..core.proposal_evidence import source_fragments
from ..serving.privacy import review_prompt


def evaluate(text: str, groups: list[dict], predictor) -> dict:
    evidence = source_fragments(text)
    parts = {r["id"]: r["text"] for r in evidence["fragments"]}
    seen = set()
    questions = []
    for group in groups:
        ids = group["parts"]
        if (
            not isinstance(ids, list)
            or not ids
            or len(ids) != len(set(ids))
            or not set(ids) <= parts.keys()
            or seen.intersection(ids)
        ):
            raise ValueError("Each group needs distinct, unassigned source references")
        seen.update(ids)
        if type(group.get("conflict")) is not bool or not isinstance(
            group.get("missing"), list
        ):
            raise ValueError("Supply explicit conflict and missing-slot judgments")
        if group["conflict"]:
            questions.append(
                "Which instruction should apply to " + ", ".join(ids) + "?"
            )
        for slot in group["missing"]:
            if not isinstance(slot, str) or not slot.strip():
                raise ValueError("Provide a nonempty slot name")
            questions.append(f"What is the {slot} for {', '.join(ids)}?")
    if not parts or seen != parts.keys() or evidence["grouped_remainder"]:
        questions.append("Please separate and confirm the outstanding requests.")
    prompt = review_prompt(text)
    if prompt:
        questions.append(prompt)
    predictions = []
    if not questions:
        for group in groups:
            excerpt = " ".join(
                value for key, value in parts.items() if key in group["parts"]
            )
            predictions.append(predictor.predict(excerpt))
    return dict(
        evidence=evidence,
        groups=groups,
        gate="clarify" if questions else "classify",
        questions=questions,
        original_predictions=predictions,
    )
