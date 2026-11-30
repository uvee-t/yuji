# v0.10 task and accessibility contract

See [UPDATE-0.10.md](UPDATE-0.10.md). Keep a single browser-owner thread. A pause preserves checkpoints; cancellation affects only the active workflow, never automatically rolls back a real cart/payment. Switch tasks semantically only at ordinary prompts; local private/busy voice paths must not send audio to cloud models. All edited quantities need live unique controls, a verified old count, mutation uncertainty before writes, and exact cart reconciliation afterward. Any change invalidates old financial approval. Keep controls accessible, no mandatory typing, device GPS off. No hardcoded products, routes, or prices.

# v0.9.1 streaming contract

See [UPDATE-0.9.1.md](UPDATE-0.9.1.md). Only current-token ordinary speech may stream to Sarvam. Never dispatch partial transcripts. Designated private digit and busy control paths stay local. Keep the existing financial approval and mutation gates. On failed streams, bounded REST fallback and cancellation; no blind provider actions.

# v0.9 conversation contract

[UPDATE-0.9.md](UPDATE-0.9.md) supersedes older voice guidance. Persist only the validated voice preference. Never confuse language changes with order approval or locality answers. Acknowledgements are dynamic, low-effort and bounded to 1.5 seconds; the localized fallback is permitted if the provider fails. Preserve financial and provider facts in deterministic localized prompts; do not translate private digits or allow a language change to approve a payment. Continue using the existing closed tool registry and mutation checks.

# v0.8.13 — RailRadar HTTP diagnostics

See [UPDATE-0.8.13.md](UPDATE-0.8.13.md). Typed provider failures, safe HTTP logs, one bounded transient retry, and plain-language failure feedback.

# v0.8.12 — Railway intent and continuation fix

See [UPDATE-0.8.12.md](UPDATE-0.8.12.md). Fresh railway requests cannot use saved-list pagination without an independent semantic check. Explicit train numbers are preserved, incomplete identifiers are held as a pending slot, and a valid follow-up triggers a fresh RailRadar live lookup. No fixed train IDs or destinations. Sarvam STT, Aparna TTS, GPS-disabled Blinkit and checkout workflows are unchanged.

# v0.8.11 — Aparna neural voice

See [UPDATE-0.8.11.md](UPDATE-0.8.11.md). Sarvam Bulbul v4 Flash now speaks using `aparna_hi_kyc`, pace `1`, and `24000` Hz. Existing Sarvam key is reused. Browser TTS is a fallback; speech interruption also cancels neural playback. Full language onboarding and streaming synthesis remain pending. The v0.8.10 checkout flow, local private recognition and disabled GPS are unchanged.

# v0.8.10 — Automatic checkout continuation after authentication

See [UPDATE-0.8.10.md](UPDATE-0.8.10.md). An order retains its verified cart checkpoint during authentication. Private incomplete number/code captures retry locally up to three times before submission. After OTP, observe signed-in controls for up to 15 seconds (and one bounded cart reopen if the cart closed); never blindly resend a login or OTP. A pending order resumes through saved address, verified bill and one explicit final approval without a separate spoken proceed command. GPS remains disabled. Sarvam STT and all existing credentials remain unchanged. Live checkout still requires verification.

# v0.8.9 — Saaras v4 speech recognition and pending-location routing

See [UPDATE-0.8.9.md](UPDATE-0.8.9.md). Sarvam API key now required for ordinary voice recognition. Groq stays the reasoning provider; optional Groq STT fallback is off by default. Phone/OTP and busy voice controls remain local Vosk. GPS remains disabled. Current instructions supersede older version notes below.

# v0.8.8 note

Spoken or previously verified Blinkit locality only; no device GPS in this release. See [UPDATE-0.8.8.md](UPDATE-0.8.8.md) for the location checkpoint and diagnostics.

# v0.8.7 update

See [UPDATE-0.8.7.md](UPDATE-0.8.7.md) for continuous order context, one-time location handling, fast acknowledgement, and test instructions.

