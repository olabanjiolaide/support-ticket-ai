# Guided support chat — v0.49

Support Ticket AI can now work through a saved request in a conversation. New request has a **Save request and start chat** button. This explicitly saves the original message, preserves any existing unreviewed needs draft, and opens the chat without requiring a prediction model. Existing saved requests also show the conversation panel.

Choose an issue to confirm what needs help. Account access, payment, delivery, refund, subscription and other issues have demonstration guidance. Several issues can be tracked separately. Each guidance response retains its complete source passage, guide version and content hash. Source details are expandable in the interface. The guides are application-owned examples, not policies approved by a real support organization.

Free-text messages are saved verbatim for a reviewer. Replies to those details direct the customer to topic guidance or human help; this release does not claim to interpret arbitrary follow-ups or generate tailored answers. Topic suggestions are simple unconfirmed hints. No experimental needs extractor controls the conversation.

**This helped** records a customer-reported outcome for the selected issue. It does not confirm a category, close a request or complete a human-reviewed need. **Request human help** atomically saves the conversation, appends a handoff history event and returns the request to the review queue with human category review pending. No external support team is notified. Reload the saved request to see its updated status and history; keep any unsaved review notes first.

## Run locally

Stop the existing server before updating. Back up the existing requests SQLite database before the first run of this version. Schema 5 adds conversation and send-key tables; all previous request data remains in the same database. Older application versions cannot open schema 5, so a rollback requires restoring the pre-upgrade backup.

```bat
conda activate base
cd C:\Users\User\support-ticket-ai
git pull --ff-only
conda activate support-ticket-ai
python -m pip install --no-deps -e .
python -m support_ticket_ai.serve --model-dir artifacts/demo-v1/model --requests-db artifacts/requests.sqlite3
```

Use your existing model/database paths if different, especially the existing database path to retain saved requests. Open the local URL printed by the server, then enter a message and choose **Save request and start chat**. The server remains local and single-user. This is not an authenticated public customer portal.

## Integrity and limits

- Opening a conversation does not write a new transcript. Sending text or choosing an action saves explicitly.
- Send keys prevent duplicate turns after lost responses. Conversation revisions reject stale concurrent edits. Reload conversation keeps the unsent message in the current page.
- Parent resolution makes chat read-only; reopen the request to continue. Original customer message and prediction remain immutable.
- Handoff changes the parent request and transcript in one database transaction, including rollback on storage failure.
- Each message is limited to 2,000 characters; each conversation to 120 messages. Old messages are preserved at the limit. Private conversation responses use no-store caching.
- Text is rendered as text, including HTML-like customer content. Guide citations are saved snapshots so later guide changes do not rewrite the transcript.

Backend tests cover source snapshots, separate outcomes, explicit persistence, idempotency, concurrent edits, handoff, rollback, migration, unavailable storage and resolved requests. The browser check covers source display, reloads, lost-response retry, safe text rendering, handoff and widths 1440, 768, 390 and 320.

## Next integration work

Select a real support domain and approve its policies and knowledge collection. Then add grounded conversational retrieval, evaluation of follow-up questions, and read-only business record connectors. Account changes, refunds and cancellations require separate authenticated integrations and explicit authorization. The demonstration cannot check live transactions or execute those operations.
