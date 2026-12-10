#!/usr/bin/env bash
# Runs every EstateIQ backend process directly on the host (no Docker). Requires local PostgreSQL+PostGIS,
# Redis and NATS (with JetStream). See DEVELOPMENT.md. Usage: scripts/dev-local.sh start|stop|status|migrate|seed
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="$ROOT/.run"; mkdir -p "$RUN"
PY="${PYTHON:-$ROOT/.venv/bin/python}"
PGBASE="${PGBASE:-postgresql+asyncpg://estateiq:estateiq@localhost:5432}"

export JWT_SECRET="${JWT_SECRET:-local-development-secret-do-not-use-in-production}"
export REDIS_URL="${REDIS_URL:-redis://localhost:6379/0}"
export NATS_URL="${NATS_URL:-nats://localhost:4222}"
export CORS_ORIGINS="${CORS_ORIGINS:-http://localhost:5173,http://localhost:8080}"
export ENVIRONMENT=development

db_for() { echo "$PGBASE/estateiq_$1"; }

port_for() { case "$1" in property) echo 8001;; user) echo 8002;; enquiry) echo 8003;; notification) echo 8004;; esac; }

in_service() { # name, command...
  local svc="$1"; shift
  (cd "$ROOT/services/$svc" && DATABASE_URL="$(db_for "$svc")" "$@")
}

start_proc() { # name, service, command...
  local name="$1" svc="$2"; shift 2
  (cd "$ROOT/services/$svc" && DATABASE_URL="$(db_for "$svc")" \
    PROPERTY_SERVICE_URL=http://localhost:8001 MEDIA_ROOT="$ROOT/.run/media" \
    nohup "$@" >"$RUN/$name.log" 2>&1 & echo $! >"$RUN/$name.pid")
}

case "${1:-}" in
  migrate)
    for s in property user enquiry notification; do in_service "$s" "$PY" -m alembic upgrade head; done ;;
  seed)
    in_service property "$PY" -m app.seed
    in_service user "$PY" -m app.seed
    in_service enquiry "$PY" -m app.seed ;;
  start)
    "$0" migrate
    for s in property user enquiry notification; do
      port="$(port_for "$s")"
      start_proc "$s" "$s" "$PY" -m uvicorn app.main:app --port "$port" --host 127.0.0.1
      start_proc "$s-worker" "$s" "$PY" -m app.worker
    done
    start_proc gateway gateway "$PY" -m uvicorn app.main:app --port 8000 --host 127.0.0.1
    echo "started; logs in $RUN" ;;
  stop)
    for f in "$RUN"/*.pid; do [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null || true; rm -f "$f"; done ;;
  status)
    for port in 8000 8001 8002 8003 8004; do
      printf "port %s: " "$port"; curl -fs "http://127.0.0.1:$port/health/live" || echo down; echo
    done ;;
  *) echo "usage: $0 start|stop|status|migrate|seed"; exit 1 ;;
esac
