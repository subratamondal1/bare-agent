# AGENTS.md — bare-agent (canonical agent rules — read this FIRST)

> Single source of truth for AI coding agents (Codex, Cursor, Antigravity, Windsurf, Kimi, …) and humans. **EDIT THIS FILE.** Claude Code reads `CLAUDE.md`, a one-line `@AGENTS.md` shim that imports this verbatim — no duplication.

## What this is

**bare-agent** — a framework-free agent runtime: a small library (the agent loop + tool registry + 3-axis budget + a LiteLLM gateway) you *import and call*. The productized, generalized form of the runtime in [Argus](https://github.com/subratamondal1/argus). On top of the library sits an optional **visual studio** (build agent chains on a canvas, run them live, **eject to plain Python** with zero `bare_agent` dependency).

## Repo layout (monorepo — one git repo, like Argus's `frontend/`)

- **`src/bare_agent/`** — the library. The whole product. `loop.py` · `registry.py` · `llm.py` · `budget.py` · `transcript.py` · `events.py` · `config.py` · `logging.py`.
- **`apps/api/`** — the studio control plane (FastAPI). Compiles a canvas graph to a chain (`graph.py` `resolve_chain`), runs it and streams SSE (`runner.py`), ejects it to a standalone script (`eject.py`), and the queue worker (`queue.py` + `worker.py`).
- **`apps/studio/`** — the visual builder (Next.js + React Flow). Its own toolchain — see `apps/studio/AGENTS.md`.
- **`k8s/`** — inline deploy (api + studio) and the KEDA worker plane (redis + worker).

## Two run architectures (both real, picked by `BARE_AGENT_USE_QUEUE`)

- **Inline (default):** `/api/run` executes the chain on the request and streams SSE.
- **Queue worker plane:** the API LPUSHes the run to a Redis list; worker pods BRPOP and run it; **KEDA scales workers 0→N→0** on queue depth (the same shape as Argus's searcher fan-out). bare-agent's queue is a plain Redis list, so KEDA reads `LLEN` directly — no side-marker list.

**Multi-agent chains:** a graph may hold many agent nodes wired agent→agent. `resolve_chain` topologically orders them (rejects cycles — loops are a later layer); each agent's answer feeds the next as its input. Inline, queue, and eject all run the same chain.

## ⭐ THE INVARIANT (the reason this project exists)

```
The graph/library is a CONVENIENCE, never a CAGE.
- You own main(). Nothing calls you. (Library, not framework.)
- Every prompt + response is in plain sight. No metaclass magic, no hidden DAG
  executor, no god-object to subclass, no state trapped in a framework session.
- Extensibility = COMPOSITION (pass a different llm / tools / transcript / sink),
  never configuration-of-a-closed-framework. Seams are Python Protocols, duck-typed.
- You can always EJECT to plain async Python and run it with ZERO bare_agent
  dependency.
```

If a change hides control flow or traps state inside the framework, it is wrong — revert it.

### The four seams (what you pass in, rather than configure)

| Seam | Protocol | Default | Swap it when |
|---|---|---|---|
| Model | `CompletionClient` | `LLMClient` (LiteLLM) | you talk to a provider LiteLLM doesn't cover, or you need its raw response |
| Tools | `ToolRegistry` | `@registry.tool()` | the tool lives behind a protocol → `registry.register()` with the wire schema |
| Messages | `Transcript` | `ChatCompletionsTranscript` | the provider isn't Chat-Completions-shaped (e.g. the Responses API, where one assistant turn is N+1 items) |
| Events | `EventSink` | none | you want turns, reasoning, or tool calls on a UI |

Governance is the one thing that is a value, not a seam: `Budget` (turns, tokens, wallclock,
cost, and `max_identical_calls` for the cycle guard — set it to `0` to disable the guard and
let the other axes terminate the run).

## The 8 primitives (each individually usable, not a god-object)

① tool registry (`@registry.tool()` for local tools, `registry.register()` for protocol-backed ones → JSON-schema → permission-gated dispatch, `registry.py`) · ② prompt assembly (the explicit `messages: list[dict]`, shaped by a `Transcript`, `transcript.py`) · ③ agent loop (`loop.py` — `AsyncExitStack` + 4-axis budget + termination + cycle-stop; a stateless reducer over `messages`) · ④ retry/fallback over LiteLLM (`llm.py`) · ⑤ state/memory (the serializable `messages` list; checkpoint it) · ⑥ HITL/permissions (`Approver`, allow/ask/deny) · ⑦ observability (`structlog` + `EventSink`) · ⑧ eval gate (golden replay — roadmap).

## Model: local-first, or bring your own frontier key (no lock-in)

Every LLM call goes through **LiteLLM**, so the model id picks the provider:
- **Local (default, $0, no key):** `BARE_AGENT_MODEL=ollama_chat/qwen3` (on a 32GB Mac, `qwen3:30b-a3b-thinking` is the tool-calling sweet spot). `LLMClient.from_settings()` wires the Ollama `api_base` automatically.
- **Frontier (your key):** `BARE_AGENT_MODEL=anthropic/claude-haiku-4-5` (or `openai/…`, `gemini/…`) + export that provider's key. Same loop code.

## Stack (production-locked)

Python 3.12+ · `litellm` · Pydantic v2 · `pydantic-settings` · `structlog` · `orjson` · `uv` · `ruff` · `ty` · `pytest`+`pytest-asyncio`.

## Forbidden abstractions (hard rules, every turn)

- **LLM frameworks**: NO LangChain, NO LangGraph, NO LlamaIndex, NO CrewAI, NO AutoGen. The hand-written loop IS the product.
- **Config**: NO `os.getenv()`. Only Pydantic Settings.
- **JSON**: NO stdlib `json`. Only `orjson`.
- **Logging**: NO `print()`. Only `structlog`.
- **Type checking**: NO mypy, NO pyright. Only `ty`.
- **Tool args**: a tool defined in-process (`@registry.tool()`) takes exactly one Pydantic-model argument; its docstring is the LLM description. A tool that lives behind a protocol (MCP, OpenAPI, another agent) is registered with `registry.register(...)` instead — it carries the JSON Schema that arrived over the wire and is validated by the server that owns it, never re-validated locally.

## Code style

- Type annotations on **all** variables, parameters, returns — not just signatures.
- Inline comments show realistic output / resulting state where non-obvious.
- A tool function must never crash the loop — failures come back as `ToolResult(ok=False)`.
- Successful tool output is wrapped `<untrusted_tool_output>` (prompt-injection containment).

## Commands

```bash
make ci          # lock-check → sync → format-check → lint → compile → test  (run before every push)
make test        # pytest
make demo        # run examples/quickstart.py (needs local Ollama, or set BARE_AGENT_MODEL)
make api         # the studio control plane on :8000
make web         # backend (:8000) + studio (:3000) together
make up / down   # the Docker stack (api + studio; Ollama stays on the host)
make queue-up    # Docker stack WITH the KEDA-shaped worker plane (+ redis + worker)
make help        # all targets
```

After every Python change, run `make ci` locally before claiming done. After a studio change, `cd apps/studio && bun run build` (TypeScript + Biome) — see `apps/studio/AGENTS.md`.

## Commit discipline

- Meaningful change → subject + body (WHAT / WHY / HOW). Mechanical change → subject only.
- Never `git reset --hard` / `git checkout -- .` / `git push --force` without explicit approval.
- License: MIT (this is an open showcase — maximize reads/stars/forks).
