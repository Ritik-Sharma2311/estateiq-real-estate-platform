# One image recipe for every Python service. Build from the repository root:
#   docker build -f docker/service.Dockerfile --build-arg SERVICE=property -t estateiq-property .
FROM python:3.12-slim AS builder
ARG SERVICE
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY libs/common /build/libs/common
COPY services/${SERVICE}/requirements.txt /build/requirements.txt
RUN pip install /build/libs/common -r /build/requirements.txt

FROM python:3.12-slim
ARG SERVICE
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
COPY --from=builder /opt/venv /opt/venv
WORKDIR /srv/app
COPY --chown=app:app services/${SERVICE}/ /srv/app/
COPY --chown=app:app docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh && mkdir -p /srv/app/media && chown app:app /srv/app/media
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
    CMD curl -fsS http://127.0.0.1:${PORT:-8000}/health/live || exit 1
ENTRYPOINT ["entrypoint.sh"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
