# Yuji v0.8.4 — checkout routing, shopping context and locality verification

This is a targeted repair of the reported v0.8.3 logs, not the multilingual TTS release.

## Changes

- `Login`, `To login`, `Proceed to login`, `Checkout`, `Check out`, and context-dependent phrases like `Please check out with lace` route to cart actions rather than grocery planning. Checkout opens and verifies the actual cart; a new or changed cart requires review. A pending payment blocks checkout. An existing verified cart does not trigger another product search.
- The narrow simple Lay's fast path recognizes the reported lace/leaves errors in pack requests, defaults to one pack, retains explicit counts and maps blue Lay's to Magic Masala. Actual product records must contain the brand and Magic Masala flavour before selection. No Sizzling Hot substitution. Complex requests still use Groq; this guard is not a universal product-constraint parser.
- Preserve the original shopping plan while setting a delivery area, including a later retry after a failed location verification. Explicit cancellation clears pending location work. Ambiguous cart mutations are still not retried blindly.
- Parse PIN phrases; reject four/eight digit PINs without sending them to Blinkit. Never guess missing digits. Recognize `Go with option 1`. Re-ask invalid choices rather than aborting immediately. Equivalent duplicate locality labels can be collapsed; the selected locality must still be verified in the actual header. The verification now compares the primary location name instead of requiring every state/country token and prefers the address widget.
- Remove the ASR vocabulary prompt that appeared verbatim in the user's transcript; reject known prompt artefacts and long exact echoes of recent assistant speech. This does not guarantee accurate transcription or foreground-speaker isolation.
- Dry-run stops before payment-method navigation, after final cart/address/bill review. OTP recognition remains local. The user authorizes payment in their trusted UPI app only.

## Run with Docker

In the old working directory, run `docker compose config --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["name"])'` and record the project name. Stop it using `docker compose down` (NOT `down -v`). Extract the new zip. Copy your old .env into the new directory, retaining credentials and setting `YUJI_ENABLE_PAYMENT=false`. Run `docker compose -p <old-project-name> up --build` with the actual project name in place of the placeholder to reuse the existing named profile volume. Do not run two processes using that profile. Alternatively use the default new project for an isolated empty test profile. Do not copy or share the browser profile or .env.

Open http://localhost:8008. No new API keys.

## Live acceptance test

1. Say `Add one packet of blue Lay's`. On a fresh profile, answer the delivery question with `Mumbai Central, Mumbai` or your actual serviceable area. No package-size question. If Magic Masala is not offered, expect a clear not-found message; no replacement added.
2. Say `Check my cart`. Verify exact product and quantity. **If an old Sizzling Hot packet is present, do not approve checkout for it.** This release does not yet implement voice removal for unlabeled quantity controls. Use a clean test profile if needed; developer-only manual cart correction is not an end-user solution.
3. Say `Login`. If already signed in, no OTP request should occur. If login is required, speak the phone number and code privately; never share OTPs or UPI PINs in logs.
4. Say `Checkout`. It should read actual items and bill, not request a new shopping list. Keep payment disabled for initial validation.
5. Test `Find trains from Phagwara to Delhi tomorrow` and `Get me an Uber to Phagwara railway station` to verify previous integrations.

For failures, run `docker compose -p <old-project-name> logs --tail=100 yuji | grep YUJI_FAILURE` (omit `-p` if using default project). Share only the sanitized failure line. No DOM dumps, credentials, OTPs, address or payment links.

## Verification and limitations

56 automated tests passed (48 previous cases, including one updated expectation for recovering live carts without an in-memory plan; 8 new regression tests). Python compilation and JavaScript syntax checks passed. Tests use simulated services and mocked browser calls. Live Blinkit, microphone, Groq calls, Docker build, and actual login/checkout were not tested here. Exact cause of the live location-widget mismatch remains unconfirmed; the patch targets the visible verification logic. The older wrong-flavour cart is not altered automatically. New full-address creation, voice-only removal of products where controls are unlabeled, neural TTS, robust speaker isolation and language onboarding remain unfinished.
