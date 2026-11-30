# Yuji v0.8.10 — Automatic login-to-payment continuation

Based on the existing v0.8.9 ZIP. No new API keys, no GPS, no new product-specific rules.

## Changes

- Preserve `checkout_pending` and the verified product/size/quantity snapshot in the local task journal. No phone or OTP is stored in these flags.
- Recognize phone, OTP, signed-in Proceed, saved-address and Proceed To Pay states from visible browser controls. Wait for actual post-OTP state instead of assuming the first instant after the OTP modal disappears is the final state.
- Retry incomplete private phone and OTP captures up to three times before any submission. Allow longer pauses during private audio capture. Vosk remains local; Sarvam remains ordinary STT. Do not resend an already submitted code automatically.
- On a pending order, explicit login or resume continues the saved checkout rather than ending at signed-in state. A standalone login with no pending order stays login-only.
- Reverify cart identity and quantity after authentication. If the account merges or changes the cart, stop before payment.
- Select the unique saved address automatically, then verify the displayed final bill and address. Ask once for final approval. If saved addresses are genuinely ambiguous, ask which address. New address creation remains unsupported.
- After final approval, recheck cart, amount and address, then navigate to payment and prepare the original UPI QR/link if payment is enabled. The user must authorize money movement inside their UPI app; no UPI PIN in Yuji.
- A canceled checkout clears the automatic continuation flag; disconnects do not clear that flag. The app never silently executes an interrupted order on startup.

## Install and test

Stop the old Compose service from the old directory. Unzip `yuji-v0.8.10.zip`, copy the existing `.env`, keep `YUJI_DEVICE_LOCATION=false` and `YUJI_ENABLE_PAYMENT=false` during a dry run. Reuse the old Docker Compose project name to retain browser state, and launch `docker compose -p OLD_PROJECT up --build`. Open http://localhost:8008. No additional API keys. If you have an existing v0.8.9 cart, say checkout once to establish the new checkpoint, or test a fresh order after checking that the cart is empty. Do not add duplicate products. For real payment preparation set `YUJI_ENABLE_PAYMENT=true` and recreate using the same Compose project.

Observe logs with `docker compose -p OLD_PROJECT logs -f yuji`. Success markers: `YUJI_PROGRESS stage=login verified=true next=address` and `YUJI_PROGRESS stage=address verified=true next=bill`. A missing marker identifies the transition that requires further live inspection. Do not share private numbers, OTPs, payment links, or addresses in debugging logs.

## Verification and limitations

104 automated tests pass, including 10 additional tests for private capture retry, delayed login, existing OTP, unverified OTP, checkpoint resume, persistence, changed cart safety and one-approval payment preparation. The payment path uses simulated browser controls and QR responses. Real Blinkit, Docker execution and Vosk/Sarvam microphone accuracy have not been tested here. The reported Phagwara location mismatch is outside this targeted change and remains unresolved. The existing fixed four-field OTP selector, saved-address parser and checkout control labels still require live validation. No blind retry of payment or authentication submissions.
