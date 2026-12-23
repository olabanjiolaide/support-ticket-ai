# Store support knowledge and handoff

## Check knowledge before launch

Version 0.54 adds an offline check for the collection you plan to configure. Without `--knowledge-base`, it checks the packaged demonstration collection.

```bat
python -m support_ticket_ai.knowledge_check --knowledge-base data/store_support_knowledge.example.json --output artifacts/knowledge-check.json
```

The report lists eligible articles and exclusion reasons (not approved, missing review date, future review or expired), eligible counts per topic, topics with no eligible articles, and eligible articles expiring within 30 days. Use `--expires-within 7` to change the warning window, or `--as-of 2026-12-23` for a reproducible date. Content remains eligible on its expiry date, matching the live retriever. A topic without eligible articles is a coverage gap to review, not a claim that every organization must support every topic.

Exit status 0 means at least one article is eligible. Status 1 means none are eligible. Status 2 means invalid input or a report write failure. Partial exclusions and expiry warnings remain visible in a successful report. Report saving creates folders and protects the input file. Reports include article IDs, versions, collection hash and scope but exclude passages, example questions and reviewer names. Choose non-sensitive IDs and keep organization-specific reports private.

Eligibility does not establish answer correctness, policy completeness or organizational authorization. Run the labeled-question evaluation and review its results before using the collection. The check does not modify the knowledge file, start a model or change the running server's loaded collection.

This release turns the first guided chat into a source-backed store-support workflow. A selected issue provides context for supported follow-up questions. The application returns the complete matching passage; it does not generate new policy claims. Unknown, ambiguous or conflicting matches ask for clarification or human help.

## Customer workflow

Start from **Save request and start chat**, or open an existing saved request. Choose an issue, type a question or select a suggested follow-up. An expired recovery-link question now receives specific guidance. Read the expandable source before following it.

Use **This helped** to record a customer-reported outcome, or **Still need help** to keep that issue open. **Add another issue of this type** creates a separate issue, including another payment or delivery problem. Select an issue in **Your issues** to switch the conversation context. Up to twelve issues can be tracked separately. These outcomes never substitute for a human category review or formally resolve the request.

**Request human help** returns the saved request to the review queue. **Download handoff packet** exports a faithful JSON snapshot of the original message, issues, outcomes, transcript and cited sources. It does not summarize or infer a resolution, and it does not notify an external team. The download contains customer text and should be kept private.

Normal conversation turns stop at 120 messages; a final handoff remains possible, adding at most two messages. Repeated handoff clicks are rejected while idempotent retries of the original send remain safe. Existing transcripts and send keys remain compatible; no database schema upgrade is needed beyond schema 5 from v0.49.

## Update and launch

If upgrading from v0.48 or earlier, first back up the requests SQLite database: the schema-5 migration introduced in v0.49 will run on startup. Older application versions require restoring that backup to roll back.

Stop the running server, update the checkout and restart with your existing model and request-database paths:

```bat
conda activate base
cd C:\Users\User\support-ticket-ai
git pull --ff-only
conda activate support-ticket-ai
python -m pip install --no-deps -e .
python -m support_ticket_ai.serve --model-dir artifacts/demo-v1/model --requests-db artifacts/requests.sqlite3
```

Open the URL printed by the server. The built-in demonstration guidance works without Ollama or a loaded category model. Source matching is conservative lexical retrieval with selected-issue context; it is not an independently evaluated general conversation model. Long, indirect, multilingual or unsupported questions may need human review.

## Supply reviewed knowledge

The optional JSON collection can be configured with `--knowledge-base PATH` or `SUPPORT_TICKET_KNOWLEDGE_BASE`. It is loaded at startup; restart the server after editing it. Invalid configuration disables guidance rather than silently falling back to demonstration answers. The transcript, issue switching, outcome feedback, export and human handoff remain available.

The packaged example is available in the checkout at `data/store_support_knowledge.example.json`. It has `scope: demonstration` and remains clearly labelled as an example. To try it:

```bat
python -m support_ticket_ai.serve --model-dir artifacts/demo-v1/model --requests-db artifacts/requests.sqlite3 --knowledge-base data/store_support_knowledge.example.json
```

For an actual organization, create a separate local file, set `scope` to `organization`, name the collection and provide your approved passages. Do not put private store knowledge in a public repository. No actual store policies or deadlines were provided in this session, so none are claimed as approved business rules.

Each article requires `id`, `topic`, `title`, integer `version`, `text`, and a list of representative `questions`. The supported topics are `account`, `payment`, `delivery`, `refund`, `subscription`, `other`. Approval uses `approved`, `approved_by`, `reviewed_on` and optional `expires_on` in ISO date format. These are trusted local-operator metadata, not authenticated proof of organizational approval. Record the actual reviewer and increment versions when changing content.

