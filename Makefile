SHELL := /bin/bash

.PHONY: help install install-backend install-frontend hooks \
        up down restart logs logs-backend logs-ai logs-frontend \
        test test-backend test-unit test-integration test-frontend \
        lint lint-backend lint-frontend format typecheck \
        migrate revision shell db-shell \
        build docker-build clean coverage ci-local

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nSRM Credit Engine — developer commands\n\n"} /^[a-zA-Z_-]+:.*?##/ { printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

## --- Setup ---------------------------------------------------------------
install: install-backend install-frontend hooks ## Install everything (backend, frontend, pre-commit)

install-backend: ## Install backend deps in editable mode
	cd backend && pip install -e ".[dev]"

install-frontend: ## Install frontend deps
	cd frontend && (npm ci || npm install)

hooks: ## Install pre-commit hooks
	pre-commit install && pre-commit install --hook-type commit-msg

## --- Compose -------------------------------------------------------------
up: ## Start full stack in the background
	docker compose up -d --build

down: ## Stop and remove containers (and volumes)
	docker compose down -v

restart: down up ## Restart the stack

logs: ## Tail all logs
	docker compose logs -f --tail=100

logs-backend: ## Tail backend logs only
	docker compose logs -f backend

logs-ai: ## Tail AI sidecar logs only
	docker compose logs -f ai

logs-frontend: ## Tail frontend logs only
	docker compose logs -f frontend

## --- Tests ---------------------------------------------------------------
test: test-backend test-frontend ## Run all tests (backend + frontend)

test-backend: ## Backend: run pytest (full suite)
	cd backend && pytest -v

test-unit: ## Backend: unit tests only
	cd backend && pytest -v -m unit --no-cov

test-integration: ## Backend: integration tests only
	cd backend && pytest -v -m integration

test-frontend: ## Frontend: vitest
	cd frontend && npm test

coverage: ## Backend coverage report (HTML)
	cd backend && pytest --cov=app --cov-report=html --cov-report=term-missing
	@echo "Open backend/htmlcov/index.html"

## --- Quality -------------------------------------------------------------
lint: lint-backend lint-frontend ## Lint everything

lint-backend: ## Ruff + mypy on backend
	cd backend && ruff check . && mypy app

lint-frontend: ## ESLint on frontend
	cd frontend && npm run lint

typecheck: ## Typecheck (mypy + tsc)
	cd backend && mypy app
	cd frontend && npm run typecheck

format: ## Auto-format (ruff format + ruff --fix)
	cd backend && ruff format . && ruff check --fix .

## --- Database ------------------------------------------------------------
migrate: ## Apply Alembic migrations inside the running backend container
	docker compose exec backend alembic upgrade head

revision: ## Create a new Alembic revision (usage: make revision m="add column")
	cd backend && alembic revision --autogenerate -m "$(m)"

shell: ## Python REPL inside backend container
	docker compose exec backend python

db-shell: ## psql inside db container
	docker compose exec db psql -U srm -d srm_credit

## --- Build ---------------------------------------------------------------
build: ## Frontend production build
	cd frontend && npm run build

docker-build: ## Build all Docker images without running
	docker compose build

## --- CI mirror -----------------------------------------------------------
ci-local: ## Run everything CI runs, locally
	$(MAKE) lint
	$(MAKE) typecheck
	$(MAKE) test-backend
	$(MAKE) test-frontend
	$(MAKE) build

## --- Housekeeping --------------------------------------------------------
clean: ## Remove caches & build artefacts
	find . -type d \( -name "__pycache__" -o -name ".pytest_cache" -o -name ".mypy_cache" -o -name ".ruff_cache" -o -name "htmlcov" -o -name "dist" -o -name "build" \) -prune -exec rm -rf {} +
	rm -rf backend/.coverage backend/coverage.xml
