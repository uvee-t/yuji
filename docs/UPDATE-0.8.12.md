# Yuji v0.8.12 — Railway routing regression

Reported symptom: "Track the train number 14617" was answered with "I don’t have any more saved results for that search." The previous router listed `railway_more` without explicit semantics, and its execution branch returns that message if the saved results list is empty. The transcript does not include a recorded model decision; it matches this branch.

## Changes
- Define fresh lookup/live/schedule versus saved-list pagination in the Groq tool contract.
- Independently reclassify proposed pagination against the current utterance. Reject unverified pagination; use the existing bounded route retry (two total routing attempts). A fresh numeric train reference cannot be routed to pagination.
- Preserve explicitly labeled train identifiers rather than accepting model-invented corrections. Train identifiers are five digits, including possible leading zeroes. Incomplete digit sequences never trigger a speculative lookup.
- Save the pending train-number slot in the existing journal's previous-task flag. A bare number reply resumes the previous live/schedule action, including after restart. A named train continues through the normal LLM router and provider lookup.
- Validate railway action names and add privacy-limited route and railway progress diagnostics.
- No new service keys, product names, train-specific runtime rules or city shortcuts. All non-railway adapters and voice provider configuration remain unchanged.

## Run
From the old directory: `docker compose down` (without `-v`). Extract the v0.8.12 ZIP, copy the previous `.env` into the new directory, and run `docker compose up --build`. Use the same Compose project name with `-p` if retaining the earlier browser profile. Keep `YUJI_ENABLE_PAYMENT=false` for testing. Open http://localhost:8008.

## Acceptance tests
1. Say "Track the train number 146." Expect one request for the full five-digit number or name, no live API request.
2. Say "14617" or "Track train number 14617." Expect a fresh `/v1/trains/14617/live` lookup, not a saved-list response. Actual live status depends on RailRadar.
3. Ask for an unrelated train or a schedule; check that a fresh query is executed.
4. After a train list, say "Tell me more trains." Only then should saved-list pagination be used.
5. Check logs: `docker compose logs -f yuji 2>&1 | grep -E 'YUJI_ROUTE|YUJI_PROGRESS|YUJI_FAILURE'`.

## Verification
116 Python tests (109 previous plus seven new railway-routing tests) and three browser-mock tests passed. Live model decisions, real audio, RailRadar access and Docker execution have not been verified in this environment. Model interpretation can still fail; the pagination guard prevents the reported false continuation for explicitly labeled numeric train requests. No live train location is supplied by the tests.
