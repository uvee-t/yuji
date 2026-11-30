# v0.8.13 — RailRadar HTTP diagnostics

The reported v0.8.12 stack ended in `railway.py:41:get`, which raises on a non-200 HTTP response. The underlying status was not visible. This update retains a typed status, documented error code, and numeric quota counters when present. It never logs raw response messages or credentials. Unknown provider codes are replaced with UNKNOWN.

* The RailRadar client retries transport errors and HTTP 500/502/503/504 once, with a one-second pause, except DB_SCHEMA_ERROR. All other HTTP failures stop immediately. Higher-level workflow retry wrappers do not retry typed RailRadar errors again.
* The voice server speaks the reason in plain language and offers an official NTES link for most provider failures. It does not invent a live position or report a successful task. The task journal records safe status/code metadata.
* Existing routing, Blinkit, Uber, Saaras STT, Aparna TTS and GPS-disabled defaults are unchanged.

## Run
Stop the previous Compose project, copy its `.env` (do not copy into the distributed ZIP), and use the same project name to retain its profile. Keep payment disabled for testing. Run `docker compose up --build` and request a train update.

Watch `docker compose logs -f yuji 2>&1 | grep -E 'YUJI_RAIL_HTTP|YUJI_ROUTE|YUJI_PROGRESS|YUJI_FAILURE'` (include the same `-p` option if used to start the project).

Example only: `YUJI_RAIL_HTTP status=429 code=TOO_MANY_REQUESTS remaining_min=0 remaining_month=30 attempt=1 retry=False`.

See https://railradar.in/docs/errors and https://railradar.in/docs/live-train-status for the provider contract. A 429 may indicate either minute or monthly limits; counters may be missing. No automatic retry on 429. No automatic guessing of dates on 422.

## Verification
121 Python unit tests and 3 browser-mock voice tests passed in this environment. HTTP tests use mock transport. Live provider credentials, Docker and actual speech were not exercised. This update cannot fix revoked keys, exhausted quotas or missing upstream data.
