# Reference prompt-v2 comparison — v0.47

The uploaded v0.46 report and its audit were independently recomputed. The report's byte hash matched the uploaded audit; identities, source evidence, decisions and accounting passed. `blocked_by_observed_failures` means the experiment failed its development gates, not that either JSON file was missing or corrupt.

## Observed failures

| Observation | Count | Interpretation |
|---|---:|---|
| Valid structured outputs | 6/12 | Five clear decisions correct; one ambiguous decision wrong |
| Candidate-order rejection | 6/12 | A candidate did not end before the extracted reference began |
| Correct decisions among ambiguous cases | 0/5 | Four rejected outputs and the missed reference in “Cancel it.” |
| Pairs with both kind labels correct | 0/6 | No complete contrast pair passed |

Every rejected output recorded `candidate_not_preceding_reference`. The competing-orders case named candidate index 1; the other five named index 0. This establishes an order violation. Rejected extractions were not retained, so the report does not prove whether each offending quote was the reference itself, overlapping text or later text. The application must not silently drop such candidates and call the repaired output correct.

## Controlled candidate

Prompt version 2 makes the reference-first sequence explicit: locate the expression even without an antecedent, permit an empty candidate list, and consider only preceding compatible entity mentions. Fixed examples illustrate no antecedent, an object pronoun, one antecedent, two distinct antecedents and a direct status question. The examples use different surface messages from the scored fixture, but were designed after observing its failures. This is development tuning, not an independent evaluation.

Only the prompt changes. The JSON schema, evidence segmentation, validation rules, candidate-count decision policy, model settings, one-attempt behavior and fixture remain fixed. Invalid outputs remain failures. Version 1 remains the default and its existing prompt hash is unchanged. The audit accepts each supported prompt version only with its matching hash and records the version it checked.

## Run the opt-in comparison

Update the checkout in Anaconda Prompt:

```bat
conda activate base
cd C:\Users\User\support-ticket-ai
git pull --ff-only
conda activate support-ticket-ai
python -c "from support_ticket_ai.version import __version__; print(__version__)"
```

Confirm version 0.47.0 or later. The previous setup installed the package in editable mode, so this source update applies to it. If Python still imports an older copy, run `python -m pip install --no-deps -e .` from this directory.

```bat
python -m support_ticket_ai.reference_resolution --model qwen2.5:7b --prompt-version 2 --expected-model-digest 845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e --output artifacts/references-7b-resolution-prompt-v2.json
python -m support_ticket_ai.reference_audit --report artifacts/references-7b-resolution-prompt-v2.json --output artifacts/references-7b-resolution-prompt-v2-audit.json
```

Choose fresh output names if either exists. Preserve both v0.46 files as the version-1 reference; do not overwrite or relabel them. Return both new files for comparison. The first command makes twelve one-attempt calls after the model identity check. The second is offline.

Compare attempted/valid/failed totals, each expected-kind slice, complete contrast pairs, exact reference quotes and the recorded validation rules. A reduction in validation errors alone is insufficient: inspect the antecedents and question wording as well. Improvements on these known cases would need confirmation on fresh cases before integration.

## Verification scope

Local regression tests preserve the original prompt/schema hashes, confirm that version selection changes only the system message in mocked requests, and check that self-candidates remain rejected without retry. They check CLI defaults and saved prompt identity, reject unsupported or mismatched prompt versions, and preserve metric accounting across versions. The full local Python suite ran 358 tests: 357 passed and one optional Torch test was skipped.

These are software and report-integrity checks. No live prompt-v2 score, semantic improvement or browser integration is claimed. The local website and model weights are unchanged.
