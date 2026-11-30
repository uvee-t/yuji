# Yuji v0.8.9 — Indic speech recognition

## Setup

Copy the previous .env without exposing it, then set:

```env
SARVAM_API_KEY=your_key
SARVAM_STT_MODEL=saaras:v4
SARVAM_STT_LANGUAGE=unknown
YUJI_STT_FALLBACK=false
GROQ_STT_FALLBACK_MODEL=whisper-large-v3
YUJI_DEVICE_LOCATION=false
YUJI_ENABLE_PAYMENT=false
```

Get a key from https://dashboard.sarvam.ai/ . Sarvam is metered; check credits/pricing before use. Groq LLM configuration is unchanged. Existing GROQ_STT_MODEL is no longer used. Optional fallback sends ordinary audio to a second provider on API errors, never on empty speech. Do not enable it unless desired. Private phone/OTP and busy control recognition continue locally using Vosk.

Stop the old service without deleting its volume. Start with the same Compose project name if retaining the profile. `docker compose up --build` launches the app at http://localhost:8008. Device GPS remains disabled. No new browser permissions required apart from microphone access.

## Changes

- Primary STT: Sarvam REST `POST https://api.sarvam.ai/speech-to-text`, multipart mono PCM WAV, `saaras:v4`, `codemix`, automatic language detection. Reusable HTTP client; no unbounded retries. `SARVAM_STT_LANGUAGE=en-IN` or `hi-IN` is an optional fixed-language setting for single-language tests, not onboarding. Default unknown supports language switching. See https://docs.sarvam.ai/api-reference/speech-to-text/transcribe .
- Quiet clips ignored before cloud upload. Empty/unsupported transcripts use existing silent re-listening. Logs include provider, safe error category/HTTP status and successful request timing, not raw audio, secrets, API responses or transcript text.
- Pending shopping delivery slot is resolved before global routing. A location-only reply in any script is interpreted by Groq and resumes the preserved shopping plan; it does not open checkout. A standalone clarification gets one reconsideration to avoid asking about location before creating an executable shopping plan. No product or city runtime rules added.
- `docker compose logs -f yuji 2>&1 | grep -E 'YUJI_STT|YUJI_LOCATION|YUJI_PROGRESS|YUJI_FAILURE'` shows speech and execution diagnostics. `sarvam_http_401`/`403` indicate credentials/access; `429` indicates rate/credit limits; `sarvam_timeout` or `sarvam_network` indicate connectivity problems.

## Verification and limitations

94 local automated tests passed (85 existing and 9 new). Mock HTTP and model responses verify request shape, fallback boundaries, local-private path, quiet capture filtering, and routing. Live API calls, microphone, actual speech accuracy/latency, Docker execution and Blinkit end-to-end not verified. This is utterance-based REST, not streaming recognition; full Hindi/Hinglish TTS, neural noise isolation and complete contextual barge-in remain pending. The previous location-widget verification may still fail with unexpected live website state. Do not bypass verification or retry uncertain cart/payment mutations.
