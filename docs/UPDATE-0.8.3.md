# Yuji v0.8.3 — fewer questions, more action

Upgrade from v0.8.2. Preserve Groq, RailRadar, Geoapify, Uber and the Blinkit browser/payment adapter. No additional keys. Voice-only UI; existing English response voice remains (Hindi/Hinglish natural speech onboarding remains future work).

## Conversation policy

- Default to one standard affordable pack when quantity/size is omitted. Preserve explicitly requested flavor, brand, size, quantity, dietary constraints and budget. Groq selects only from returned product IDs; exact product-name matches can be ranked locally. Broaden read-only search terms without changing the requirement. Ask only when a decision matters.
- Correct likely product phonetics using context (blue lace/masala leaves -> Lay's Magic Masala); do not turn ordinary fabric lace into chips without evidence. Retain unfinished shopping item details for follow-up; don't replay completed purchases.
- Reject likely non-speech and unsupported-language detections from Groq verbose transcription metadata. These are heuristics, not speaker isolation. Recognition of genuine mixed-language speech still needs live testing.
- Match exact location/station names; prefer New Delhi for broad Delhi station search with a spoken disclosure, not a search across all Delhi stations. Default railway date to today (IST). Provide first three trains and more on request; no mandatory follow-up question.
- Default Uber pickup to current location, delegated to Uber. Prepare link directly after destination resolution. User verifies pickup, fare and booking inside Uber.
- No repeated 'What can I help you with?' or routine acknowledgement after every turn. First greeting remains. Listen again after completion. Keep spoken cancellation.

## Blinkit

1. Start with actual delivery locality; reuse only verified locality. Strip phrases such as 'deliver it to' before searching. Exact unique matching location can proceed without a separate confirmation.
2. Search and inspect actual product cards. Accept exact matching result heading or changed URL with a recognized matching search parameter; try at most three read-only search variations. No unverified result claims.
3. Select and add item without separate approval for each requested pack. Check actual cart before reporting success. Existing known cart is reconciled before subsequent additions. If unexpected existing items are found, ask whether to keep them. No blind retries of cart changes or payments. Existing same product is not duplicated; this release does not increment existing same-product quantities by follow-up.
4. 'Add ...' leaves the verified cart ready for more requests. 'Order ...' continues checkout; 'continue checkout' resumes. User reviews all items, delivery address and final amount and confirms before payment. External UPI authorization remains mandatory.
5. If uncertain, say 'check my cart'; after verified cart read, user can confirm keeping those items. A changed/unrecognized cart, login or payment screen stops safely. New full address creation by voice is not implemented.

## Run

From old directory: `docker compose down`. Extract new ZIP, copy old `.env`, keep `YUJI_ENABLE_PAYMENT=false`, and run `docker compose up --build`. Open http://localhost:8008. Start Yuji and allow microphone access. New Compose project names normally create a separate profile volume; first-time location/login may be necessary. Do not copy secrets into ZIP or logs.

## Live test

- Say 'Add one packet of blue Lay’s Magic Masala.' For a new profile say 'Mumbai Central' when asked. Expect one pack selected from actual results, then cart verified. No package-size or per-item approval question.
- Say 'check my cart', then 'add one packet of brown bread', then 'continue checkout'. Do not enable real payment until cart, address and final amount are verified.
- Say 'Find trains from Phagwara to Delhi tomorrow morning'; then 'more trains' or 'what about evening'. The broad Delhi default is New Delhi, not all Delhi stations.
- Say 'Get me an Uber to [specific destination]'. Expect current-location pickup handoff and external confirmation.
- Test noise and speech interruptions. No live microphone/Groq/Blinkit/Docker runs were executed for this release. Mock tests are not proof of live success. If it fails, use `docker compose logs --tail=100 yuji | grep YUJI_FAILURE` and share only the redacted diagnostic line. Browser state must match observed selectors.

## Verification

48 automated tests (including existing regression tests); Python compilation, JS syntax and shell syntax checks. Current browser selectors, real audio and service API requests require live verification on the developer's machine. Neural TTS, complete Hindi/Hinglish response generation and neural speaker isolation remain pending.
