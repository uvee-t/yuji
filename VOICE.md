# v0.10 voice changes

See [UPDATE-0.10.md](UPDATE-0.10.md). Say pause during a running task, wait for the pause acknowledgement, then speak another request. At an ordinary question, a clear new task can switch directly. Resume explicitly; payment confirmation is never implied by a task change. Private digit and busy controls stay local (English). The new accessible frontend retains streaming Sarvam, Aparna, Groq, automatic listening and localized responses. High contrast and optional haptic settings are device-local.

# v0.9.1 voice streaming

See [UPDATE-0.9.1.md](UPDATE-0.9.1.md) for setup, flags, privacy, diagnostics and live tests. The realtime STT connection is per utterance. TTS uses incremental HTTP PCM playback, not Groq-token-to-TTS streaming. Aparna configuration and localized prompts retained. Historical guidance follows.

# v0.9 voice conversation

See [UPDATE-0.9.md](UPDATE-0.9.md) for current voice setup and live acceptance tests. Ordinary speech uses Sarvam Saaras v4; output uses Aparna Bulbul v4 Flash, pace 1, 24 kHz. Language preference is remembered in SQLite. Say “speak in English”, “Hindi mein baat karo”, “Hinglish mein baat karo” or “switch to auto”. English digits are still required for local private authentication. GPS is disabled. Streaming, advanced speaker isolation and full busy-time task switching are not yet implemented.

# v0.8.11 — Aparna neural voice

See [UPDATE-0.8.11.md](UPDATE-0.8.11.md). Sarvam Bulbul v4 Flash now speaks using `aparna_hi_kyc`, pace `1`, and `24000` Hz. Existing Sarvam key is reused. Browser TTS is a fallback; speech interruption also cancels neural playback. Full language onboarding and streaming synthesis remain pending. The v0.8.10 checkout flow, local private recognition and disabled GPS are unchanged.

# v0.8.10 — Automatic checkout continuation after authentication

See [UPDATE-0.8.10.md](UPDATE-0.8.10.md). An order retains its verified cart checkpoint during authentication. Private incomplete number/code captures retry locally up to three times before submission. After OTP, observe signed-in controls for up to 15 seconds (and one bounded cart reopen if the cart closed); never blindly resend a login or OTP. A pending order resumes through saved address, verified bill and one explicit final approval without a separate spoken proceed command. GPS remains disabled. Sarvam STT and all existing credentials remain unchanged. Live checkout still requires verification.

# v0.8.9 — Saaras v4 speech recognition and pending-location routing

See [UPDATE-0.8.9.md](UPDATE-0.8.9.md). Sarvam API key now required for ordinary voice recognition. Groq stays the reasoning provider; optional Groq STT fallback is off by default. Phone/OTP and busy voice controls remain local Vosk. GPS remains disabled. Current instructions supersede older version notes below.

# v0.8.8 note

Spoken or previously verified Blinkit locality only; no device GPS in this release. See [UPDATE-0.8.8.md](UPDATE-0.8.8.md) for the location checkpoint and diagnostics.

# Yuji v0.8 — voice-first integration

## Start on your laptop

Stop the old CLI test container first (especially if port 6080 is still occupied). Extract the ZIP, copy the previous `.env` into this directory, and keep your Groq, Geoapify, Uber and RailRadar settings.

```sh
cp ../yuji-v0.7/.env .env
# append these new settings (or edit existing entries)
# Edit .env: set SARVAM_API_KEY, SARVAM_STT_MODEL=saaras:v4, YUJI_ENABLE_PAYMENT=false
docker compose up --build
```

Open **http://localhost:8008** in Chrome/Chromium. Click Start Yuji once and grant microphone permission. There are no text entry fields. Automatic listening follows each spoken prompt; press Speak to retry, Finish speaking to end early, Stop task to cancel, or Repeat prompt to replay. Use headphones for best echo rejection. The assistant currently speaks English; English/Hindi/Hinglish/Punjabi input is intended via Saaras v4 code-mixed transcription and Groq routing, and is not yet verified live. Say English digits individually for phone/OTP. Keep OTP/PIN out of normal conversation; only provide the phone/OTP during their explicit private prompts. Never say a UPI PIN.

