# Testing

## What runs where

| Suite | Command | Count | Environment |
|---|---|---:|---|
| Shared library | `cd libs/common && pytest` | 12 | PostgreSQL, NATS (JetStream) |
| Property service | `cd services/property && pytest` | 56 | PostgreSQL + PostGIS, Redis, NATS, moto (S3) |
| User service | `cd services/user && pytest` | 18 | PostgreSQL, Redis, NATS |
| Enquiry service | `cd services/enquiry && pytest` | 15 | PostgreSQL, NATS |
| Notification service | `cd services/notification && pytest` | 10 | PostgreSQL, NATS |
| Gateway | `cd services/gateway && pytest` | 19 | Redis |
| Front end unit/component | `cd frontend && npm test` | 20 | jsdom |
| Browser journeys | `cd frontend && npm run e2e` | 10 | full local stack + Vite |

Counts are those of the latest run at the time of writing.

Backend tests use **real infrastructure**: each test session creates a throwaway database, applies the actual Alembic
migrations, and talks to real Redis and NATS. This catches what mocks hide (generated columns, partial indexes,
`FOR UPDATE SKIP LOCKED`, JetStream redelivery). Environment variables: `TEST_DB_ADMIN_URL`, `NATS_TEST_URL`
(if unset, a private `nats-server` is spawned when the binary is on `PATH`).

## Highlights of what is covered

* **Search:** every filter, keyset and offset pagination, full-text ranking, PostGIS radius search, `manage` visibility
  rules, cache hit/miss/invalidation, Redis outage fallback.
* **Auth:** registration, login lockout, refresh rotation, reuse detection, deactivation revokes tokens, role and
  object-level authorisation on every protected route family.
* **Enquiries:** every legal and illegal transition, concurrent updates (row locking), duplicate open enquiry
  rejected by the partial unique index, foreign records return 404.
* **Events:** outbox relay publishes after commit, consumer retry with backoff, dead-lettering, idempotent
  redelivery, malformed payloads, graceful shutdown.
* **Images:** type sniffing, oversize rejection, local and S3 (moto) storage.
* **Smart Search:** model path through a mocked HTTP transport (valid reply, invalid JSON, timeout, provider error),
  fallback parser, usage recording.
* **Front end:** formatting helpers, schemas, the compare store limit, the API client's single-flight token refresh,
  route guards, the login form (validation, success, server error).
* **Browser journeys** (Playwright, Chromium): browse and filter; Smart Search; property detail; compare; route
  protection; register → favourite → enquire → see it in the dashboard; role redirect and sign-out; bad credentials;
  admin creates / re-statuses / deletes a listing and sees usage analytics; an agent processes an enquiry and cannot
  reach user management.

## Not covered (be aware)

* The **live xAI call**: no API key was available when the project was built, and the sandbox could not reach the
  API. The request/response handling is tested against a mocked transport only.
* **Docker image builds and the compose stack** were validated with `docker compose config` but not started in the
  development sandbox (no Docker daemon). CI runs `docker compose build`.
* **MinIO itself**: S3 behaviour is tested against moto, not a real MinIO server.
* Cross-browser testing (Chromium only), visual regression, load/soak tests.

## Running the browser journeys

```bash
scripts/dev-local.sh start && scripts/dev-local.sh seed     # or docker compose up
cd frontend && npx playwright install chromium               # once
npm run e2e
```

`CHROMIUM_PATH=/path/to/chrome npm run e2e` uses an existing Chromium. `E2E_BASE_URL` points the suite at an already
running front end (for example the nginx container on `http://localhost:8080`). The journeys create their own users and
listings with unique names and are safe to re-run.
