# Yuji v0.10 — Contextual voice and accessible frontend

Start with [UPDATE-0.10.md](UPDATE-0.10.md). Combined v0.9.3/v0.10 release: safe task switching and resume, verified single-line cart editing, mobile-first voice controls. v0.9.2 speaker isolation is deferred. Existing streaming providers and Docker configuration are retained. The latest notes supersede historical release notes below.

# Yuji v0.9.1 — Streaming voice

Start with [UPDATE-0.9.1.md](UPDATE-0.9.1.md). Sarvam realtime STT and HTTP streaming PCM playback are enabled by default; independent environment flags restore the v0.9 REST paths. Existing service integrations and configuration remain unchanged. Live acceptance tests pending. Historical release notes follow.

# Yuji v0.9 — multilingual voice conversation

Start here: [UPDATE-0.9.md](UPDATE-0.9.md). The v0.8.13 service adapters are preserved. Voice-only language onboarding, persistent preferences, task-aware Groq acknowledgement (GPT-OSS 20B default), localized prompts and per-utterance TTS locale are added. Existing `.env` and Compose profile can be reused. Newest instructions supersede historical notes below.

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

# v0.8.8 — Spoken locality checkpoint (no GPS)

See [UPDATE-0.8.8.md](UPDATE-0.8.8.md) for the location verification fix and live diagnostics. Device GPS is disabled by Docker Compose and the web client does not request it. This supersedes earlier GPS instructions.

# v0.8.7 update

See [UPDATE-0.8.7.md](UPDATE-0.8.7.md) for continuous order context, one-time location handling, fast acknowledgement, and test instructions.

# Yuji v0.8.5 — Generic intelligent agent

See [AGENT.md](AGENT.md) for the current tool registry, task state machine, recovery limits, local memory and security boundaries. Product-specific runtime shortcuts in v0.8.4 have been removed. Groq generates acknowledgements, routes requests, resolves candidates, plans search alternatives and checks product choices. All provider actions retain explicit verification.

## Run
Reuse the existing `.env` and old Docker Compose project name to retain the browser profile. Keep `YUJI_ENABLE_PAYMENT=false` during testing. `docker compose -p YOUR_OLD_PROJECT_NAME up --build` then open http://localhost:8008. `GROQ_ACK_MODEL` is optional and defaults to `openai/gpt-oss-20b` in v0.9. `YUJI_STATE_DB=/profile/yuji-state.sqlite3` is the default. No additional credentials required. Test with unrelated grocery products, follow-up searches, login/checkout and a history question after reconnect. Run `python -m unittest discover -s tests -q` after installing requirements.

**Verification:** 60 automated tests passed in the local environment, including mock-model and mock-provider tests, Python compilation and JavaScript syntax. Live provider/voice/Docker testing pending.

## Earlier setup and CLI notes (v0.8.4 reference, superseded by AGENT.md where different)

# Yuji v0.8

**New voice-first application:** see [VOICE.md](VOICE.md) for setup, microphone testing, payment safety and limitations. `docker compose up --build` now launches the voice server at http://localhost:8008. The CLI instructions below are retained for debugging.

# Yuji v0.5 — Blinkit guided checkout and UPI link experiment

Based on v0.4.1, with existing commands retained. This release is a focused increment, not a complete multi-item shopping agent. Uber and railway routes still launch websites only.

## Docker

Copy `.env.example` to `.env` or copy your previous `.env` privately. Set GROQ_API_KEY and GROQ_MODEL to your existing working values.

```sh
docker compose build
docker compose run --rm --service-ports yuji python main.py --persistent --site blinkit --query 'Amul milk' --dry-run
```

Open http://localhost:6080/vnc.html?autoconnect=true&resize=scale. Set your actual delivery location manually if needed. Keep noVNC localhost-only. `--persistent` saves the private browser profile in a named Docker volume across sessions in this Compose project. Do not share the volume, run concurrent instances with the same profile, or use a shared account. A site may expire its login. To erase the profile after stopping the test container, run `docker compose down -v` in this project only (deletes its volumes). Without `--persistent`, sessions are temporary.

## Guided shopping

```sh
docker compose run --rm --service-ports yuji python main.py --persistent --goal 'Order one litre of Amul Gold Full Cream Milk from Blinkit' --shop --dry-run
```

The guided workflow searches, recommends one product, asks approval to add one pack, opens the cart, requests private phone/OTP when required, asks for a saved address, and attempts payment navigation. It stops on unknown states or user cancellation. Verify the cart manually, particularly when reusing a persistent session. Do not rerun the guided flow on an existing cart without reviewing it. It does not support multiple products or quantities automatically. If a modal or location form blocks progress, handle it in noVNC and continue with the manual commands; do not blindly retry mutations.

## Manual commands

`inspect`, `search Amul milk`, `products`, `choose 6` (use current ID), `add`, `cart`, `login`, `otp`, `bill`, `proceed`, `addresses`, `address 2`, `payment`, `frames`, `cash`, `confirm`, `upi`, `link`, `status`, `pause`, `quit`, `shop <goal>`.

## UPI direct-link experiment

