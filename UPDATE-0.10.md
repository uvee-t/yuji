# Yuji v0.10 — Contextual workflows + accessible interface

Combined release of the v0.9.3 and v0.10 milestones, based on the v0.9.1 streaming release. v0.9.2 neural speaker isolation is deliberately skipped. No new API keys, services, or dependencies. Existing Groq, Sarvam, RailRadar, Geoapify, Uber, Playwright, SQLite and Docker settings remain usable. GPS stays disabled.

## Contextual workflow

- One browser-owner thread, cooperative task switching; no simultaneous cart mutations or purchases. During a non-private spoken question, the assistant classifies a new task or cart-change request independently from the answer. It pauses the existing call stack and routes the new request. Exact yes/no approvals and choice numbers remain deterministic. A failed semantic classification falls back to normal prompt handling.
- During active browser/API work, say **pause** (local English control recognition), then give another request after the pause acknowledgement. Stop/cancel is distinct. Cancellation does not remove items already added, undo a payment, or discard unrelated service contexts. A pending private phone/OTP prompt accepts digits and local pause/cancel, not cloud task switching. Cooperative pause takes effect at a safe checkpoint, not necessarily immediately if a browser or provider call is in progress.
- The journal preserves pending shopping plans, verified checkout items, separate railway and Uber context, paused read-only/handoff requests, and a request paused before planning. Try “continue my order”, “resume my train search”, “resume my ride request”, or “continue the last request”. Reuse is explicit; old completed handoffs are not replayed. Only one active task and one pending plan per service are supported. Some unresolved slots or addresses may need to be asked again, especially after reconnect; explicit pickup information redacted from the journal cannot silently become current location.
- Add another product to the pending order without replacing unresolved items. A new unrelated shopping goal does not overwrite a saved plan. For the same product use a quantity-change command rather than an add command. An ambiguous edit requires clarification. The implementation supports one existing cart line edit at a time; no bulk edit or automatic substitutions.
- Example: “Order one litre of milk”; while asked for delivery locality say “Track train 14617 instead”; after tracking say “Continue my order.” At checkout say “Add a packet of chips to the same order,” or “Change the milk to two packs.” Actual prices and availability come from providers.

## Cart and payment safety

Cart edit uses live cart records, a validated LLM selection and independent semantic verification, then an exact named product/size search and labeled quantity controls. Verify the current count before any click, set the uncertain-mutation flag before writing, and verify all cart lines afterward (or an explicit empty-cart state). Stop if the live page differs or controls are missing; no blind retry. Block edits while payment or an uncertain mutation is pending. If checkout was pending, obtain a fresh final approval covering the new cart, amount and address; a task switch is not approval. UPI authorization remains in the trusted app. Actual selector compatibility for new edit paths is pending live testing.

## Accessible frontend

- Mobile-first layout, no required text input, 48px-minimum controls (main mic larger), semantic headings, keyboard skip link and visible focus, screen-reader-friendly names, polite status, explicit microphone state, reduced-motion and forced-colors support, high contrast toggle, optional device vibration, transcript clear control and secure handoff links.
- High contrast and vibration preferences are saved locally on the device; transcript is not stored by the frontend. The server retains the existing redacted journal. Private phone/OTP digits are not displayed or sent to the new classifier. Spoken assistant output is still Sarvam; screen-reader announcements may coexist with neural playback.
- Start once (browser microphone permission/user gesture required). Speak normally; optionally use Speak, Pause, Repeat, Cancel, End. Haptic feedback requires browser/device support, and may be unavailable on iOS. External payment/Uber/PNR handoffs still require activation in the trusted service. No native mobile app or complete WCAG conformance claim.

## Run

Stop the old version with `docker compose down` (do not remove volumes). Extract this archive, enter `yuji-v0.10`, and copy your previous `.env`. Keep `YUJI_STREAM_STT=true`, `YUJI_STREAM_TTS=true`, `YUJI_DEVICE_LOCATION=false`. Start with `YUJI_ENABLE_PAYMENT=false` for regression testing; only enable payment preparation after verifying the actual cart and confirmation behavior. Run `docker compose up --build`; open http://localhost:8008. To retain login/journal use the same Compose project name as before (e.g. `docker compose -p YOUR_PREVIOUS_PROJECT up --build`). Mobile microphone access requires a trusted HTTPS origin; see VOICE.md. Do not expose this local demo publicly.

## Verification

Executed 163 Python tests (plus 7 subtests), 8 Node browser-mock tests, and a real headless Chromium static UI smoke test: named controls, keyboard focus, toggles, no overflow at 320/360/390/768/1440 px, no JS errors. `python -m pytest -q`, `node --test tests/test_tts_browser.cjs`, and optional `python tests/ui_smoke.py` (requires Chromium). Docker, live providers, live Blinkit cart edits and actual screen-reader/haptic devices were not tested in this environment. Test with TalkBack and VoiceOver before claiming accessibility compliance. Advanced speaker isolation, arbitrary parallel workflows, true direct task switching during busy/private captures, new full-address creation, and complete language localization remain pending.

## Live acceptance sequence

1. Test a saved-location grocery request and private authentication in dry run.
2. At a location or confirmation prompt, ask for a live train status; ensure original shopping request remains paused. Resume shopping, verify final amount.
3. While browser work is underway say pause; wait for acknowledgement; issue another task; then resume.
4. Add a new product to the same order; change the count of an existing item; remove an existing item. Verify no duplicate cart mutations and re-confirm the bill.
5. Test with actual TalkBack/VoiceOver, keyboard only, narrow phone screen, optional vibration, interrupted speech, and external handoffs.
