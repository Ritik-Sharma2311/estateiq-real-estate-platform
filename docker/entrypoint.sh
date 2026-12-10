#!/bin/sh
# Optional start-up tasks, controlled by environment variables:
#   RUN_MIGRATIONS=1  apply Alembic migrations (the API containers do this; workers do not)
#   SEED_ON_START=1   load the idempotent demo data (never enable in production)
set -eu

if [ "${RUN_MIGRATIONS:-0}" = "1" ] && [ -f alembic.ini ]; then
  echo "applying database migrations"
  alembic upgrade head
fi

if [ "${SEED_ON_START:-0}" = "1" ] && [ -f app/seed.py ]; then
  echo "loading demo data"
  python -m app.seed || echo "demo data could not be loaded (continuing)"
fi

exec "$@"
