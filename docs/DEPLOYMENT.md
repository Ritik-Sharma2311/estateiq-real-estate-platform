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

## Deploy on Render

`render.yaml` is a Blueprint describing the whole stack: public `estateiq-web` (nginx + SPA) and `estateiq-gateway`,
private APIs and workers, NATS (JetStream) as a private image service, Redis (Key Value) and four PostgreSQL
databases. **It needs paid instances** (Render's free tier has no private services, workers or multiple databases),
so check the price on the Blueprint screen before applying. The blueprint is syntax-checked only; it has not been
applied on a real Render account, so expect to adjust plan names or the NATS service on first use.

1. Push this repository to GitHub.
2. Render dashboard → **New → Blueprint** → pick the repository → Apply.
3. When prompted, enter `JWT_SECRET` (any long random string; the same value for every service), optionally
   `XAI_API_KEY`, and `CORS_ORIGINS` (your web URL).
4. Wait until all services are *Live* (first build takes several minutes). Migrations and demo data run on first start.
5. Your **live link** is the `estateiq-web` URL, `https://estateiq-web.onrender.com` (the exact name depends on
   availability). The **API base URL** (for Postman or other clients) is the gateway URL, for example
   `https://estateiq-gateway.onrender.com`. Check `<base url>/health/ready`.

Uploaded images are stored on the ephemeral disk by default (`STORAGE_BACKEND=local`) and vanish on redeploy; point
the property service at S3-compatible storage (`STORAGE_BACKEND=s3` plus the `S3_*` variables) for durable uploads.

### Uptime monitoring

Point a monitor such as UptimeRobot at `<gateway url>/health/ready` (HTTP 200 = healthy). Render free web services
sleep when idle; paid instances do not.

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
