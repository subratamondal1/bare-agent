# AGENTS.md — bare-agent (canonical agent rules — read this FIRST)

> Single source of truth for AI coding agents (Codex, Cursor, Antigravity, Windsurf, Kimi, …) and humans. **EDIT THIS FILE.** Claude Code reads `CLAUDE.md`, a one-line `@AGENTS.md` shim that imports this verbatim — no duplication.

## What this is

**bare-agent** — a framework-free agent runtime: a small library (the agent loop + tool registry + 3-axis budget + a LiteLLM gateway) you *import and call*. The productized, generalized form of the runtime in [Argus](https://github.com/subratamondal1/argus).

## ⭐ THE INVARIANT (the reason this project exists)

```
The graph/library is a CONVENIENCE, never a CAGE.
- You own main(). Nothing calls you. (Library, not framework.)
- Every prompt + response is in plain sight. No metaclass magic, no hidden DAG
  executor, no god-object to subclass, no state trapped in a framework session.
- Extensibility = COMPOSITION (pass a different llm / approver / sink), never
  configuration-of-a-closed-framework. Seams are Python Protocols, duck-typed.
- You can always EJECT to plain async Python and run it with ZERO bare_agent
  dependency.
```

If a change hides control flow or traps state inside the framework, it is wrong — revert it.

## The 8 primitives (each individually usable, not a god-object)

① tool registry (`@registry.tool()` → JSON-schema → permission-gated dispatch, `registry.py`) · ② prompt assembly (the explicit `messages: list[dict]`) · ③ agent loop (`loop.py` — `AsyncExitStack` + 3-axis budget + termination + cycle-stop; a stateless reducer over `messages`) · ④ retry/fallback over LiteLLM (`llm.py`) · ⑤ state/memory (the serializable `messages` list; checkpoint it) · ⑥ HITL/permissions (`Approver`, allow/ask/deny) · ⑦ observability (`structlog` + `EventSink`) · ⑧ eval gate (golden replay — roadmap).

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
- **Tool args**: every tool takes exactly one Pydantic-model argument; its docstring is the LLM description.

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
make help        # all targets
```

After every change, run `make ci` locally before claiming done.

## Commit discipline

- Meaningful change → subject + body (WHAT / WHY / HOW). Mechanical change → subject only.
- Never `git reset --hard` / `git checkout -- .` / `git push --force` without explicit approval.
- License: MIT (this is an open showcase — maximize reads/stars/forks).
