# Development

## Prerequisites

Python 3.12+, Node 22+, PostgreSQL 16 with PostGIS 3.4, Redis 7, NATS Server 2.10 with JetStream (`nats-server -js`).
Docker users can skip all of that and run `docker compose up --build`.

## Backend

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e libs/common -r requirements-dev.txt
for s in property user enquiry notification gateway; do pip install -r services/$s/requirements.txt; done
```

Create the four databases once (role needs permission to create extensions for PostGIS):

```sql
CREATE DATABASE estateiq_property; CREATE DATABASE estateiq_user;
CREATE DATABASE estateiq_enquiry;  CREATE DATABASE estateiq_notification;
```

Then:

```bash
scripts/dev-local.sh start     # runs migrations, starts 5 APIs and 4 workers; logs and pids in .run/
scripts/dev-local.sh seed      # idempotent demo data (120 listings, 7 accounts, 8 enquiries)
scripts/dev-local.sh status
scripts/dev-local.sh stop
python scripts/smoke.py        # end-to-end check through the gateway
```

Defaults point at `postgresql+asyncpg://estateiq:estateiq@localhost:5432`; override with `PGBASE`, `REDIS_URL`,
`NATS_URL`, `JWT_SECRET`.

Per-service settings are plain environment variables (see `services/*/app/config.py`; every setting is
documented by its name, e.g. `XAI_API_KEY`, `STORAGE_BACKEND=local|s3`, `SEARCH_CACHE_TTL`).

### Migrations

```bash
cd services/property
DATABASE_URL=postgresql+asyncpg://… alembic upgrade head
alembic revision -m "describe change"      # then edit the new file in alembic/versions
```

Migrations are hand-written SQL via `op.execute` so the exact DDL (generated columns, partial indexes) is reviewable.

### Smart Search with a real model

```bash
export XAI_API_KEY=…            # never commit it
```

Without the key the rules-based parser answers. `GET /api/v1/properties/admin/smart-search-usage` (admin) shows which
path served requests.

## Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, proxies /api and /media to the gateway on :8000
npm run lint && npm run typecheck && npm test && npm run build
```

`VITE_MAP_TILE_URL` overrides the raster tile template used by the map.

## Conventions

* Python: Ruff (`make lint`, `make format`), type hints, async I/O, no business logic in routers.
* TypeScript: strict mode, no `any`, server state through TanStack Query hooks, forms through React Hook Form + Zod.
* Every behavioural change ships with a test; every schema change ships with a migration.
* Commit messages: imperative mood, one logical change per commit.
