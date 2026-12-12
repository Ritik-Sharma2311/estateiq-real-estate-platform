# EstateIQ

A full-stack real-estate marketplace for Delhi NCR built as **four independent FastAPI microservices** behind an API gateway, with a React + TypeScript front end. It is a portfolio-grade demonstration of event-driven design, PostgreSQL performance work (indexing, PostGIS, full-text search, keyset pagination), Redis caching, and a natural-language **Smart Search** backed by an LLM (xAI Grok) with a deterministic fallback.

> All listings, people and enquiries are fictional demo data.

![Home page](docs/screenshots/home.png)

| Browse and filter | Property detail |
|---|---|
| ![Listings](docs/screenshots/listings.png) | ![Property detail](docs/screenshots/property-detail.png) |

| Admin overview (charts, Smart Search usage) | Listing management |
|---|---|
| ![Admin overview](docs/screenshots/admin-overview.png) | ![Admin properties](docs/screenshots/admin-properties.png) |

## What is in it

**For visitors and consumers** — search with filters, full-text keywords, "near me" (PostGIS) and map view, a natural-language Smart Search bar, side-by-side comparison (up to four homes), favourites, enquiries, viewing requests, in-app notifications and email preferences.

**For agents and admins** — a console with KPIs and charts, listing create / edit / delete with image upload, a listing-status board, enquiry processing (a validated state machine), user management (admin only) and an **LLM usage panel** (requests, tokens, latency, fallback rate).

### AI features (all free to run)

Besides Smart Search, listing pages have **Ask this property** (retrieval-augmented answers with cited sources, and an honest "not in the listing" when it is not), a **price check** (comparable listings, median and verdict computed in code, the model only explains it) and agents get an **enquiry copilot** (lead score with reasons, summary and reply draft). Each has a no-model fallback. Details and limits: [docs/AI_FEATURES.md](docs/AI_FEATURES.md). `python scripts/smoke_test.py <url>` tests the whole thing end to end.

### Maya, the AI sales assistant (voice and chat)

A floating assistant on every page. Press **Connect a call** and talk, or type. Maya searches the live listings with tools (filters plus listing Q&A), answers only from what the tools return, and never invents a flat or a price. She takes a name and number and saves a **lead without any sign-in**, hands over to a person when asked or when she is stuck, and logs every question she could not answer as a **knowledge gap**. Staff see calls with transcripts, the human queue, leads and gaps under *Maya (AI calls)* in the console.

- Visitors never need an account to enquire: a name and phone number is enough, and every listing has a **Chat on WhatsApp** button (set `WHATSAPP_NUMBER` to your business number).
- Language model: any OpenAI-compatible API with tool calling (`XAI_API_KEY`, `XAI_BASE_URL`, `XAI_MODEL`; the Groq `llama-3.3-70b-versatile` settings are in `render.yaml`, with `llama-3.1-8b-instant` as the rate-limit fallback). Without a key, a rule-based path handles the same tools.
- Voice: Deepgram speech-to-text and text-to-speech when `DEEPGRAM_API_KEY` is set; otherwise the browser's own speech engine (Chrome). It is a browser call, not a phone number.
- Search is filters plus full-text keywords; there is no vector database.

### Smart Search and LLM usage

The search bar accepts requests like *"3 BHK apartment in Gurugram under 2 crore"*. The property service sends the text to **xAI Grok** (`grok-3-mini` by default, chat-completions API, JSON output) and validates the reply against a strict schema before turning it into filters. Every call is recorded in an `llm_usage` table (model, prompt / completion tokens, latency, outcome), and the admin overview shows the totals.

If `XAI_API_KEY` is not set, the model times out, or it returns something invalid, a rules-based parser answers instead, and the request is counted as a fallback. The admin panel shows which path served each request, so the numbers are never overstated.

Set `XAI_API_KEY` in `.env` to enable the model path. The live call to xAI was **not** exercised during development (no key was available); the model path is covered by tests with a mocked HTTP transport, and the fallback path is exercised end to end.

## Architecture

```mermaid
flowchart LR
  Browser --> FE[React SPA / nginx]
  FE -->|/api, /media| GW[API gateway :8000]
  GW --> P[Property service]
  GW --> U[User service]
  GW --> E[Enquiry service]
  GW --> N[Notification service]
  GW -. rate limits .-> R[(Redis)]
  P -. cache .-> R
  U -. login lockout .-> R
  P --- PDB[(Postgres + PostGIS)]
  U --- UDB[(Postgres)]
  E --- EDB[(Postgres)]
  N --- NDB[(Postgres)]
  P -->|property.*| NATS{{NATS JetStream}}
  U -->|user.*| NATS
  E -->|enquiry.*, notification.requested| NATS
  NATS -->|user.favorited_property| P
  NATS -->|notification.requested, user.registered| N
  P --> S3[(MinIO / S3)]
  P -. Smart Search .-> XAI[xAI Grok API]
  E -->|HTTP snapshot| P
```

Each service owns its database (no cross-service SQL). Services publish events through a **transactional outbox** (the event row is committed with the business change, a relay publishes it to JetStream), and consumers are idempotent, so delivery is *at-least-once* with duplicate protection, not exactly-once. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/EVENTS.md](docs/EVENTS.md).

### Tech stack

