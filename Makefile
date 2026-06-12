.PHONY: ci sync lint format format-check typecheck test compile demo web api studio up down help

ci: sync lock-check format-check lint compile test   ## Full quality gate (run before every push)

sync:           ## Install deps via uv
	uv sync --all-extras

lock-check:     ## Validate uv.lock matches pyproject.toml
	uv lock --check

format:         ## Format with ruff
	uv run ruff format .

format-check:   ## Ruff format check (CI-safe, no writes)
	uv run ruff format --check .

lint:           ## Ruff linter
	uv run ruff check .

typecheck:      ## ty type checker (NEVER mypy/pyright)
	uv run ty check

compile:        ## Catch import/syntax errors across src + tests
	uv run python -m compileall -q src tests examples apps

test:           ## Run the test suite
	uv run pytest

api:            ## Run the studio control plane on :8000 (needs the api extra)
	uv run uvicorn apps.api.main:app --port 8000 --reload

demo:           ## Run the quickstart agent (needs a local Ollama, or set BARE_AGENT_MODEL)
	uv run python examples/quickstart.py

studio:         ## Run the visual studio on :3000 (needs bun; run make api in another shell)
	cd apps/studio && bun install && bun dev

web:            ## Run backend (:8000) + studio (:3000) together; Ctrl-C stops both
	bash scripts/web.sh

up:             ## Run the whole stack in Docker (api + studio; Ollama stays on the host)
	docker compose up --build -d

down:           ## Stop the Docker stack
	docker compose down

help:           ## Show targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-14s %s\n", $$1, $$2}'
