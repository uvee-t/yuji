# Yuji

Voice-first web assistance for blind and visually impaired users.

Yuji translates natural spoken requests into verified actions across everyday online services. It combines multilingual speech recognition, LLM-driven task planning, browser automation and persistent task context to reduce the need to navigate complex websites manually.

The application is designed around a hands-free conversational workflow: the user specifies a goal, Yuji executes the necessary steps, and the user provides input only when information, authentication or explicit authorization is required.

## Contents

- [Capabilities](#capabilities)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Usage](#usage)
- [Development and testing](#development-and-testing)
- [Operations](#operations)
- [Security and privacy](#security-and-privacy)
- [Deployment considerations](#deployment-considerations)
- [Known limitations](#known-limitations)

## Capabilities

| Domain | Supported operations | Execution boundary |
| --- | --- | --- |
| Groceries | Product discovery, product selection, cart additions, individual quantity changes, item removal, authentication, saved-address selection and checkout | Live Blinkit website through Playwright; final payment authorization remains with the user |
| Railways | Station and train lookup, route search, schedules, live running status and station departure information | Read-only RailRadar API; PNR enquiries are handed off to the official railway website |
| Ride-hailing | Pickup and destination resolution, geocoding and ride handoff | Geoapify and official Uber deep links; fare selection, booking and payment take place in Uber |
| Conversation | English, Hindi and Hinglish, language preferences, follow-up requests, pause and resume, task switching | Groq reasoning with persistent task checkpoints and bounded execution |
| Accessibility | Automatic listening, neural speech, voice interruption, accessible controls, high contrast and optional haptic feedback | Responsive browser interface; no mandatory text entry |

## Architecture

Yuji separates probabilistic language understanding from deterministic execution. The LLM interprets requests and selects supported tools; it does not directly control the browser or authorize financial transactions. Provider adapters validate inputs, execute actions and verify resulting state.

```mermaid
flowchart TD
    U[User] <-->|Voice and accessible controls| W[Web client]
    W <-->|WebSocket events and audio| S[FastAPI server]
    S --> STT[Sarvam speech recognition]
    S --> V[Vosk local private recognition]
    STT --> A[Conversation and workflow agent]
    V --> A
    A <-->|Structured decisions| G[Groq LLM]
    A <-->|Task checkpoints| DB[(SQLite journal)]
    A --> B[Playwright browser worker]
    A --> R[RailRadar client]
    A --> H[Geoapify and Uber adapter]
    B --> BL[Blinkit]
    B --> P[UPI payment handoff]
    A --> S
    S <-->|Speech synthesis| TTS[Sarvam TTS]
    S -->|Streaming audio| W
```

### Execution model

1. The browser captures speech and streams ordinary audio to the backend. Designated private authentication and busy-time control captures use local recognition.
2. Finalized transcripts enter the conversation layer. A lightweight acknowledgement model provides early spoken feedback while the main agent processes the request.
3. The agent resolves intent, required parameters and pending task context before selecting a service adapter.
4. A single workflow thread owns Playwright and executes browser operations sequentially. Read-only provider requests use their respective API clients.
5. Verified results and task checkpoints are recorded in SQLite. Responses are rendered in the preferred language and synthesized as audio.
6. Cart mutations and payment preparation are gated by state verification. Ambiguous or uncertain operations stop instead of being blindly retried.

Only one active voice session and one pending workflow per service are supported. Task switching is cooperative rather than concurrent browser execution.

### Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | HTML, CSS, JavaScript, Web Audio API, WebSocket |
| Backend | Python, FastAPI, Uvicorn, HTTPX |
| Language intelligence | Groq |
| Speech recognition | Sarvam Saaras, Vosk for private digit and local control recognition |
| Speech synthesis | Sarvam Bulbul Flash, Aparna speaker, streaming PCM audio |
| Browser automation | Playwright, Chromium |
| Browser inspection | Xvfb, Openbox, x11vnc, noVNC |
| Railway information | RailRadar |
| Geocoding | Geoapify |
| Ride handoff | Uber universal links |
| Persistence | SQLite and persistent Chromium profile |
| Deployment | Docker, Docker Compose |

### Repository structure

```text
.
├── compose.yaml              # Service, ports, environment and persistent volume
├── Dockerfile                # Python, Chromium and local speech model image
├── docker-entrypoint.sh      # Virtual display and browser inspection services
├── .env.example              # Environment configuration template
├── requirements.txt          # Python dependencies
├── server.py                 # HTTP endpoints and voice WebSocket lifecycle
├── main.py                   # Developer CLI
├── web/
│   ├── index.html            # Accessible voice interface
│   ├── app.js                # Audio capture, playback and session controls
│   └── style.css             # Responsive layout and accessibility styles
├── yuji/
│   ├── agent.py              # LLM planning and interpretation
│   ├── intelligence.py       # Structured decisions and acknowledgements
│   ├── voice_agent.py        # Tool routing
│   ├── voice_flow.py         # Stateful workflow execution
│   ├── contextual.py         # Task switching and continuation
│   ├── conversation.py       # Language and conversation rendering
│   ├── speech.py             # Speech recognition and local private captures
│   ├── streaming.py          # Realtime speech recognition transport
│   ├── tts.py                # Neural speech synthesis
│   ├── voice_io.py           # Prompt and voice session abstractions
│   ├── blinkit.py            # Product discovery and cart operations
│   ├── location.py           # Delivery locality resolution
│   ├── checkout.py           # Authentication and checkout interaction
│   ├── payment.py            # Bill, address and payment handling
│   ├── railway.py            # RailRadar client
│   ├── uber.py               # Geocoding and ride links
│   └── state.py              # Persistent task journal
└── tests/                    # Python, JavaScript and Chromium smoke tests
```

## Prerequisites

- Docker Engine or Docker Desktop with the `docker compose` command available.
- Internet access for dependency installation and external service requests.
- A microphone and a modern browser with Web Audio and microphone permission support. Chrome or Chromium is recommended for initial testing.
- Active Groq and Sarvam credentials for the conversational voice workflow.
- RailRadar, Geoapify and Uber application credentials for their respective integrations.

The Docker image installs Python dependencies, Chromium, display utilities and the local Vosk speech model. A host Python installation is not required for normal Docker operation.

## Getting started

Run all commands from the repository root. The examples use a POSIX shell.

### 1. Configure credentials

```bash
cp .env.example .env
```

Edit `.env` and populate the required credentials. Obtain keys through the respective provider dashboards:

| Provider | Configuration | Purpose |
| --- | --- | --- |
| [Groq](https://console.groq.com/) | `GROQ_API_KEY`, `GROQ_MODEL` | Intent routing, planning and structured decisions |
| [Sarvam AI](https://dashboard.sarvam.ai/) | `SARVAM_API_KEY` | Ordinary speech recognition and neural speech synthesis |
| [RailRadar](https://railradar.in/) | `RAILRADAR_API_KEY` | Railway data |
| [Geoapify](https://myprojects.geoapify.com/) | `GEOAPIFY_API_KEY` | Address geocoding for rides |
| [Uber Developers](https://developer.uber.com/) | `UBER_CLIENT_ID` | Public application identifier for ride handoff |

Select an available Groq model that supports the structured JSON responses required by the agent. Do not use an Uber client secret in place of the application client ID.

Keep `YUJI_ENABLE_PAYMENT=false` for initial testing.

### 2. Build and start

```bash
docker compose up --build -d
```

Check service status and startup logs:

```bash
docker compose ps
docker compose logs -f yuji
```

### 3. Verify service availability

```bash
curl -fsS http://localhost:8008/health
```

Expected response:

```json
{"ok":true}
```

The health endpoint confirms that the HTTP server is responding. It does not verify external provider credentials, browser readiness or end-to-end service availability.

### 4. Open the application

| Interface | URL |
| --- | --- |
| Voice application | <http://localhost:8008> |
| Health endpoint | <http://localhost:8008/health> |
| Browser inspection (developer only) | <http://localhost:6080/vnc.html?autoconnect=true&resize=scale> |

Select **Start Yuji**, grant microphone access and speak naturally. Choose a preferred language when prompted, or issue a task directly.

The noVNC display is a diagnostic interface, not part of the normal user workflow. Chromium is initialized when browser automation is needed, so a blank desktop before a shopping request does not necessarily indicate a failure.

## Configuration

Configuration is loaded from `.env` by Docker Compose and the Python application. The following values describe the standard local configuration.

### Core settings

| Variable | Default / example | Description |
| --- | --- | --- |
| `GROQ_API_KEY` | Required | Server-side Groq credential |
| `GROQ_MODEL` | Required | Main reasoning model identifier |
| `GROQ_ACK_MODEL` | `openai/gpt-oss-20b` | Low-latency acknowledgement model |
| `SARVAM_API_KEY` | Required | Server-side speech provider credential |
| `RAILRADAR_API_KEY` | Required for rail | RailRadar credential |
| `GEOAPIFY_API_KEY` | Required for ride geocoding | Geoapify credential |
| `UBER_CLIENT_ID` | Required for rides | Public Uber application identifier |
| `YUJI_ENABLE_PAYMENT` | `false` | Allow verified UPI payment preparation after explicit approval |
| `YUJI_ALLOWED_ORIGINS` | Empty | Comma-separated exact additional origins for private HTTPS access |

### Speech settings

```dotenv
SARVAM_STT_MODEL=saaras:v4
SARVAM_STT_LANGUAGE=unknown
YUJI_STREAM_STT=true
YUJI_STT_FALLBACK=false
GROQ_STT_FALLBACK_MODEL=whisper-large-v3

YUJI_TTS_PROVIDER=sarvam
SARVAM_TTS_MODEL=bulbul:v4-flash
SARVAM_TTS_SPEAKER=aparna_hi_kyc
SARVAM_TTS_PACE=1
SARVAM_TTS_SAMPLE_RATE=24000
YUJI_STREAM_TTS=true
```

Streaming STT operates per utterance, and TTS plays incremental PCM audio. Disabling either streaming flag restores its non-streaming transport. Failed realtime recognition can fall back to Sarvam REST recognition. The separate `YUJI_STT_FALLBACK` flag enables optional Groq recognition on eligible ordinary-audio provider failures; leave it disabled unless that additional data transfer is acceptable. Private phone and OTP captures remain local.

### Runtime and storage settings

| Variable | Default | Description |
| --- | --- | --- |
| `HEADLESS` | `false` | Run Chromium with a virtual graphical display |
| `SCREEN_WIDTH` | `1280` | Virtual display width |
| `SCREEN_HEIGHT` | `800` | Virtual display height |
| `YUJI_PROFILE_DIR` | `/profile` in Compose | Persistent Chromium profile |
| `YUJI_STATE_DB` | `/profile/yuji-state.sqlite3` | SQLite task journal |
| `YUJI_DEVICE_LOCATION` | `false` | Device location capture; disabled in the standard deployment |

`compose.yaml` explicitly sets `HEADLESS=false`, `YUJI_DEVICE_LOCATION=false` and `YUJI_PROFILE_DIR=/profile`. Those service-level values take precedence over `.env`. Keep device location disabled; users specify their delivery locality or pickup verbally.

Apply environment changes by recreating the service:

```bash
docker compose up -d --force-recreate
```

## Usage

### Example voice requests

| Request | Expected behavior |
| --- | --- |
| “Order one litre of Amul milk.” | Search live products, verify selection and prepare the cart |
| “Add a packet of chips to my order.” | Extend the current shopping request |
| “Make that two packets.” | Resolve the referenced product and verify its quantity change |
| “Remove the milk.” | Remove the uniquely identified cart item |
| “Find trains from Phagwara to Delhi tomorrow morning.” | Resolve stations and return matching departures |
| “Track train number 14617.” | Retrieve fresh running-status information |
| “Get me an Uber from Mumbai Central to the airport.” | Resolve places and create a ride handoff link |
| “Hinglish mein baat karo.” | Set the persistent conversational language |
| “Pause.” / “Continue my order.” | Pause safely or resume a saved shopping workflow |

Example product names, destinations and train numbers are illustrative inputs, not fixed application rules. Provider availability and actual results determine execution.

### Grocery checkout

1. Request groceries and provide a delivery locality only when necessary.
2. Yuji searches, selects and verifies products before adding them to the cart.
3. If authentication is required, provide phone and OTP digits individually in English during the designated private prompts.
4. Yuji verifies sign-in, continues checkout and selects an appropriate saved address when unambiguous. Additional clarification may be required for conflicting or incomplete addresses.
5. Review the spoken cart contents, quantities, delivery address and total. Give explicit approval only if all details are correct.
6. With payment preparation enabled, Yuji revalidates the order and prepares the UPI handoff. Review and authorize it inside the trusted payment application.

Payment preparation is disabled by default. Dry-run mode still interacts with the live website, may modify the real cart and may request authentication; it is not a simulated shopping environment.

To enable payment preparation for an intended purchase, set `YUJI_ENABLE_PAYMENT=true` in `.env` and recreate the service. Yuji does not enter a UPI PIN or independently establish payment settlement. Verify the actual payment and order receipt through the provider. Never repeat an uncertain payment request without checking its status first.

### Task switching and accessibility

At an ordinary spoken prompt, a clear new request can switch services while preserving the unfinished task. During browser execution or private authentication, say **pause**, wait for the acknowledgement, and then issue another request. Resume explicitly when ready. A pause takes effect at a safe execution checkpoint; it cannot undo an action already sent to a provider.

The interface also provides Speak, Pause task, Repeat prompt, Cancel task and End voice session controls. Cancellation does not automatically remove existing cart items or reverse payments. High contrast and optional vibration can be enabled through the interface. Haptic support depends on the browser and device.

## Development and testing

### Local development environment

For development outside Docker, use a compatible Python environment and install Chromium with Playwright. The container is recommended for full voice integration because it includes the local Vosk model and display dependencies.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pytest
python -m playwright install chromium
```

On Linux, additional Chromium system libraries may be required; use `python -m playwright install --with-deps chromium` where appropriate. Full local voice execution also requires the Vosk model and writable profile/database paths; the Docker image configures these automatically.

### Automated tests

Run from the repository root:

```bash
python -m pytest -q
node --test tests/test_tts_browser.cjs
python tests/ui_smoke.py
```

The JavaScript playback tests require Node.js. The UI smoke test requires a usable Chromium installation; optionally set `YUJI_TEST_CHROMIUM` to its executable path.

The suites cover intent routing, context preservation, cart validation, payment guards, speech transport, provider error handling, playback cancellation and responsive UI controls. Mocked provider tests do not replace live acceptance testing.

### Developer CLI

The CLI is a separate diagnostic entry point, not the full voice workflow. Stop the web service before using it to avoid conflicts with ports or persistent browser sessions.

```bash
docker compose down

docker compose run --rm --service-ports yuji \
  python main.py --persistent --query "Amul milk"
```

For a read-only railway request:

```bash
docker compose run --rm yuji \
  python main.py --rail-action live --train 14617
```

The shopping CLI requires interactive commands such as `choose`, `add`, `cart` and `verify`. It does not automatically exercise the web application's conversational state machine.

### Live acceptance testing

Before demonstrating or deploying changes, verify ordinary and code-mixed speech, fresh onboarding, persistent language preferences, spoken locality selection, cart additions and edits, private authentication, automatic checkout continuation, final confirmation, payment-disabled behavior, task switching, and recovery from provider failures. Test the interface on physical mobile devices with TalkBack and VoiceOver, including external handoff links and interruption behavior.

## Operations

### Service lifecycle

```bash
# Start in the background
docker compose up -d --build

# Follow logs
docker compose logs -f --timestamps yuji

# Restart without deleting state
docker compose restart yuji

# Stop and retain persistent storage
docker compose down
```

Use the same Compose project name consistently when reusing stored state.

### Persistent data and clean sessions

The `yuji_profile` named volume is mounted at `/profile`. It contains the Chromium profile and, by default, the SQLite journal. Normal container recreation preserves the volume.

To create an isolated local test profile without deleting the existing one, stop the current service and use a different Compose project name:

```bash
docker compose down
docker compose -p yuji-clean up -d --build
```

Use the same `-p yuji-clean` flag for subsequent commands against that instance. Both projects use the same host ports, so do not run them simultaneously without changing port mappings.

To permanently reset the selected project's Docker-managed data:

```bash
docker compose down -v --remove-orphans
docker compose up -d --build
```

**Warning:** This deletes the project's named volumes, including browser sessions and the local journal. It does not delete external provider accounts or saved addresses. Clear the site's browser storage or use a private window to reset client-side accessibility preferences as well.

### Diagnostics

```bash
docker compose logs -f --timestamps yuji 2>&1 | \
  grep -E 'YUJI_(ACK|STT|TTS|LANGUAGE|ROUTE|LOCATION|PROGRESS|RAIL_HTTP|FAILURE)'
```

| Log prefix | Diagnostic scope |
| --- | --- |
| `YUJI_STT` / `YUJI_STT_STREAM` | Recognition transport, latency and failures |
| `YUJI_TTS` / `YUJI_TTS_STREAM` | Synthesis latency and audio delivery |
| `YUJI_ACK` | Initial acknowledgement generation |
| `YUJI_ROUTE` | Selected service and operation |
| `YUJI_LOCATION` | Delivery locality verification |
| `YUJI_PROGRESS` | Workflow checkpoints |
| `YUJI_RAIL_HTTP` | Railway API errors and quota information when available |
| `YUJI_FAILURE` | Failed execution stage and diagnostic reference |

The reported provider timings are not complete microphone-to-ear latency measurements.

### Troubleshooting

| Symptom | Action |
| --- | --- |
| Service unavailable | Check `docker compose ps`, startup logs and `/health`. Check for port conflicts. |
| Microphone unavailable | Grant site permission, check the input device and use localhost or a trusted HTTPS origin. |
| Recognition or synthesis fails | Check Sarvam credentials, usage limits and the speech logs. Disable the affected streaming flag and recreate the service to isolate transport issues. |
| Groq routing fails | Verify the API key, model availability and structured-output support. |
| Location is visible but shopping does not proceed | Inspect `YUJI_LOCATION` and `YUJI_PROGRESS`; confirm the selected locality and whether the store is serving that area. |
| Cart mutation is uncertain | Inspect the live cart before retrying. Do not repeat ADD or quantity clicks blindly. |
| Railway data unavailable | Inspect `YUJI_RAIL_HTTP` for authorization, missing data or quota errors. Use official railway enquiry if necessary. |
| noVNC remains blank | Trigger a browser-backed request, verify graphical mode and inspect `/tmp/vnc.log` and `/tmp/novnc.log` inside the container. CLI containers require `--service-ports` to expose noVNC. |
| Second voice session rejected | Close the existing session. The backend permits only one active voice session. |
| Payment status unclear | Check the trusted payment application and merchant order history before any new payment request. |

## Security and privacy

- Keep `.env`, API credentials, Chromium profiles and SQLite data out of source control. The profile contains sensitive provider session state.
- Ordinary speech audio is transmitted to Sarvam, and relevant transcripts and task context are sent to Groq. Spoken responses may include addresses or order details sent to Sarvam for synthesis. Optional Groq STT fallback sends eligible ordinary audio to a second provider.
- Designated phone-number and OTP prompts use local Vosk recognition. Do not provide credentials in ordinary conversation or enter a UPI PIN into Yuji.
- The task journal applies redaction and omits designated private fields and payment links. This is not a guarantee that every sensitive detail is removed from arbitrary free-form input. Treat the entire profile and its backups as sensitive.
- Financial approval is scoped to a verified cart, address and amount. Changes require fresh approval. Uncertain writes are not automatically retried.
- Both published ports bind to loopback. noVNC is unauthenticated and must not be exposed to an untrusted network.
- Same-origin checks restrict browser requests but are not user authentication or tenant authorization.
- Review provider terms, API usage restrictions, user consent and applicable privacy obligations before operating against real accounts.

## Deployment considerations

The supplied Compose configuration is intended for a trusted, single-user local or private development environment. It is not a hardened public multi-tenant deployment.

For mobile testing, expose only the voice application through an authenticated private HTTPS reverse proxy or VPN. Preserve the external `Host` header, support WebSocket upgrades, and configure `YUJI_ALLOWED_ORIGINS` with the exact external origin. For example:

```dotenv
YUJI_ALLOWED_ORIGINS=https://yuji.example.com
```

Replace the example with your actual trusted origin. Do not forward noVNC publicly. A phone's `localhost` refers to the phone itself, not the computer running Docker.

Before public production deployment, implement authenticated user sessions, independent per-user browser and database storage, authorization for all voice and synthesis endpoints, rate limiting and quotas, secure secret management, restricted container privileges, dependency locking and vulnerability scanning, observability, retention controls, encrypted backups and recovery procedures. Validate browser automation against live providers and complete accessibility and security testing. Scaling the current shared-profile process by adding Uvicorn workers is not safe session isolation.

## Known limitations

- One active voice session and one pending workflow per service; arbitrary parallel task execution is not supported.
- Blinkit automation depends on the live website's controls, store availability and existing account state. New full-address creation, CAPTCHA handling and some unexpected interfaces may require assisted intervention.
- Uber booking and payment take place in Uber. Railway enquiries are read-only; seat booking and direct PNR lookup are not implemented.
- UPI handoff requires user authorization in a trusted application; a visible merchant status is not independent proof of settlement.
- Some uncommon provider messages remain in English. Private digit recognition requires English digits. Advanced foreground speaker isolation is not implemented.
- Streaming recognition is per utterance; speech synthesis streams completed response text rather than directly consuming LLM tokens.
- Responsive controls and accessibility-oriented features do not establish formal accessibility conformance. Validate with real assistive technologies and users.
- External APIs, provider subscriptions, quotas and website behavior can affect service availability.
