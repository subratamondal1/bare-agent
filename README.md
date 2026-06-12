# bare-agent

**A framework-free agent runtime you can read, run, and leave.**

Most agent frameworks own your `main()`, hide control flow behind metaclasses and DAG executors, and obscure the actual prompts. `bare-agent` is the opposite: a small library (the agent loop + tool registry + a 3-axis budget + a LiteLLM gateway, ~600 readable lines) that you *import and call*. You own the loop. Every prompt is in plain sight. You can always eject to plain Python and run it with **zero `bare_agent` dependency**.

> Own the loop, not the framework. Read every line. Run it without us. Take your code when you leave.

- **Local-first, $0.** Runs fully on a local **Ollama** model — no API key, data never leaves your machine.
- **Or bring your own frontier key.** Point `BARE_AGENT_MODEL` at `anthropic/…`, `openai/…`, `gemini/…` — same loop, your choice, no lock-in.
- **No magic.** Library, not framework. Seams are Python `Protocol`s — swap the LLM, the approver, the event sink by composition.

## Install

```bash
uv add bare-agent          # or: pip install bare-agent
```

## Quickstart — a complete agent in ~30 lines

```python
import asyncio
from pydantic import BaseModel, Field
from bare_agent import AgentLoop, Budget, LLMClient, ToolRegistry, get_settings

registry = ToolRegistry()

class AddArgs(BaseModel):
    a: int = Field(description="first addend")
    b: int = Field(description="second addend")

@registry.tool()                       # the docstring becomes the LLM's tool description
async def add(args: AddArgs) -> int:
    """Add two integers and return their sum."""
    return args.a + args.b

async def main() -> None:
    settings = get_settings()          # local Ollama by default; set BARE_AGENT_MODEL for frontier
    agent = AgentLoop(
        registry=registry,
        llm=LLMClient.from_settings(settings),
        budget=Budget.from_settings(settings),
        system_prompt="You are a precise assistant. Use tools for arithmetic.",
    )
    result = await agent.run("What is 17 + 25, then add 100 to that?")
    print(result.answer)               # -> "142"
    print(result.stop_reason, result.turns, f"${result.cost_usd}")  # -> completed 3 $0.0

asyncio.run(main())
```

Run it locally for free:

```bash
ollama pull qwen3        # one-time (qwen3:30b-a3b-thinking on a 32GB Mac)
make demo                # or: uv run python examples/quickstart.py
```

## The studio — build visually, then take the code

```bash
make api      # FastAPI control plane on :8000 (compile + SSE run)
make studio   # Next.js studio on :3000
```

Open `http://localhost:3000/studio`: wire catalog tools onto the agent on a React Flow canvas, pick a model (local qwen3 at $0 or your frontier key), and **Run** — turns, tool calls and tokens stream live over SSE. **Eject to Python** compiles the graph to a self-contained `agent.py` that runs with zero `bare_agent` dependency:

```bash
uv run --with litellm --with pydantic agent.py "your question"
```

The graph is a convenience, never a cage.

## The 8 primitives (each usable on its own — not a god-object)

| # | Primitive | Where |
|---|---|---|
| ① | Tool registry — `@registry.tool()` → JSON-schema → permission-gated dispatch | `registry.py` |
| ② | Prompt assembly — the explicit, serializable `messages: list[dict]` | `loop.py` |
| ③ | Agent loop — `AsyncExitStack` + 3-axis budget + termination + cycle-stop | `loop.py` |
| ④ | Retry / fallback over LiteLLM (local Ollama **or** any frontier model) | `llm.py` |
| ⑤ | State / memory — checkpoint the `messages` list (durability for free) | `loop.py` |
| ⑥ | HITL / permissions — allow / ask / deny, an `Approver` on `ask` | `registry.py` |
| ⑦ | Observability — `structlog` + an optional `EventSink` (SSE-ready) | `events.py` |
| ⑧ | Eval gate — golden replay (roadmap) | — |

## Why a library, not a framework

The loop is a **stateless reducer** over an explicit `messages: list[dict]`. That one decision pays three ways, all for free:

- **Durability** — the list is serializable, so checkpoint it and resume after a crash.
- **Eject-to-code** — the list *is* the program; there was never a framework underneath to lift out.
- **Testability** — feed a canned `messages` list (or a fake `CompletionClient`), assert.

No metaclass magic, no hidden DAG executor, no god-object to subclass, no state trapped in a session. Extensibility is composition: `AgentLoop(llm=..., approver=..., registry=...)`.

## License

MIT © 2026 Subrata Mondal. Built as the clean, reusable extraction of [Argus](https://github.com/subratamondal1/argus)'s runtime.
