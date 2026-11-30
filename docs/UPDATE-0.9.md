# Yuji v0.9 — Natural multilingual conversation

Baseline: v0.8.13, verified by the user in live testing. This release changes the conversation layer, not the browser/payment adapters. Keep the old v0.8.13 archive and profile backup for rollback.

## Run

```bash
unzip yuji-v0.9.zip
cd yuji-v0.9
cp ../yuji-v0.8.13/.env .env
# Optional: set GROQ_ACK_MODEL=openai/gpt-oss-20b in .env (also the new default).
# Preserve GROQ_MODEL, SARVAM_API_KEY, RAILRADAR_API_KEY and other working keys.
docker compose -p YOUR_EXISTING_PROJECT_NAME up --build
```

Use your actual previous Compose project name to reuse the persistent browser and SQLite volume. Do not run two versions against the same volume concurrently. Do not run `down -v`. Open http://localhost:8008 and start a voice session. GPS remains disabled. Keep payment disabled for the first regression test.

## Implemented

- Voice-only onboarding on a fresh/migrated profile: English, Hindi, Hinglish or automatic mode. A user who skips the language question by requesting an actual task gets that task processed normally.
- Explicit preferences persist as `voice_language` in the existing SQLite flags table. Existing task and browser data are not reset. In auto mode the assistant uses Groq's current-turn language decision, with a script-based provisional language and the previous turn as a fallback.
- Say “speak in English”, “Hindi mein baat karo”, “Hinglish mein baat karo”, or “switch to auto”. Explicit settings commands at an ordinary pending prompt change the language and repeat that same prompt; they do not become a locality, option selection or financial approval. Private digit prompts are excluded. More complex standalone settings requests can be interpreted by the validated `language_preference` LLM tool between workflow steps.
- Acknowledgements use a separate configurable Groq model (default GPT-OSS 20B, low reasoning effort) and a 1.5-second wall-clock wait limit, with no API retries. A late answer is ignored; at most one acknowledgement request is outstanding per session. If it fails, a short localized fallback is spoken. Main reasoning continues with the original `GROQ_MODEL`. Acknowledgement is emitted before full routing and audio generation/playback overlaps the following work. No new API key.
- Groq tailors acknowledgements, clarification questions and history answers to the selected language. Frequently used workflow prompts, checkout reviews, status/error messages and railway summaries use deterministic localized rendering; provider facts, exact amounts, product names, delivery addresses and train numbers are not rewritten by a translation model. Some unrecognized or provider-generated text remains in its original language.
- Per-utterance TTS locale is included in WebSocket messages; queued/repeated audio retains its original locale. Aparna, `bulbul:v4-flash`, pace 1 and 24 kHz remain unchanged. Hinglish maps to the Hindi TTS locale. Sarvam STT remains code-mixed and auto-language; private Vosk recognition is still English digit words only.
- Existing pending shopping plans and checkout state are preserved when the user changes language or makes a separate railway request between safe task boundaries. No concurrent mutating workflow, arbitrary mid-browser task switching, or new cart-edit feature has been added.
- Frontend privacy disclosure corrected to mention Sarvam and disabled device GPS. The existing official railway enquiry handoff domain is accepted by the frontend.

## Observe

```bash
docker compose logs -f yuji 2>&1 | grep -E 'YUJI_LANGUAGE|YUJI_ACK|YUJI_STT|YUJI_TTS|YUJI_ROUTE|YUJI_PROGRESS|YUJI_RAIL_HTTP|YUJI_FAILURE'
```

Example (illustrative, not measured):

```text
YUJI_LANGUAGE preference=hinglish
YUJI_ACK status=ok elapsed_ms=420 language=hinglish reason=-
YUJI_ROUTE tool=railway action=live
```

`YUJI_ACK status=fallback` indicates a timeout, empty model response, provider error or reported language mismatch. Check model access/quota if this is persistent. The new default model is documented by Groq: https://console.groq.com/docs/model/openai/gpt-oss-20b and https://console.groq.com/docs/reasoning . Override `GROQ_ACK_MODEL` with another model available to your account if necessary. The configured 1.5-second deadline covers the acknowledgement model wait, not microphone capture, STT, TTS, playback or complete workflow latency.

## Live acceptance tests

1. Start with a profile without a `voice_language` preference. Say “Hinglish mein baat karo”. Yuji should respond in Hinglish. Reconnect and check that onboarding is not repeated.
2. Say “Train number 14617 abhi kahan hai?” Confirm an acknowledgement and a live result or a truthful provider error in the selected mode.
3. Say “Speak in English”. Repeat the same railway request. Say “switch to auto” and test Hindi, English and mixed speech.
4. Test Blinkit with a spoken or saved locality, with `YUJI_ENABLE_PAYMENT=false`. Verify localized location, cart, login, OTP and final bill prompts. Digits must be spoken in English. Confirm quantities, full address and amount match Blinkit exactly.
5. During a non-private checkout confirmation, say “Hindi mein baat karo”. Verify the same bill is repeated without advancing checkout. Then explicitly say no or yes as appropriate. Never speak a UPI PIN.
6. At a safe checkpoint with an unfinished order, ask a railway question, then ask to continue the order. Check that the original plan/cart is not duplicated.

## Automated verification

- 136 Python tests passed (including 15 added conversation tests); 7 pytest subtests also passed.
- 4 browser-mock audio tests passed, including one new per-utterance locale test.
- Python compilation, JavaScript syntax and ZIP integrity checked.
- Live Groq, Sarvam, Docker, Playwright and microphone testing not performed in the build environment. The Groq SDK and Docker executable are not installed there; provider interactions are mocked.

## Remaining releases

- v0.9.1: streaming STT/TTS and measured end-to-end latency.
- v0.9.2: improved noise suppression, foreground speaker isolation and multilingual busy-time control.
- v0.9.3: safe task switching while tools run, explicit pause/resume scheduler and verified quantity/remove operations.
- v0.10: mobile-first accessible UI and screen reader/haptic testing.
- v0.11: live reliability, security and performance.
- v1.0: demo release.
