# Yuji v0.8.2 — Friendly spoken replies and Blinkit recovery

This is a targeted reliability update on v0.8.1. The previous barge-in, local sensitive digit recognition, railway/Uber adapters and Docker setup remain. Full multilingual neural TTS remains planned for v0.9.

## What's changed
- Deterministic natural-language railway live summaries preserve factual status, delays, next halt, missing information and whether an estimate is live. Times are rendered as spoken 12-hour clock times. No extra LLM request for formatting.
- Developer-oriented ADD, bill and login messages are kept out of speech in the voice flow. CLI diagnostics are retained.
- Verify the selected locality rather than accepting a broad city query. `Change delivery location` allows explicit voice-only correction if no cart/payment is pending.
- Relax known Blinkit search box and query-specific heading selectors. Require unique search input and confirmed query-specific results. Retry read-only search once after reopening Blinkit and verifying the selected area. Never automatically repeat ADD, quantity, OTP or payment mutations.
- Stage-specific error feedback and sanitized Docker diagnostics: `YUJI_FAILURE ref=... stage=... error=... stack=...`. Exception message, request body, page DOM, URL, address, OTP and payment URI are not logged by this handler.
- In the same session, uncertain cart mutations block new additions until an explicit empty cart is verified. `Check my cart` reads recognized cart rows without changing them. `Continue checkout` resumes only after the complete requested list was prepared and after fresh exact cart and locality checks. Partial carts cannot be automatically cleared or resumed yet. Guard state is in memory, not durable across restarts.

## Install
Stop the old Compose project using `docker compose down` (not `-v`), extract this ZIP, copy the existing `.env` to the new directory, set `YUJI_ENABLE_PAYMENT=false`, and run `docker compose up --build`. Open http://localhost:8008. A new Compose project creates its own browser profile, so voice location setup/login may be needed again. Existing OTP and payment safety rules still apply.

## Test
1. Say a live train status request and interrupt verbally if desired.
2. Say `Change delivery location`, then your actual area and city. Confirm the matching locality.
3. Say `Order one litre of Amul Gold milk`. Verify search and cart, with payment disabled.
4. If the workflow fails, run in a separate terminal from this directory:

```sh
docker compose logs --tail=100 yuji | grep YUJI_FAILURE
```

Share only the matching diagnostic line and the user-friendly spoken error; never share `.env`, private addresses, OTPs, screenshots of QR codes or payment links. The old generic exception suppressed the real failing step. Its exact cause cannot be determined from the previous user-facing log alone.

## Validation and limits
39 automated tests passed in the build environment, including simulated read-only retry, no duplicate ADD retry, summary formatting and prior WebSocket tests. No Docker daemon, live Blinkit session, actual API credentials or microphone were available for testing. Search selectors and empty cart messages need live verification. New delivery address creation, full cart recovery, multilingual speech synthesis and neural noise isolation are still future work. Do not claim that the original live failure is solved until a new live run succeeds.
