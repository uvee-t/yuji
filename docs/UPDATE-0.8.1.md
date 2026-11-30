# Yuji 0.8.1 — hands-free interruption and delivery-location-first patch

This is a focused patch to the tested v0.8 source, not the full planned v0.9 multilingual neural-voice release. No new API credentials or dependencies. Keep payment disabled for the first run.

## Start

1. Stop the old Compose service (`docker compose down` inside the old project; do not add `-v` unless you intend to delete its local browser profile).
2. Extract this ZIP and enter the `yuji-v0.8.1` directory. Copy your existing `.env` there; never share it. Ensure `YUJI_ENABLE_PAYMENT=false`.
3. Run `docker compose up --build`. Open http://localhost:8008, activate Start Yuji, and approve microphone access. A new directory normally creates a new Compose profile volume. That is useful for testing the initial location flow.

## First test: location before shopping

Say “Order one litre of Amul Gold milk.” Yuji asks where to deliver before product lookup. Speak a locality and city, or a six-digit Indian postal PIN. You can also include the delivery locality in the initial request. Yuji fills Blinkit's own location search, reads actual visible matches (up to five), and accepts a spoken option or a confirmation. It checks that the selected locality appears in the store header before proceeding. It never selects the first of multiple matches automatically. The verified locality is reused during the same voice session when the header still matches. A closed store or unverified location stops the workflow. This uses real Blinkit UI controls; no unofficial API, spoofed coordinates, or manual Chromium location typing.

Initial delivery locality is distinct from the precise door/flat address. Existing saved-address checkout still works through the previous flow; voice creation of a brand-new full delivery address is not included. The new location selectors were informed by public Blinkit pages and a publicly documented UI class; the live autocomplete and header are not verified in this environment. If a location is not recognized, send the spoken error and a redacted screenshot or accessibility snapshot for developer diagnosis only. The user should never be expected to operate Chromium.

## Second test: voice interruption

Say “Tell me the schedule of train 12919.” While Yuji is speaking, say “Stop” or “Cancel”. You do not need to press Stop. Playback is cut on sustained foreground speech; the recorded utterance is then recognized. When a normal prompt is pending, casual Hindi/Hinglish cancel or repeat phrases are also recognized if correctly transcribed (e.g. “bhai ruk zara”, “phir se bolo”). During background work without a pending prompt, a separate local Vosk English control channel recognizes stop/cancel/repeat; it does not send control audio to Groq. Say “repeat” to hear a prompt or the last spoken message again. Stop is cooperative: an in-flight browser/API action may finish; previously executed actions are not undone. Say a new request after Yuji returns to the main prompt. Arbitrary mid-task replanning and true pause/resume are not implemented yet.

## Third test: background noise

Browser-requested acoustic echo cancellation, noise suppression, automatic gain control; high-pass/low-pass filtering; adaptive noise floor; longer sustained-energy gate during assistant playback; 480 ms pre-roll to preserve speech onset; automatic end-of-speech detection. Test with a quiet room, fan noise, then moderate background conversations. These are browser-dependent audio processing and energy-based VAD, not guaranteed speaker identification, noise removal or a neural separation model. Always-on capture exists only within the started session. Use End voice session or close the tab to release the microphone. No raw audio is stored. Normal voice requests are sent to Groq, local controls and designated phone/OTP audio remain local to Yuji's server.

## Validation

- 30 automated unit / simulated WebSocket tests pass, including previous 25 tests, four new locality/phrase tests and one busy voice-cancellation test.
- Python syntax compilation and Node JavaScript syntax check pass.
- Not tested here: real microphone, real acoustic conditions, local Vosk model inference, live Blinkit, Docker image build/runtime. Browser permissions and external UPI/Uber authorization remain platform-controlled.

## Next planned work

- Voice-only language onboarding and persistent English/Hindi/Hinglish preference, language-aware replies and natural neural TTS (Sarvam or verified equivalent), low-latency streaming.
- Multilingual offline interruption recognition during active work, neural VAD/noise suppression and foreground-speaker evaluation, context-preserving interruption and pause/resume.
- Ask only when necessary: safe defaults and context, a combined cart review, no repetitive questions; explicit approval for financial actions.
- Voice-only new address creation (house/flat, landmark, recipient name etc.) based on actual live Blinkit UI; current-location permission flow when appropriate.
- No typing or manual Chromium interaction in any end-user demo journey. Existing debugging tools stay developer-only.
