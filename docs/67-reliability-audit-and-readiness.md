# Reliability audit and readiness — v0.45

The review found that rejected reference extractions lost their validation reasons and saved pilot summaries had no independent bookkeeping check. This release adds bounded failure diagnostics and an offline audit. It keeps the dedicated resolver's prompt, schema, one-attempt policy and decision rules unchanged, so it does not claim a model-quality improvement.

## Evidence and limits

| Area | Evidence | Status |
|---|---|---|
| Local application | Automated API, persistence, review-workflow and frontend checks | Verified within test coverage; every prediction still requires human review |
| Reference reports | Offline recomputation of fixture identity, source evidence, derived decisions, metrics and pair totals | Implemented for the original contrast and dedicated resolver formats |
| Latest uploaded dedicated resolver run | 6 of 12 valid responses; one wrong kind among the valid responses | Blocked from integration; failed cases remain failures |
| Reference prompt and schema | Golden hashes and regression checks | Frozen by this change |
| Semantic completeness and clarification wording | Exact source quotes alone cannot establish the intended referent | Human review and fresh evaluation required |
| Independent accuracy and external certification | Existing development cases and unit tests are insufficient | Not established |
| Public deployment | Local loopback service is not an assessed public service | Separate security, privacy and operational assessment required |

The small authored contrast fixture is a development regression suite. Its labels and cases were available during development. Passing it would not estimate performance on unseen requests. Valid-only totals exclude failed generations; always read those totals alongside the valid/failed counts and complete-pair results.

## Audit a saved report without calling Ollama

From the project directory in the activated Python environment:

```console
python -m support_ticket_ai.reference_audit --report artifacts/references-7b-resolution.json --output artifacts/references-7b-resolution-audit.json
```

Use the actual saved report path. Choose a new output filename on each run; existing audit files are not overwritten. The command rejects malformed reports, mismatched source labels or identities, inconsistent derived decisions and incorrect metrics. A successful audit can still report `blocked_by_observed_failures`: the bookkeeping passed while the experiment failed its development checks.

The audit accepts only the exact LF or CRLF serialization of the packaged fixture for legacy raw hashes. New reports additionally record a canonical JSON content hash. This handles Windows/Linux checkout differences without ignoring source-text or label changes.

An audit verifies internal consistency against the packaged contract. It cannot prove the model was actually called, authenticate report provenance, identify all semantic errors, approve generated wording or confer certification.

## Collect actionable failure diagnostics

To rerun the same dedicated resolver with diagnostics, retain the same model and choose a fresh output path:

```console
python -m support_ticket_ai.reference_resolution --model qwen2.5:7b --output artifacts/references-7b-resolution-diagnostics.json
python -m support_ticket_ai.reference_audit --report artifacts/references-7b-resolution-diagnostics.json --output artifacts/references-7b-resolution-diagnostics-audit.json
```

This makes twelve one-attempt calls on the existing fixture. Record and compare the model digest. The saved failure contains a fixed validation rule, a fixed field name, an optional numeric candidate index and an evaluation stage. Diagnostics never copy rejected values or raw exception messages. This avoids adding customer text through the error-reporting path; the pilot report itself still includes fixture text and accepted evidence.

Useful rules distinguish unknown fragments, quotes absent from their fragment, duplicate or overlapping candidates, and candidates that do not precede the reference. Earlier reports cannot recover reasons that were never saved; they can still be audited for the fields they contain.

## Development gates before considering integration

1. Retain all twelve cases and report every failure; do not replace failed cases with successful retries.
2. Obtain valid outputs for all cases and zero observed kind/quote errors, including complete pair-level matches. These are development gates, not accuracy claims.
3. Have a reviewer check the referent, candidate completeness and proposed clarification wording against the full message. Exact quotation does not prove correct meaning.
4. Evaluate a frozen candidate on fresh cases not used to design the prompt, preserving model, prompt, schema, fixture and payload identities.
5. Review application integration separately, including explicit human confirmation, stale-result protection, cancellation and model-unavailable recovery.

No automatic customer operations are introduced. The resolver remains a CLI experiment; this release does not change server defaults or model weights.

## Release verification

The final Python suite ran 347 tests: 346 passed and one was skipped. All 13 JavaScript tests passed. A v0.45 wheel built successfully and passed the installed-package command, API, asset and prediction smoke checks outside the source checkout using a generated synthetic fixture. Both uploaded reference report formats passed offline consistency checks and retained their blocked experimental status.

No new live Ollama evaluation or manual browser assessment was performed for this release. The software checks do not establish model accuracy, semantic quality or external certification.
