# AGENTS.md — bare-agent studio (the visual builder)

> Nested rules for the Next.js studio. The repo-wide canonical rules are in the root [`AGENTS.md`](../../AGENTS.md) — read that first. This file covers ONLY the frontend toolchain and conventions, which differ from the Python core.

## What this is

The optional visual layer over the `bare-agent` library: a React Flow canvas where you wire agent→agent **chains**, attach tools, run them live (SSE token stream + per-agent sections), and **eject to plain Python**. It is a thin client over `apps/api` — all agent logic lives in the backend; the studio only builds the graph spec and renders events.

## Stack

Bun · Next.js 16 (App Router, Turbopack, `output: "standalone"`) · React 19 · TypeScript strict · Tailwind CSS 4 (Oxide via `@tailwindcss/postcss`) · **Biome** (lint + format, NOT ESLint/Prettier) · `@xyflow/react` (React Flow) · `react-markdown` + `remark-gfm`/`remark-math` + `rehype-katex` (render agent output) · `lucide-react` (icons).

## Layout

- **`lib/graph.ts`** — the graph types + `toGraphSpec` (canvas → backend spec), `chainEdges` (rebuild the in→a1→…→aN→out spine), `RunEvent` union (must match the backend's SSE event kinds).
- **`lib/sse.ts`** — `streamRun`: POST to `/backend/api/run`, parse the SSE frame stream.
- **`components/studio/Studio.tsx`** — the canvas + inspector + run panel + eject modal. `selectedAgentId` is the single source of truth for which agent the inspector edits.
- **`components/studio/nodes.tsx`** — the React Flow node renderers. **`Markdown.tsx`** — the output renderer (markdown + KaTeX).
- **`next.config.ts`** — `output: "standalone"`, `devIndicators: false`, and the `/backend/:path*` → API rewrite.

## Conventions

- **Backend calls go through `/backend/*`** (the Next rewrite proxies to the API service) — never hardcode `localhost:8000`.
- **`RunEvent` in `lib/graph.ts` must stay in lock-step with the backend** (`apps/api/runner.py`): `agent_start` · `turn` · `tool_call` · `token` · `agent_result` · `result` · `error`. If you change one side, change the other.
- TypeScript strict — no `any` escape hatches; type the event payloads.
- No design-system bloat: Tailwind utility classes + a small set of CSS variables (`--ink`, `--hairline`, `--accent`, …). Editorial restraint — this must not look like AI slop.
- Don't reintroduce the Next.js dev badge (`devIndicators: false` stays).

## Commands

```bash
bun install
bun run dev      # studio on :3000 (needs make api in another shell, or make web from repo root)
bun run build    # production build — this is the TYPECHECK gate (tsc + static gen)
bun run lint     # biome check
bun run format   # biome format --write
```

After any studio change, run `bun run build` (it runs the TypeScript check) and `bun run lint` before claiming done. The repo-root `make web` runs the API and the studio together.