# Yuji v0.8.5 — Generic intelligent agent

## Scope
Voice-driven single-user demo; existing Blinkit browser, RailRadar, Geoapify and official Uber link adapters remain. The model chooses a registered high-level tool and its arguments. It does not execute arbitrary Python, shell, URLs, or Playwright commands. One workflow runs at a time, with multi-item shopping. This is not a general arbitrary-website agent or a fully parallel task scheduler.

## Runtime
1. Accept speech. Private authentication prompts continue to use local Vosk.
2. Generate a short acknowledgement with Groq (1.5-second wall-clock deadline, optional `GROQ_ACK_MODEL`). Failure uses a localized fallback before planning.
3. Retrieve recent and keyword-relevant task history from SQLite; include active context and verified cart state in the model request. Validate the structured route. Retry invalid structured plan once.
4. Dispatch to the registered service workflow. The stage machine records transitions, decisions, bounded recovery and verified results. Dynamic product search alternatives are generated by Groq using the requirement and prior results. The model ranks real product IDs; a second model check assesses the chosen record against the requirements. Actual cart writes are verified by existing deterministic browser code. These two model passes reduce but do not eliminate semantic matching errors.
5. Keep task status distinct: `completed` (information), `cart_verified`, `handoff_prepared`, `payment_pending`, `needs_input`, `incomplete`, `failed`, `cancelled`, `interrupted`, `needs_reconciliation`, `status_checked`, or `user_reported_resolved`. No link implies booking or payment success.

## Registered tools
`shopping`, `cart`, `login`, `checkout`, `location`, `payment_status`, `payment_resolved`, `railway`, `railway_more`, `uber`, `history`, `clarify`. New services require adapters and validation. The CLI remains a diagnostic fallback; this agent is used by the web voice server.

## Recovery limits
- Router: 2 total attempts for invalid JSON/structured decision.
- Product search: 3 total attempts per item (read-only search; reload and location verification before searching again).
- Delivery search: 3 attempts total per call; use model-generated alternate place search phrases before asking when possible. No blind second location click after uncertain verification.
- Railway/Uber entity lookup: 3 total search attempts when no matches are returned; separate read-only railway detail network recovery is limited to 2 attempts. Authentication/quota errors are not blindly retried.
- Cart add / login OTP / payment: no blind mutation replay. Cart/payment uncertainty flags are persisted before writes; reconcile observed live state before continuing. Never auto-resume an interrupted task on startup.
- User may cancel by voice; current local busy-command recognizer is limited. Task execution is serial and cancellation is cooperative.

## Memory
`/profile/yuji-state.sqlite3` (override with `YUJI_STATE_DB`). Tables: `tasks`, `events`, `flags`. A task contains request, status, stage, time, validated plan, optional parent ID; events record decisions and observed results. Flags preserve unfinished shopping and prior railway context, more results, and uncertain cart/payment guards. On reconnect the browser is revalidated; no saved cart is treated as a current receipt. Retrieval is bounded recent/keyword-based, not embeddings. History answers are generated from saved evidence and distinguished from fresh information. No private OTP or phone prompt audio/replies are stored, nor raw payment URLs. Ordinary spoken requests can still contain personal information and are processed by Groq; local redaction is best-effort, not encryption or a guarantee of removal. Do not speak payment PINs. This is a single-user local demo; do not expose it publicly or share the profile database. To clear history, stop the service and remove the SQLite file from the profile only after resolving any uncertain payment/cart state; doing so removes safety flags as well. Prefer retaining the profile for this demo.

## Known limitations
No live website, microphone, Docker or Groq API execution was performed in the build environment. Tests use mocked model/tool responses. Voice output uses browser TTS; complete language onboarding, neural TTS, true streaming and advanced speaker isolation remain pending. New delivery address creation, duplicate-product increment/removal and direct Uber/railway ticket booking are not completed. External UPI and Uber authorization require the external app. Contextual redirection during an active operation is not a general concurrent-task mechanism. Recovery is bounded per step, not arbitrary web exploration.
