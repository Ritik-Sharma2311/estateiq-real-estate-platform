.PHONY: help up down logs test test-backend test-frontend e2e lint format perf dev-local

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

up: ## Build and start the whole stack with Docker (needs a .env, see .env.example)
	docker compose up --build -d

down: ## Stop the stack (add -v manually to also drop volumes)
	docker compose down

logs: ## Follow logs of every container
	docker compose logs -f --tail=100

dev-local: ## Run every backend process on the host (needs local Postgres+PostGIS, Redis, NATS)
	scripts/dev-local.sh start

test-backend: ## Run all Python test-suites
	@set -e; for d in libs/common services/property services/user services/enquiry services/notification services/gateway; do \
	  echo "== $$d"; (cd $$d && python -m pytest -q); done

test-frontend: ## Unit and component tests
	cd frontend && npm test

e2e: ## Browser journeys (needs the backend stack on :8000)
	cd frontend && npm run e2e

test: test-backend test-frontend ## Everything except e2e

lint: ## Ruff + ESLint + TypeScript
	ruff check . && ruff format --check .
	cd frontend && npm run lint && npm run typecheck

format: ## Auto-format Python
	ruff check . --fix && ruff format .

perf: ## Re-measure the PostgreSQL index benchmark and regenerate docs/PERFORMANCE.md
	python scripts/perf_benchmark.py
