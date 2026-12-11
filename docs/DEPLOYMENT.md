# Deployment

This repository ships container images and a Compose file. It does **not** provision cloud resources.

## Images

`docker/service.Dockerfile` builds any Python service (`--build-arg SERVICE=property|user|enquiry|notification|gateway`)
from the repository root: multi-stage, dependencies in a virtualenv, runs as an unprivileged user (uid 10001), has a
`HEALTHCHECK` on `/health/live`, and an entrypoint that can apply migrations (`RUN_MIGRATIONS=1`) and load demo data
(`SEED_ON_START=1`). `frontend/Dockerfile` builds the SPA and serves it with nginx, proxying `/api` and `/media`.

## Compose

```bash
cp .env.example .env     # set JWT_SECRET, POSTGRES_PASSWORD, S3_SECRET_KEY (+ XAI_API_KEY if you have one)
docker compose up --build -d
docker compose ps        # all services should become healthy
```

Published ports: app `8080`, gateway `8000`, MinIO `9000`/`9001` (bound to localhost). PostgreSQL, Redis and NATS are
reachable only on the internal network. Data lives in named volumes (`pgdata`, `redisdata`, `natsdata`, `miniodata`).

Start-up order is enforced with health checks: infrastructure → property → (user, enquiry) → notification → gateway →
front end. Workers start after their API is healthy.

## Configuration reference

| Variable | Purpose |
|---|---|
| `JWT_SECRET` | Token signing key (required, ≥ 16 chars; use a long random value) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | Database credentials |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_PUBLIC_BASE_URL` | Object storage; the public base URL must be reachable from browsers |
| `XAI_API_KEY` / `XAI_MODEL` | Smart Search model; empty key = rules parser only |
| `SEED_DEMO_DATA` | `1` loads demo data on start. **Use `0` for anything real.** |
| `EMAIL_PROVIDER` | `console` (log only) or `smtp` (also set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_STARTTLS`) |
| `CORS_ORIGINS` | Comma-separated allowed origins |
| `RATE_LIMIT_PER_MINUTE` | Gateway default limit |

## Deploy on Render (free)

`render.yaml` deploys the whole app as **one free web service**. A launcher (`docker/lite/launcher.py`) starts
Redis, NATS (JetStream), the gateway, the four services and their workers inside one container, and the gateway
also serves the built frontend, so there is a single URL for both the site and the API. The architecture is
unchanged (services talk over HTTP, events go over NATS); only the packaging differs. The data lives in a free
external PostgreSQL (Neon) because Render's free database expires after 30 days.

Steps:

1. **Database.** Create a free project at neon.com. In **Connect**, turn **off** "Connection pooling" and copy the
   connection string (it ends with `?sslmode=require`). The launcher creates `estateiq_property`, `estateiq_user`,
   `estateiq_enquiry` and `estateiq_notification` next to it and enables PostGIS.
   If your role is not allowed to create databases, create those four yourself and set
   `PROPERTY_DATABASE_URL`, `USER_DATABASE_URL`, `ENQUIRY_DATABASE_URL` and `NOTIFICATION_DATABASE_URL` instead.
2. **Render.** Dashboard → **New → Blueprint** → pick this repository → enter `DATABASE_URL` (the string from step 1)
   and, optionally, `XAI_API_KEY` → Apply. `JWT_SECRET` is generated for you.
3. Wait for the first build (several minutes). Your **live link** is the service URL, for example
   `https://estateiq.onrender.com`; the **API base URL** is the same URL. Check `<url>/health/ready`.

Limits to know about (free tier): the container has 512 MB of RAM (about 320 MB used when idle, measured locally
with all processes running), it sleeps after ~15 minutes without traffic and takes a while to wake, uploaded images
and the JetStream queue live on the ephemeral disk and vanish on restart, and the first request after the database
has been idle is slower because Neon suspends its compute.

The one-service-per-container version for paid hosting is kept in `deploy/render-full.yaml` (it needs paid
instances and has never been applied on a real account).

### Uptime monitoring

Point a monitor such as UptimeRobot at `<gateway url>/health/ready` (HTTP 200 = healthy). Render free web services
sleep when idle (a monitor pinging every 10 minutes keeps it awake); paid instances do not sleep.

## Postman

Import `postman/EstateIQ.postman_collection.json` (and optionally the environment file). Set `base_url` to your
gateway URL (default `http://localhost:8000`), run **POST /api/v1/auth/login** (the token is stored automatically),
and run **GET /api/v1/properties** once to fill `property_id` for the other requests. Regenerate the collection
after API changes with `python scripts/make_postman.py`.

## Production checklist

* Terminate TLS in front of nginx/the gateway; set `ENVIRONMENT=production`.
* Generate unique secrets; use managed PostgreSQL (with PostGIS), Redis and S3 if available; back up databases.
* Run migrations as a deploy step (they are idempotent) instead of on every container start if you scale replicas.
* Run several replicas of each API and worker; the outbox relay uses `FOR UPDATE SKIP LOCKED` and consumers are
  durable, so replicas share work safely.
* Scrape `/metrics`; ship the JSON logs to your log platform and alert on `slow query` warnings and DLQ growth
  (`nats stream info DLQ`).
* Review the trade-offs in [SECURITY.md](SECURITY.md) (cookie-based refresh token, CSP, asymmetric JWT keys).