Only approved articles with a current review date and unexpired content are eligible. Duplicate IDs, invalid dates, unknown fields, duplicate JSON keys and oversized files are rejected. Collections are limited to 100 articles and 512 KiB; individual passages to 1,800 characters. Existing historical replies keep their original source text, version and hash even when the current collection changes or expires.

When multiple articles cover a topic, topic selection displays suggested questions instead of choosing a policy arbitrarily. Question retrieval requires sufficient token overlap. Close competing matches with different answers are withheld. This catches ambiguous matching; it is not a general detector of contradictory policies. An operator still needs to review the collection for semantic conflicts, conditions, exceptions and completeness.

## Verification and boundaries

Tests cover contextual retrieval, unsupported questions, source conflicts, approvals, expiry, future review dates, malformed knowledge, same-category issue outcomes, immutable snapshots, full handoff exports, configuration failures and handoff at the message limit. Browser checks exercise the expired-link follow-up, independent issues, downloaded packet and existing retry/persistence/responsive flows. The local Python suite ran 379 tests: 378 passed and one optional Torch test was skipped; all thirteen JavaScript tests passed.

This remains a local single-user prototype. It does not access live orders, authenticate customers, issue refunds or cancel subscriptions. Next integrations require a real support domain, approved policies, authenticated record access, an evaluation collection and explicit authorization for business actions.


## Evaluate a collection before using it

Version 0.51 adds a command that runs labeled questions through the live chat retriever.

```bat
python -m support_ticket_ai.evaluate_support --as-of 2026-12-19
```

The bundled demonstration suite checks guidance sources, follow-up context, ambiguous topics and unsupported requests. The report records the collection and case hashes, the effective review date, and error counts. Exit status 1 indicates a mismatch. Exit status 2 indicates invalid input. A report excludes question text and answer passages.

For a store collection, use `--knowledge-base PATH --cases PATH`. The case file contains a `cases` array. Each case needs an `id`, `question` and `expected_outcome`. Supply `active_topic` for follow-up questions and `expected_source` for guidance cases. The other outcomes are `needs_source`, `choose_issue` and `conflicting_sources`. Use non-sensitive case IDs and keep store-specific files local. The bundled case file is at `data/store_support_evaluation.json`.

The demonstration previously matched “I was not charged twice” to duplicate-charge guidance. With negation preserved, it now withholds that passage. The suite moved from 14 of 15 to 15 of 15 expected results. Matching also checks all close candidates for different passages. These authored checks cover specific failure modes. Estimating performance on real customer questions requires a separate, representative labeled set.

## Compare a proposed knowledge update

Version 0.52 compares a proposed collection with an earlier collection using the
same questions and review date.

```bat
python -m support_ticket_ai.evaluate_support --knowledge-base proposed.json --baseline-knowledge-base current.json --cases cases.json --as-of 2026-12-21 --output artifacts/comparison.json
```

Review `fixed_case_ids` and `regressed_case_ids` together. The total can stay
the same when one question improves and another regresses. The exit status
continues to reflect whether every proposed result matches its expected result.
For cases tied to a specific policy revision, add `expected_source_version`.
A different version counts as a source error even when the article ID matches.

Guidance coverage is the share of cases that received guidance. Precision is
the share of returned answers that matched the expected source and version
when specified. Recall measures how many cases expected to receive guidance
got the right source. Undefined precision or recall appears as JSON `null`.
The report includes source versions and hashes so reviewers can identify the
passage revision behind each result. Use a representative labeled set for
store-specific decisions.

## Issue outcomes and report files in v0.53

Switching back to an existing topic preserves its recorded outcome and selects the saved issue. When several saved issues share that topic and none is currently selected, choose the specific entry under **Your issues**. The application will ask you to choose instead of picking one arbitrarily. An unsupported question about a different topic leaves the current issue's outcome unchanged. **This helped** can still record feedback on previously offered guidance if the knowledge configuration later becomes unavailable.

To save an evaluation report directly on Windows:

```bat
python -m support_ticket_ai.evaluate_support --as-of 2026-12-22 --output artifacts/support-evaluation.json
```

The command creates missing output folders and writes UTF-8 JSON. A failed write preserves any previous report, and the output cannot overwrite the knowledge, baseline or case file. A report is also saved when case mismatches produce exit status 1, so inspect its counts and results. Without `--output`, JSON continues to print to the terminal. This option applies to `evaluate_support`; existing reference-resolution and audit commands retain their own output options.
