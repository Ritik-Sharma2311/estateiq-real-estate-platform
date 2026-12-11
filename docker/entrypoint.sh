#!/bin/sh
# Optional start-up tasks, controlled by environment variables:
#   RUN_MIGRATIONS=1  apply Alembic migrations (the API containers do this; workers do not)
#   SEED_ON_START=1   load the idempotent demo data (never enable in production)
set -eu

# Platforms such as Render expose peers as host:port. Build the URLs the services expect.
[ -n "${NATS_HOSTPORT:-}" ] && export NATS_URL="nats://${NATS_HOSTPORT}"
[ -n "${PROPERTY_HOSTPORT:-}" ] && export PROPERTY_URL="http://${PROPERTY_HOSTPORT}" PROPERTY_SERVICE_URL="http://${PROPERTY_HOSTPORT}"
[ -n "${USER_HOSTPORT:-}" ] && export USER_URL="http://${USER_HOSTPORT}"
[ -n "${ENQUIRY_HOSTPORT:-}" ] && export ENQUIRY_URL="http://${ENQUIRY_HOSTPORT}"
[ -n "${NOTIFICATION_HOSTPORT:-}" ] && export NOTIFICATION_URL="http://${NOTIFICATION_HOSTPORT}"

if [ "${RUN_MIGRATIONS:-0}" = "1" ] && [ -f alembic.ini ]; then
  echo "applying database migrations"
  alembic upgrade head
fi

if [ "${SEED_ON_START:-0}" = "1" ] && [ -f app/seed.py ]; then
  echo "loading demo data"
  python -m app.seed || echo "demo data could not be loaded (continuing)"
fi

exec "$@"