| Layer | Technology |
|---|---|
| Front end | React 18, TypeScript, Vite, Tailwind CSS, Radix-based UI components, React Router, TanStack Query, Zustand, React Hook Form + Zod, Recharts, MapLibre GL |
| Back end | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, Argon2, PyJWT, httpx |
| Data | PostgreSQL 16 + PostGIS, Redis 7, NATS JetStream, MinIO (S3 API) |
| Quality | pytest, Vitest + Testing Library, Playwright, Ruff, ESLint, GitHub Actions |
| Delivery | Docker (multi-stage, non-root), Docker Compose with health checks |

## Engineering highlights

* **PostgreSQL indexing, measured.** Composite, partial, GIN (full-text) and GiST (geography) indexes; on 200,000 synthetic rows the filtered queries dropped from ~40 ms to well under 1 ms and nearby search from 81 ms to 17 ms. Full methodology and every number: [docs/PERFORMANCE.md](docs/PERFORMANCE.md), reproducible with `make perf`.
* **Keyset pagination** alongside offset pagination, with a measured comparison.
* **Transactional outbox + durable consumers** with explicit acks, backoff retries, a dead-letter stream, and idempotent handlers (a `processed_events` table written in the same transaction as the side effect).
* **Security:** Argon2 hashing, 15-minute access tokens, rotating refresh tokens with reuse detection, Redis login lockout, role-based and object-level authorisation, gateway rate limits, request body limits. See [docs/SECURITY.md](docs/SECURITY.md).
* **Cache-aside Redis** with versioned keys, TTLs, fail-open behaviour and hit/miss metrics.
* **Observability:** JSON logs with correlation ids propagated gateway → service → event, `/health/live`, `/health/ready`, Prometheus `/metrics`.
* **Graceful degradation:** Redis down → requests still work; xAI down → rules parser; map tiles unreachable → list view with a notice.

## Quick start (Docker)

Requires Docker with Compose v2.

```bash
cp .env.example .env
# edit .env: set JWT_SECRET, POSTGRES_PASSWORD and S3_SECRET_KEY (optional: XAI_API_KEY)
docker compose up --build
```

Then open <http://localhost:8080> for the app; the gateway answers at <http://localhost:8000/health/ready>. Demo data is loaded on first start (`SEED_DEMO_DATA=1`).

> The Compose file is validated by `docker compose config` in CI; build it locally with `docker compose build`.

### Live deployment, API base URL and Postman

* **Live demo: <https://estateiq-8ivf.onrender.com>** (free hosting: the first load after idle time can take a minute while it wakes up; a scheduled GitHub Action pings it to keep it awake). It runs as one free Render web service with a free Neon PostgreSQL: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#deploy-on-render-free). Paid multi-service version: `deploy/render-full.yaml`.
* API base URL: the same address, e.g. `https://estateiq-8ivf.onrender.com/api/v1/properties`; health check: `/health/ready`.
* Postman collection: [`postman/EstateIQ.postman_collection.json`](postman/EstateIQ.postman_collection.json) (44
  requests, `base_url` variable, tokens stored automatically).
* Health check for uptime monitors: `<gateway url>/health/ready`.

### Demo accounts

Password for all demo accounts: `Demo@12345`

| Role | Email |
|---|---|
| Admin | `admin@estateiq.demo` |
| Agents | `agent1@estateiq.demo`, `agent2@…`, `agent3@…` |
| Consumers | `consumer1@estateiq.demo`, `consumer2@…`, `consumer3@…` |

These accounts exist only to demonstrate the product. Never load demo data into a real deployment (`SEED_DEMO_DATA=0`).

## Local development without Docker

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e libs/common -r requirements-dev.txt
for s in property user enquiry notification gateway; do pip install -r services/$s/requirements.txt; done

# needs PostgreSQL 16 + PostGIS, Redis and NATS (-js) running locally
scripts/dev-local.sh start      # migrate + start 5 APIs and 4 workers
scripts/dev-local.sh seed       # idempotent demo data
cd frontend && npm install && npm run dev   # http://localhost:5173
```

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Tests

```bash
make test-backend     # 130 backend tests against real Postgres/PostGIS, Redis, NATS
make test-frontend    # Vitest + Testing Library
make e2e              # Playwright: 10 browser journeys (needs the stack running)
make lint
```

Backend tests run against real infrastructure (not mocks) for database, cache and messaging behaviour. See [docs/TESTING.md](docs/TESTING.md) for what is and is not covered.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE.md) · [API](docs/API.md) · [Events](docs/EVENTS.md) · [Security](docs/SECURITY.md) · [Development](docs/DEVELOPMENT.md) · [Testing](docs/TESTING.md) · [Deployment](docs/DEPLOYMENT.md) · [Performance](docs/PERFORMANCE.md) · [Contributing](CONTRIBUTING.md)

Interactive OpenAPI docs are served by each service at `/docs` (property :8001, user :8002, enquiry :8003, notification :8004 when run locally).

## Known limitations

* Map tiles come from a public OpenStreetMap raster endpoint by default (fine for demos; use your own tile provider via `VITE_MAP_TILE_URL` for real traffic).
* Email is delivered by a console adapter by default; an SMTP adapter exists but needs a real server.
* Refresh tokens are kept in `localStorage`; see the trade-off discussion in [docs/SECURITY.md](docs/SECURITY.md).
* Images are validated and stored, but there is no thumbnailing or CDN.

## License

MIT, see [LICENSE](LICENSE).
