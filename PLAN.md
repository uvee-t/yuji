# v0.10 — Combined contextual multitasking and accessible frontend

- [x] v0.9.3 service context and cooperative pause/resume; ordinary-prompt task switching.
- [x] Verified single-item cart edits and append to pending shopping.
- [x] v0.10 mobile-first controls, keyboard/status semantics, high contrast and optional haptics.
- [x] Regression tests and Chromium static UI smoke.
- [ ] Live service, audio, cart edits and assistive technology acceptance tests.
- [ ] Deferred v0.9.2 advanced speaker isolation.
- [ ] v0.11 reliability/security/performance, v1.0 demo.

See [UPDATE-0.10.md](UPDATE-0.10.md).

# v0.9.1 — Streaming voice

- [x] Realtime Sarvam STT with final-only routing and bounded fallback.
- [x] Streaming Bulbul PCM playback with barge-in cancellation.
- [x] Regression tests for prompt privacy, cancellation and language changes.
- [ ] Live audio latency and quality measurements; Docker/service regression.
- [ ] v0.9.2 foreground speaker isolation and advanced noise suppression.

See [UPDATE-0.9.1.md](UPDATE-0.9.1.md).

# v0.9 — natural multilingual conversational intelligence

See [UPDATE-0.9.md](UPDATE-0.9.md).

- [x] Persistent English/Hindi/Hinglish/automatic voice settings and onboarding.
- [x] Dynamic task-aware acknowledgement, language selection and localized fallback.
- [x] Fact-preserving multilingual workflow output and per-utterance TTS locale.
- [x] Regression tests for retained pending orders and language changes during checkout.
- [ ] Live multilingual microphone/website acceptance test.
- [x] v0.9.1 streaming STT/TTS implementation; live latency measurement remains pending.
- [ ] v0.9.2 foreground speaker isolation and multilingual interruption.
- [x] v0.9.3 cooperative task switching and verified single-line cart edits; live tests pending.
- [x] v0.10 accessible frontend implementation; live assistive-technology tests pending.
- [ ] v0.11 reliability; v1.0 demo.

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

# Yuji implementation plan — v0.8.5

- [x] Remove product/city-specific runtime rules.
- [x] Groq structured tool registry and dynamic search alternatives.
- [x] Model acknowledgement before planning, candidate ranking and separate constraint check.
- [x] Local SQLite tasks, events, prior context and mutation uncertainty guards.
- [x] Bounded recovery and safe handoff states.
- [x] Mock-based regression tests.
- [ ] Live Blinkit, Groq, microphone, and Docker validation.
- [ ] Voice-only language onboarding, fully multilingual response generation, and streaming neural TTS.
- [ ] More advanced noise suppression and contextual voice interruptions.
- [ ] New address creation and verified cart quantity editing/removal.
- [ ] Complete multi-task scheduler and per-user authentication if scope expands.

## v0.8.6 update
Device geolocation, shared location resolution, one final order review, and private login without redundant confirmations implemented; live testing and new full address creation remain pending.