The noVNC debug display stays at http://localhost:6080/vnc.html?autoconnect=true&resize=scale. It is not part of the ordinary user interface. A fresh Docker project has a fresh profile volume; initialize Blinkit delivery location and saved address using the trusted existing workflow if the first voice search is blocked by an unknown location popup. NoVNC is not authenticated, so keep it on loopback and never expose it publicly. The current app is a single active voice session demo; do not run simultaneous CLI sessions using the same profile.

## Voice test order

1. "Where is train one two nine one nine right now?" — expect live estimate and delay.
2. "Find trains from Phagwara to Delhi tomorrow morning." — expect spoken station options when ambiguous and morning departures only. Say "option one" if correct. Ask "What about the evening?" as a follow-up.
3. "Book me an Uber from Lovely Professional University to Phagwara railway station." — confirm spoken addresses and get the official Uber handoff link. No ride is booked in Yuji.
4. With empty cart and configured location, "Order one litre of Amul Gold Full Cream Milk." Confirm each prompt by voice, authenticate if required and choose a saved address. Dry run stops at the payment page; it does not generate a QR.
5. For a real intended purchase, stop the service, set `YUJI_ENABLE_PAYMENT=true` in `.env`, then `docker compose up --force-recreate`. Review the spoken cart, address and amount. QR generation uses the preceding final order approval; the decoded URI must match the reviewed INR amount and include payee/reference. The user reviews and authorizes inside a trusted UPI app. The original URI is available as an accessible link, not printed in server logs. Say "check payment status" afterwards; visible labels are not independent payment proof. Verify order history. If the browser state is uncertain, stop; do not repeat payment.

## Mobile handoff

The default Docker ports bind only to loopback; a phone cannot reach the laptop by opening `localhost`. Browsers require a secure context (HTTPS or localhost) for the microphone. For testing on your physical phone use an authenticated private HTTPS reverse proxy/VPN, preserve the external Host header, allow WebSocket upgrades, and set `YUJI_ALLOWED_ORIGINS` to the exact HTTPS origin. Do not publish the backend or noVNC unauthenticated to the Internet. The origin check is not user authentication. The application has no production auth or multi-user isolation. Uber/UPI handoff requires activating an accessible link (screen reader or OS voice control may activate it); browsers can block programmatic external-app launches and payment authorization always belongs to the user.

## Design and limitations

- FastAPI/WebSocket event loop, one dedicated workflow thread with thread-affine synchronous Playwright. Chromium stays warm during the connected session after its first use. The persistent profile survives normal Docker restarts. This is deliberately not a full async Playwright rewrite.
- Sarvam Saaras v4 transcribes short utterances after silence; it is not streaming STT. Groq LLM performs structured routing and grocery planning in one request when valid; deterministic filters and provider lookups do the rest. Task context is stored in the local SQLite journal.
- Phone and OTP prompts use Vosk on the Docker server, with an English digit grammar. Model downloads during Docker build (~40 MB). Audio is not saved; normal utterances go to Sarvam for transcription and their text goes to Groq for reasoning; designated secret audio stays local. If explicitly enabled, Groq STT fallback also receives normal audio after a Sarvam API error. Spoken output uses Sarvam neural TTS by default, with browser speech synthesis as a fallback. Spoken addresses and order details may be sent to Sarvam for synthesis. No PIN/card capture.
- API clients and caches persist in the active session; station lookups run concurrently; time filters use IST. Spoken responses summarize results rather than reciting all trains automatically.
- Browser cancellation is cooperative between calls; an action already sent cannot be undone. Quantity adjustment still requires reliably labeled controls; unknown UI states, new address setup, CAPTCHA or unsupported quantity buttons may stop for assisted debugging. No automatic retry of uncertain mutations. Existing CLI remains available.
- No direct Uber booking API or PNR API; official handoff only. No automatic verified order receipt. Full live voice/browser/payment regression remains to be tested.

## CLI fallback

Stop the voice service first (`docker compose down`, without `-v`). Then use the earlier commands with `docker compose run --rm --service-ports yuji python main.py ...`. The old README describes CLI behavior. For tests outside Docker, install requirements and run `python -m unittest discover -s tests -v`.
