# Single-container build: frontend + gateway + 4 services + workers + Redis + NATS.
# Meant for free hosting (see docs/DEPLOYMENT.md). Build from the repository root:
#   docker build -f docker/lite.Dockerfile -t estateiq-lite .
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS python-deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY libs/common /build/libs/common
COPY services/gateway/requirements.txt /build/reqs/gateway.txt
COPY services/property/requirements.txt /build/reqs/property.txt
COPY services/user/requirements.txt /build/reqs/user.txt
COPY services/enquiry/requirements.txt /build/reqs/enquiry.txt
COPY services/notification/requirements.txt /build/reqs/notification.txt
# the five requirement files are checked against each other when this layer builds
RUN cat /build/reqs/*.txt | sort -u > /build/all.txt && pip install /build/libs/common -r /build/all.txt

FROM python:3.12-slim-bookworm
ARG NATS_VERSION=2.10.29
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    EIQ_ROOT=/srv STATIC_DIR=/srv/frontend
RUN apt-get update && apt-get install -y --no-install-recommends redis-server curl ca-certificates \
    && curl -fsSL "https://github.com/nats-io/nats-server/releases/download/v${NATS_VERSION}/nats-server-v${NATS_VERSION}-linux-amd64.tar.gz" \
       | tar -xz --strip-components=1 -C /usr/local/bin "nats-server-v${NATS_VERSION}-linux-amd64/nats-server" \
    && apt-get purge -y curl && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
COPY --from=python-deps /opt/venv /opt/venv
COPY --chown=app:app services/ /srv/services/
COPY --chown=app:app docker/lite/launcher.py /srv/launcher.py
COPY --from=web --chown=app:app /web/dist /srv/frontend
USER app
WORKDIR /srv
EXPOSE 8000
CMD ["python", "/srv/launcher.py"]
