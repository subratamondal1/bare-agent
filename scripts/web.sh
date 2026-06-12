#!/usr/bin/env bash
set -euo pipefail

cleanup() { kill 0 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "bare-agent: api http://localhost:8000 · studio http://localhost:3000/studio"

uv run uvicorn apps.api.main:app --port 8000 --reload &
( cd apps/studio && bun install --silent && bun run dev ) &
wait
