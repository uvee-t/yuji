# v0.8.11 — Aparna neural voice

Spoken output now uses Sarvam Bulbul v4 Flash by default, with the exact requested persona `aparna_hi_kyc`, pace `1`, and sample rate `24000` Hz. Existing Saaras recognition, Groq planning, local Vosk private input, GPS-disabled location flow and automatic post-OTP checkout from v0.8.10 are unchanged.

## Setup

Stop the previous Compose project (do not delete its volume). Copy its `.env` privately and reuse the same Compose project name if preserving the browser profile and task database. The new defaults apply even when the copied `.env` contains no TTS settings. Existing `SARVAM_API_KEY` is reused; no new key is required.

```env
YUJI_TTS_PROVIDER=sarvam
SARVAM_TTS_SPEAKER=aparna_hi_kyc
SARVAM_TTS_MODEL=bulbul:v4-flash
SARVAM_TTS_PACE=1
SARVAM_TTS_SAMPLE_RATE=24000
```

Run `docker compose up --build` and open http://localhost:8008. Keep the existing project name flag on all Compose commands if you are using one. Keep payments disabled for voice testing.

## Playback

The browser queues assistant messages and sends short text chunks to the same-origin `/speech` endpoint while the workflow worker continues. The backend uses a pooled HTTP client to call Sarvam's documented REST `/text-to-speech` endpoint, decodes and validates the returned WAV, and returns it without caching. Language is derived from the current agent language and Devanagari text. The requested persona is used for both English and Hindi output; full multilingual response generation and language onboarding are separate pending features.

When the microphone detects an interruption, the existing barge-in handler stops playback, aborts the browser request and invalidates late audio results. A request already sent upstream may still finish and be billed. If synthesis fails or times out, the browser's speech synthesis reads the current chunk instead. To disable neural TTS entirely, set `YUJI_TTS_PROVIDER=browser`. Text chunking is not streaming synthesis. Voice quality and latency need live evaluation.

## Privacy and security

The API key remains on the server; `/speech` requires an active session and an allowed same-origin request. This is a local demo, not production authentication. Assistant output, including any spoken delivery address and bill, is sent to Sarvam for synthesis. Private phone and OTP captures remain on the local recognizer and are not spoken back by the TTS path. Never speak payment PINs. No TTS audio is written to disk, and logs omit message text and credentials.

## Diagnostics

```sh
docker compose logs -f yuji 2>&1 | grep -E 'YUJI_TTS|YUJI_STT|YUJI_PROGRESS|YUJI_FAILURE'
```

`YUJI_TTS provider=sarvam status=ok elapsed_ms=...` means the audio request succeeded. `status=error reason=...` indicates synthesis failed and the browser may fall back. Open browser developer console to see the fallback marker.

## Verification

109 Python tests pass (104 inherited + 5 TTS tests). Three Node browser-mock tests pass for neural playback, cancellation/late response and fallback/language selection. Python/JS syntax checked. No live Sarvam calls, physical audio, Docker execution or live Blinkit checkout tested in this environment.
