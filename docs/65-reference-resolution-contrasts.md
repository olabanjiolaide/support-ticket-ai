# Reference-resolution contrasts

The representation follow-up run returned 12 structurally valid outputs. It preserved cancellation alternatives and both conditional notes. It still missed the standalone phrase that order, and introduced an unnecessary question about refund despite an explicit order identifier. The address alternative quotes included the original Should I wording, making the fixed question awkward. These observations motivate isolating reference resolution rather than immediately adding more prompt rules.

Version 0.43 adds six paired diagnostic groups containing 12 authored messages. Five contrast an unresolved reference with one resolved by an explicit identifier or a unique antecedent. One is a negative control: asking for a refund status is clear intent with or without an order identifier; missing fulfilment details alone do not establish interpretation ambiguity. Expectations assume each input is standalone, with no conversation, account or session state. The labels are provisional, prompt-informed development labels fixed before live outputs.

The unchanged representation v1 prompt, schema, renderer and model settings run once per input. No classifier or grouping calls, additional instructions, repair or retries are introduced. The report records hashes, source messages, expected kinds/quotes, model representations, offsets, rendered questions and failures. Expected labels stay outside model payloads. Prompt identity remains comparable to the v0.42 representation report.

```bat
python -m support_ticket_ai.reference_pilot --model qwen2.5:7b --output artifacts/references-7b-contrasts.json
```

Metrics separately count kind errors, missed reference questions, unexpected reference questions and exact quote-text mismatch. Ask-presence counts alone do not establish a useful question; kind and quote errors may overlap. A pair matches only when both structurally valid outputs match their expected kind. This pair indicator does not certify extracted quotes or wording. Failed outputs remain separate and cannot count as matching pairs. All denominators are explicit.

Inspect whether adding a unique antecedent changes the model from unresolved_target to none, and whether competing order identifiers keep the reference unresolved. Review the refund-status control to avoid encouraging blanket questions whenever an order identifier is absent. The generic fixed question still says item and may need human editing.

No live accuracy claim or website change is made. The new suite targets known failure families and is not an independent benchmark. Its result should determine the next intervention; do not silently change gold labels after seeing outputs. Tests verify fixture structure, source quote alignment, unchanged prompt transport, label exclusion and failure accounting.
