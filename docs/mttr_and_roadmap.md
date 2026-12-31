# MTTR Protocol & Roadmap

This guide separates **what is live and verified today** from **proposed operating targets** and **planned offline experiments**. No production MTTR or hybrid-model accuracy improvement is claimed here.

## 1. Live & Verified Today (`v0.54`)

- **Baseline serving:** TF-IDF + scikit-learn 11-category classifier with mandatory human review (`support-ticket-serve`, `support-ticket-predict`, `support-ticket-demo`).
- **Input validation:** Strict Pydantic v2 request/response contracts with explicit `null` abstention when suggestions are withheld.
- **Local contact/PII masking:** Opt-in `SUPPORT_TICKET_REDACT_PII=1` masks email and phone patterns in JSON write payloads up to 256 KiB before request processing (synthetic data only; keys, URLs, names, and existing records remain out of scope).
- **Uncertain-request gating:** Selected English phrase rules withhold category suggestions for potential new issues, distress, or sarcasm pending human review.
- **Bilingual EN–FR evaluation & containerization:** Local Docker serving and matched English–French HTTP benchmark probes measuring latency, throughput, memory, and paired routing consistency (see [74-container.md](74-container.md)).
- **Knowledge & handoff checks:** Versioned support-knowledge checks (`python -m support_ticket_ai.knowledge_check`), evaluation (`python -m support_ticket_ai.evaluate_support`), and separate SQLite human-review persistence.

## 2. Measuring MTTR Honestly (`< 15 min` Target Protocol)

The **`< 15 min` Mean Time to Resolution (MTTR)** figure is a **proposed target for a timed routine-queue triage exercise**, not an achieved or measured production result.

When human-review timestamp logs are collected, measure and report:

1. **Clock definition:** `created_at` to final `resolved_at`, including any reopenings.
2. **Queue scope:** Predefined routine queue only; report escalated and complex multi-intent tickets separately.
3. **Required companion metrics (never mean alone):**
   - `unresolved_count` (tickets still open at measurement cutoff)
   - `median` and `p95` time to resolution
   - `escalation_rate` (share routed out of the routine queue)
   - `override_rate` (share where reviewer changed the suggested category)
4. **Disclosure:** State sample size, reviewer count, synthetic vs. live origin, and exact observation window.

## 3. Longer-Term Roadmap (Offline Experiments)

- **Customer-disjoint evaluation split:** Freeze splits with unseen product codes, mixed intents, cold-start phrasing, distress, and sarcasm probes.
- **Hybrid transformer comparison:** Compare the word TF-IDF baseline, a frozen sentence transformer, and a hybrid model on identical splits and abstention rules; tune thresholds on validation data only.
- **ONNX export & dynamic INT8 quantization:** Verify tokenization, logits, and review decisions before quantization; report CPU p50/p95 latency, resident memory, coverage, macro-F1, and incorrect accepted predictions per slice.
- **Promotion gate:** Retain the current baseline whenever quantization drops a required review/abstention decision or exceeds validation tolerance.
