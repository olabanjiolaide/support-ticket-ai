# Review queue, report input and browser CI fixes — v0.45.1

## Defects corrected

- A saved needs draft could disappear from the review queue after its category was confirmed. The request now remains in that queue, and in the overview pending-review count, until its needs draft is explicitly reviewed and saved. Category and needs review are counted once per request. Finishing only the needs review still leaves an unconfirmed category pending. Category-reviewed/open counts retain their existing meaning.
- The report auditor accepted duplicate JSON keys, which different readers can interpret differently. It now rejects duplicate keys at every level and non-standard NaN/Infinity constants. Deeply nested input and numeric overflow produce a bounded command-line error rather than a traceback. Reading is bounded to 10 MiB, including if the file grows after its initial size check.
- Saved evidence comparison now preserves JSON types: boolean offsets cannot pass as integer offsets.
- The v0.45 GitHub package/browser job failed during browser installation because `ubuntu-latest` had moved to Ubuntu 26.04, unsupported by the pinned Playwright release. That job now uses Ubuntu 24.04. Tests are retained; the job must actually run them before browser validation can be claimed.

The repaired CI job then exposed a stale diagnostics browser assertion that still required version 0.25.0. That check now compares the page against the installed package version, retaining version validation across releases.

The handoff browser check additionally asserts queue membership and overview counts before and after explicit needs review. It accepts an optional existing Chromium executable for local checks.

## Verification and remaining work

The Python suite ran 352 tests: 351 passed, one skipped for optional Torch. All 13 JavaScript tests passed. The new API regressions cover category confirmation, starting work, clarification, repeat confirmation and explicit needs-review save. Audit regressions cover ambiguous JSON, deep nesting, overflow, non-finite constants, malformed roots, invalid encoding and boolean evidence offsets.

The local browser check was attempted but this environment has neither the Playwright-managed browser nor a working system Chromium binary. Browser completion must be checked in the repaired CI job; no local browser pass is claimed.

| Pending item | Evidence needed to close it |
|---|---|
| Dedicated resolver failures | A new live diagnostic run with the pinned model digest; retain every failure and identify its validation rule |
| Resolver semantic quality | Correct antecedents, complete compatible candidates and reviewed question wording; source alignment alone is insufficient |
| Independent evaluation | Freeze a candidate, then evaluate fresh cases not used for prompt design |
| Windows environment | Confirm the updated package and model run in the user's Windows/Conda environment |
| Public hosting | Separate deployment assessment; the current local prototype is not approved for public handling of customer data |

The latest supplied dedicated resolver report remains six valid responses out of twelve, including a wrong decision among valid responses. These repairs change workflow correctness and validation reliability, not that recorded model performance. See the [readiness guide](67-reliability-audit-and-readiness.md) for the audit and diagnostic-run commands.
