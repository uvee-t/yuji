# Yuji v0.9.1 — Streaming voice

The v0.9 functional and multilingual baseline is retained. No new credentials or GPS. The update changes the audio transport, not the product, checkout, railway or Uber tools.

## Run

From the previous version, `docker compose down` (no `-v`). Extract this release, copy the previous `.env`, and set:

```env
YUJI_STREAM_STT=true
YUJI_STREAM_TTS=true
SARVAM_STT_MODEL=saaras:v4
SARVAM_STT_LANGUAGE=unknown
YUJI_TTS_PROVIDER=sarvam
SARVAM_TTS_MODEL=bulbul:v4-flash
SARVAM_TTS_SPEAKER=aparna_hi_kyc
SARVAM_TTS_PACE=1
SARVAM_TTS_SAMPLE_RATE=24000
YUJI_DEVICE_LOCATION=false
YUJI_ENABLE_PAYMENT=false
```

`docker compose up --build` and open http://localhost:8008. Use the same Compose project name as before to retain the browser and SQLite profile. Keep existing keys. Do not upload `.env` or private logs. Allow microphone access; use localhost or an authenticated private HTTPS deployment. If using a reverse proxy, disable response buffering for `/speech/stream` and permit WebSockets for `/voice`.

## Implementation

- Client VAD captures an ordinary utterance, sends `stream_start` with the current prompt token, then binary `pcm:` frames carrying that token and mono 16 kHz signed little-endian PCM. It retains a full WAV in memory until end-of-turn, to support the existing REST fallback. The browser uses 650 ms ordinary silence detection, 1.8 s for private digits, and the existing short control threshold. It does not send audio to Sarvam while idle. Pre-roll and existing microphone filtering are retained. The frontend still uses ScriptProcessorNode; AudioWorklet migration is not part of this release.
- Server `StreamingTurn` opens a Sarvam realtime WebSocket per ordinary utterance; manual endpointing, `fast` partials, `codemix` finals, `language_code=auto` when the existing setting is `unknown`. Audio is forwarded during speech. It sends `speech_end` when the final browser WAV arrives. Partial transcripts are never dispatched to the agent or persisted. Only a final for the current utterance is accepted. The provider connection has bounded open, close, utterance and finalization timeouts. If streaming fails, one existing REST recognition attempt uses the buffered full WAV (same Sarvam provider; optional Groq fallback is controlled separately by the existing flag). Empty finals are not a reason to upload twice. Provider usage may increase if both streaming and REST requests are billed. Set `YUJI_STREAM_STT=false` to bypass streaming completely.
- Server gates audio on the current prompt token and privacy flag; designated phone/OTP captures and busy stop/cancel voice controls stay local Vosk. An unsolicited secret spoken in an ordinary prompt is not protected by the private-digit path: never speak credentials unless asked by the designated private prompt; never speak a UPI PIN. No device GPS. Audio and partial transcripts are not written to disk by this transport. Existing task memory rules are unchanged.
- `/speech/stream` proxies Sarvam's HTTP streaming endpoint with `linear16` PCM. Aparna remains `aparna_hi_kyc`, model `bulbul:v4-flash`, pace 1, 24 kHz. Since the workflow already has complete response sentences, HTTP streaming is simpler than a persistent TTS WebSocket and starts playback before the full response finishes. The browser reassembles odd byte boundaries, buffers ~100 ms blocks and schedules them in Web Audio; reads are throttled when the playback queue is ahead. Interruption aborts fetch and stops all scheduled nodes; generation checks reject late audio. If the stream fails, browser speech fallback replays the text rather than silently truncating an important prompt. Set `YUJI_STREAM_TTS=false` to use the previous complete WAV neural TTS path. TTS still sends assistant output (including order facts as needed) to Sarvam, never private digit captures.
- LLM routing, acknowledgement model, task context, all service integrations, and final payment approval remain unchanged. No speculative tool calls from partial speech. Groq token streaming, provider connection pooling, full duplex task switching and primary-speaker isolation are not implemented. Busy speech control remains local cancellation/repeat as before.

## Diagnostics

```sh
docker compose logs -f yuji 2>&1 | grep -E 'YUJI_STT_STREAM|YUJI_TTS_STREAM|YUJI_STT|YUJI_TTS|YUJI_ACK|YUJI_ROUTE|YUJI_PROGRESS|YUJI_FAILURE'
```

`YUJI_STT_STREAM status=ok elapsed_ms=... audio_ms=... final_ms=...` reports total turn connection time, streamed audio duration, and time from sending speech_end to final result/connection close. `YUJI_TTS_STREAM status=first_audio elapsed_ms=...` measures first upstream audio chunk; `status=ok` measures entire upstream stream including backpressure. These are backend measurements, not microphone-to-ear latency. `status=fallback` indicates the same-provider REST path was used. Browser devtools logs are supplementary. No raw audio, key or transcript in the new logs.

## Acceptance tests

1. Start Yuji and choose Hinglish. Say a complete railway tracking request, then verify live data and a single routing event.
2. Say a longer request; ordinary STT starts during speech. Compare `final_ms` with previous REST `YUJI_STT elapsed_ms` (not identical metrics).
3. Ask for a longer response; listen for playback starting before synthesis is complete and no gaps or metallic audio. Say stop while Yuji speaks; no old queued speech should resume.
4. Order a product on Blinkit, use the saved/spoken location, and confirm private phone/OTP are recognized locally. Verify automatic post-login checkout and one final confirmation. Keep payment disabled during regression testing.
5. Change language during a prompt; it must repeat the same prompt without interpreting the language change as approval.
6. Temporarily set each streaming flag false, restart with `docker compose up --force-recreate`, and compare the v0.9 path. Avoid repeatedly trying if API quota is exhausted.

## Test status

`python -m pytest -q`: 145 passed, 7 subtests passed. `node --test tests/test_tts_browser.cjs`: 8 passed. Python/JS syntax and archive validation performed. Tests use mocks for the Sarvam wire protocols, browser playback, existing workflow providers, and local WebSocket clients. No live Sarvam credentials, Docker daemon, microphone, browser, or website execution was available here. Real streaming API eligibility, network latency, audio quality, barge-in thresholds and live end-to-end flow still require acceptance tests. Keep the working v0.9 ZIP for rollback.

Official protocol references:
- https://docs.sarvam.ai/api-reference/speech-to-text/transcribe/realtime/ws
- https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-streaming
- https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/streaming-api/http-stream
