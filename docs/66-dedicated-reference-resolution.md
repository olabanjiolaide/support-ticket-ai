# Dedicated reference and antecedent diagnostic

The v0.43 representation run returned 12 valid responses but only six expected kind matches and two fully matching pairs. It missed two required reference questions, generated three unexpected questions, and confused a status statement plus cancellation with alternative actions. The invoice contrast reversed the desired behavior. Software validation did not detect those meaning errors.

Version 0.44 adds a separate reference_resolution CLI. It extracts one referring expression and up to four preceding candidate entity mentions from the full standalone message. Each is an exact quote associated with a supplied fragment. It generates no action-choice alternatives, conditional notes or free-form questions. Python checks source membership, candidate order, duplicate spans and overlap before deriving a tentative resolution status:

| Model extraction | Derived status | Customer question |
|---|---|---|
| No reference | no_reference | None |
| Reference, no candidates | no_candidate | Ask what the reference denotes |
| Reference, one candidate | unique_candidate | None |
| Reference, multiple candidates | multiple_candidates | Ask what the reference denotes |

The status is a policy outcome based on extracted candidates, not an independently verified resolution. A wrong or incomplete candidate list changes the status. Source membership and position checks do not establish candidate compatibility or distinct entity identity. The model must use one mention per distinct entity; Python cannot certify this. Repeated source text uses its first occurrence within the specified fragment. Only preceding antecedents and one reference per message are supported. External conversation, account state, forward references and multi-reference resolution are outside this diagnostic.

```bat
python -m support_ticket_ai.reference_resolution --model qwen2.5:7b --output artifacts/references-7b-dedicated.json
```

The evaluator uses the same observed six pairs and provisional labels from needs_reference_contrasts.json. No fixture labels are supplied to the model. One chat generation per case uses the existing settings and 120-second budget, with no retries, repairs, classifier or grouping stages. Prompt/schema hashes distinguish this changed contract from the previous representation. Existing evaluators and server defaults are unchanged. This tests a change in prompt, schema and derived decision policy together, not prompt wording alone.

The shared diagnostic runner retains failure rows, scores the derived kind and ask presence, and compares unresolved reference quote text where expected. Whole-pair matching requires both valid outputs to have the expected kind; it does not certify candidate completeness or question wording. These are now observed development inputs, not fresh independent evaluation data. Inspect the source, reference, candidates and status together rather than treating a matching kind as full correctness.

Automated tests cover absent references versus missing antecedents, tentative resolution based on candidate counts, exact code-point offsets, rejected invented/future/duplicate/overlapping candidates, one source-only model call per input and use of the new schema through the shared runner. An intentionally incompatible but source-valid candidate remains visible to demonstrate the limit of structural validation. Live improvement remains pending.
