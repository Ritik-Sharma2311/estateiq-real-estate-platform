# Architecture

## Services

| Service | Port (local) | Owns | Notes |
|---|---:|---|---|
| API gateway | 8000 | no database | Reverse proxy, JWT validation, rate limiting, CORS, correlation ids, consistent error shape |
| Property | 8001 | `estateiq_property` (PostgreSQL + PostGIS) | Listings, images, search, nearby, compare, Smart Search, LLM usage |
| User | 8002 | `estateiq_user` | Registration, login, refresh rotation, profiles, favourites, admin user management |
| Enquiry | 8003 | `estateiq_enquiry` | Enquiries, status state machine, appointments, public contact form |
| Notification | 8004 | `estateiq_notification` | In-app notifications, email delivery, preferences, delivery history |

Each service has its own configuration, models, schemas, migrations, tests and Dockerfile target. Shared plumbing
(logging, errors, JWT parsing, outbox, messaging, cache) lives in `libs/common` and is installed as a package; there
is no shared database access and no shared business model.

Every API process has a sibling **worker** (`python -m app.worker`) that relays the outbox and runs event consumers,
so HTTP latency and event processing scale independently.

## Request flow

1. The browser calls `/api/...` on the gateway (via nginx or the Vite dev proxy).
2. The gateway assigns/propagates `X-Correlation-ID`, applies the Redis rate limit, validates the access token and
   forwards identity as `x-user-id` / `x-user-role` (any client-supplied values are stripped first).
3. The target service re-validates the token itself. The gateway's headers are a convenience, never the only check.
4. Services answer with the standard error body
   `{"error": {"code", "message", "details", "correlation_id"}}`.

## Cross-service communication

* **Events** (NATS JetStream) for anything that can be eventual: notifications, favourite counters, view counters.
  See [EVENTS.md](EVENTS.md).
* **Synchronous HTTP** only where the caller needs data now: the enquiry service fetches a property snapshot
  (title, agent) when an enquiry is created. It uses short timeouts and maps failures to `502` instead of hanging.

## Why these choices

* **Transactional outbox** instead of publishing inside the request: a crash between "commit" and "publish" cannot
  lose an event, and a failed broker never fails a user request.
* **Pull consumers with explicit acks** give back-pressure and clean shutdown.
* **Database per service** keeps schemas independently evolvable; the cost is that cross-service reads go through APIs
  or denormalised snapshots (e.g. `agent_name` on properties, property title on enquiries).
* **Fail-open Redis**: cache and rate limiting are optimisations and abuse controls, not the system of record.
  If Redis is unreachable, requests are served from PostgreSQL (and rate limiting is skipped). Login lockout
  degrades the same way, a trade-off called out in [SECURITY.md](SECURITY.md).

## Front end

Single-page app (Vite, React, TypeScript). Server state lives in TanStack Query, auth and the compare list in small
Zustand stores. Route-level code splitting keeps the admin console and the map (MapLibre, ~800 kB) out of the initial
bundle. In production nginx serves the static build and proxies `/api` and `/media` to the gateway.
