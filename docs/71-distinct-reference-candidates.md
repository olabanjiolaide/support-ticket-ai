# Distinct reference candidates — v0.48

The uploaded prompt-v2 run produced twelve valid outputs, eleven matching kind decisions and five pairs with both kind labels matching. All seven clear cases matched; four of five ambiguous cases matched. The remaining ambiguous case combined two possible orders into one candidate entry. The candidate-count policy then suppressed the clarification question.

These are observed development results, not an independent accuracy estimate. Candidate compatibility, completeness and question wording still require review.

## Controlled prompt-v3 candidate

Version 3 appends an explicit granularity check to the frozen version-2 prompt. Each candidate entry must denote one distinct entity. A phrase naming two distinct device identifiers must yield two exact identifier quotes rather than one combined quote. A negative and positive example show the difference using different identifiers and a different object type from the scored case.

The instruction also distinguishes one entity with a compound name or multiple aliases. The presence of the word “and” alone must not cause a split. This is an instruction to the model, not a new semantic validator. The application still cannot certify that a source-valid quote denotes exactly one entity.

The schema, source checks, candidate-count policy, model settings, fixture, one-attempt limit and renderer remain fixed. There is no automatic splitting, relabeling, repair or retry. The original default remains prompt version 1; versions 1 and 2 retain their frozen hashes. Version 3 is explicitly opt-in.

## Run the comparison

From Anaconda Prompt, update the existing editable checkout:

```bat
conda activate base
cd C:\Users\User\support-ticket-ai
git pull --ff-only
conda activate support-ticket-ai
python -c "from support_ticket_ai.version import __version__; print(__version__)"
```

Confirm version 0.48.0 or later. If Python imports an older installed copy, run `python -m pip install --no-deps -e .` from this directory.

```bat
python -m support_ticket_ai.reference_resolution --model qwen2.5:7b --prompt-version 3 --expected-model-digest 845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e --output artifacts/references-7b-resolution-prompt-v3.json
python -m support_ticket_ai.reference_audit --report artifacts/references-7b-resolution-prompt-v3.json --output artifacts/references-7b-resolution-prompt-v3-audit.json
```

Preserve the existing version-1 and version-2 reports. Choose fresh names if these outputs already exist. Return both new files. The audit can still correctly report a blocked experiment even when the report is internally consistent.

Inspect whether the two orders are extracted separately while clear single-target cases, pronouns without antecedents and direct status questions retain their behavior. Compare every case, not just the previously wrong case. A better result on these known development messages would still need fresh checks with coordinated identifiers, single compound names and aliases before integration.

If the model continues merging entities, the experiment should motivate a representation change with an explicit evaluation plan rather than silently changing counts or relabeling the result as correct.

## Verification

The full local Python suite ran 360 tests: 359 passed and one optional Torch test was skipped. Tests preserve prompt versions 1 and 2 by hash, verify identical model settings, source payload and schema across all three prompts, retain one-attempt rejection behavior, check CLI defaults/version recording and audit version/hash matching. These checks establish implementation consistency, not model performance. No live prompt-v3 result or website integration is claimed.
