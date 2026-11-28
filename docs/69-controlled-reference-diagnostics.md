# Controlled reference diagnostics — v0.46

The dedicated resolver's latest uploaded development report contains six invalid responses and one wrong valid decision. The old report did not save the validation rules for the rejected responses. Those reasons cannot be reconstructed from its failure codes.

## What the existing evidence shows

The offline audit now recomputes counts separately for each expected kind, using every case in that slice as its denominator. These are provisional fixture labels, not independently verified production truth.

| Expected kind | Attempted | Valid | Failed | Correct kind | Wrong kind |
|---|---:|---:|---:|---:|---:|
| Clear (`none`) | 7 | 5 | 2 | 5 | 0 |
| Ambiguous (`unresolved_target`) | 5 | 1 | 4 | 0 | 1 |

The one valid ambiguous case was “Cancel it.” The extraction omitted the reference and therefore produced no clarification. Structural validity did not establish correct meaning. Do not describe five correct clear cases as evidence of reliable ambiguity handling. Failed cases are neither correct nor wrong scored outputs; they remain explicitly failed attempts.

## Changes

- `reference_resolution` accepts `--expected-model-digest`. A malformed digest is rejected; an unavailable or mismatching model stops before any generation or report save. The guard is optional for compatibility, but use it when repeating this experiment.
- `reference_audit` adds `by_expected_kind`, recomputed from the audited case results. Existing report summaries and metric rules are unchanged.
- CI adds Windows Server 2022 with Python 3.13 alongside Linux Python 3.11–3.13. This tests portability, not the user's specific Conda installation or live Ollama service.
- The resolver prompt, JSON schema, source validation, decision policy and one-attempt behavior remain unchanged. Golden prompt/schema tests verify the frozen contract.

## Update and run on Windows

Use the Anaconda Prompt. Git has previously been available in the base environment:

```bat
conda activate base
cd C:\Users\User\support-ticket-ai
git pull --ff-only
conda activate support-ticket-ai
python -m pip install --no-deps -e .
python -c "from support_ticket_ai.version import __version__; print(__version__)"
```

Confirm version 0.46.0 or later, then run:

```bat
python -m support_ticket_ai.reference_resolution --model qwen2.5:7b --expected-model-digest 845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e --output artifacts/references-7b-resolution-v046.json
python -m support_ticket_ai.reference_audit --report artifacts/references-7b-resolution-v046.json --output artifacts/references-7b-resolution-v046-audit.json
```

Use fresh filenames if either output exists. If the model digest differs, inspect the installed model identity before changing the expected value. A different digest would make this a different model comparison.

The first command makes twelve one-attempt generations when the initial identity matches. It saves fixed validation rules and evaluation stages for failures. The second command runs offline and can correctly report `blocked_by_observed_failures` even when all integrity checks pass. Return both JSON files for diagnosis. Reports contain the authored fixture messages; do not substitute private customer data.

## Windows test portability repairs

The first Windows CI run exposed nine errors in test infrastructure: six SQLite cleanup errors from fixture connections left open, and three UTF-8 fixture decoding errors under the Windows default encoding. The affected tests now explicitly close their database connections and read their Unicode fixtures as UTF-8. Application connection management already used explicit closing; no database schema or customer workflow was changed by these test repairs.

## Scope of verification

Local tests cover digest mismatch/unavailability without generation or output, malformed digests, a matching identity, frozen prompt/schema hashes, and slice counts retaining failed and wrong cases. The full local Python suite ran 355 tests: 354 passed and one optional Torch test was skipped.

No new live model result is claimed. A future prompt change should follow inspection of the newly recorded validation rules, with the known development fixture kept separate from any fresh evaluation collection. Public hosting and independent semantic accuracy remain unestablished.