Dry-run (default) does not generate a QR or extract a payment link. For a genuinely intended purchase, use `--enable-payment` instead of `--dry-run`, review cart, final exact amount and address, then run `upi`. Once the original QR is displayed fully in noVNC, run `link` in the same session. The decoder captures the current rendered viewport in memory and looks for one QR. It supports only a standard `upi://pay` URI containing a payee identity, fixed matching INR amount and transaction reference. It rejects other payloads, duplicate parameters and amount mismatches. This is intentionally conservative: a valid gateway QR may still be unsupported. Merchant identity and expiry are not independently verified; review them in the trusted UPI app. The original URI is shown only on explicit SHOW confirmation. It is private transaction data; do not share terminal logs or links. The URI is never reconstructed, transmitted to Groq, or automatically opened. A mobile frontend handoff is not implemented yet. Do not initiate payment again if the outcome is unknown. Use `status` and actual order history to verify outcome. No automatic authorization or automatic order confirmation.

## Tests

`python -m unittest discover -s tests` — parser and URI validation tests. Docker and live checkout need local verification.

## v0.5.1: multi-item guided shopping

Use `docker compose run --rm --service-ports yuji python main.py --persistent --goal "Order 2 packets of Amul Gold Full Cream Milk 1 litre and one packet of brown bread from Blinkit" --shop --dry-run`.
Start with an empty cart. Approve the extracted pack counts and each product. Ambiguous sizes or quantities stop for clarification. Existing cart contents are not removed automatically. `verify` parses the observed cart layout and prints quantities. The workflow stops if items do not match, including after address changes. The parser assumes a single shipment and the observed quantity glyph layout; other layouts require manual review.

`quantity N` adjusts the currently selected product only when explicit accessible increase/decrease controls exist; `quantity 0` is removal. The actual Blinkit controls previously observed were unlabeled, so manual adjustment in noVNC may be necessary. No positional guessing or blind retry is performed. After manual adjustment use `verify` to review. `watch 60` polls known payment labels for up to 60 seconds (maximum 180); this is not a payment receipt or proof of order ID. Verify in order history. No automatic payment retry.

`[timing]` output measures local wall-clock durations for plan, search, selection, add, cart and bill tool calls; other operations are not instrumented yet. Browser stays open during the CLI session, and `--persistent` retains the profile across launches. This is not yet an always-running server or async backend. Compose uses a project-scoped profile volume; changing project directory may create a new profile and require login again. Never share profiles, payment links or OTPs. All previous payment confirmation and dry-run guards remain.

Validation in build environment: three new pure-Python cart tests, Python compilation, shell syntax and archive integrity. Groq package and Docker are unavailable here, so full previous tests and live browser integration are not verified in this release.

## v0.6: Uber official universal links

Copy the previous .env and add `UBER_CLIENT_ID` (public identifier from the Uber dashboard) and `GEOAPIFY_API_KEY` (free developer key from https://myprojects.geoapify.com/). No Uber client secret, token, agreement or privileged scope is used by this implementation. Without Geoapify, the CLI asks for verified coordinates manually. Geocoding sends entered addresses to Geoapify and is restricted to India. Natural-language goals are sent to Groq as before.

```sh
docker compose build
docker compose run --rm yuji python main.py --site uber --pickup current --destination 'Phagwara railway station, Punjab, India'
docker compose run --rm yuji python main.py --goal 'Book an Uber from Lovely Professional University, Punjab to Phagwara railway station'
```

Select a geocoding result, confirm the trip and open the printed HTTPS URL on a physical phone. Current pickup is intentionally omitted from the URL so Uber handles pickup; verify both locations in Uber. Uber displays actual fares, availability and booking confirmation. Yuji never requests a ride directly. Links may contain private addresses; do not publish them. No Chromium page is launched for the Uber flow. The existing Docker entrypoint still starts its display infrastructure. Blinkit commands remain unchanged; a new Compose project may create a new profile volume.

Official reference: https://developer.uber.com/docs/riders/ride-requests/tutorials/deep-links/introduction

## v0.7 Railway enquiries
Add `RAILRADAR_API_KEY` to your existing `.env`. Use `docker compose run --rm -e HEADLESS=true yuji python main.py` followed by:

- `--site railway --rail-action between --origin Phagwara --destination Delhi --date tomorrow`
- `--site railway --rail-action schedule --train 12919`
- `--site railway --rail-action live --train 12919`
- `--site railway --rail-action board --station Phagwara --hours 4`
- `--goal "Find trains from Phagwara to Delhi tomorrow"`
- `--site railway --rail-action pnr` (official website handoff only)

Station matches require numeric confirmation. RailRadar is independent, not IRCTC. API docs: https://railradar.in/docs. PNR availability is inconsistent across provider pages; no PNR API call is implemented. No seat booking. Live estimates may be unavailable or inaccurate. Free quota is limited; lookup cache is per process, no background polling. Mock transport tests verify routes and auth, not live access. HEADLESS=true skips virtual display startup. Keep API keys private.

## v0.8.2
See [UPDATE-0.8.2.md](UPDATE-0.8.2.md) for friendly voice output, Blinkit recovery, debugging and test instructions.

## v0.8.3
See [UPDATE-0.8.3.md](UPDATE-0.8.3.md) for the current voice autonomy policy, installation, known limitations and live tests.

## v0.8.4 (current)
See [UPDATE-0.8.4.md](UPDATE-0.8.4.md) for current voice checkout, location repairs, test instructions, and safe profile reuse. Earlier CLI sections are historical developer-only guidance.

## v0.8.6: Device location and streamlined checkout
See [UPDATE-0.8.6.md](UPDATE-0.8.6.md) for setup, privacy, limitations and tests.
