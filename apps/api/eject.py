"""Eject-to-Python: compile a graph into a SELF-CONTAINED agent.py.

The anti-lock-in promise made executable. The generated file depends on
litellm + pydantic ONLY — it owns its loop, inlines its tools (sources are
pulled with inspect.getsource from the live catalog, so they cannot drift),
and runs with zero bare-agent dependency:

    uv run --with litellm --with pydantic agent.py "your question"
"""

from __future__ import annotations

import inspect
from typing import Any

from apps.api import catalog as _catalog
from apps.api.graph import ResolvedFlow

# Per-tool extra imports + the objects whose source gets inlined (order matters).
_TOOL_BUNDLES: dict[str, tuple[list[str], list[Any]]] = {
    "calculator": (
        ["import ast", "import operator", "from collections.abc import Callable"],
        [_catalog.CalculatorArgs, _catalog.calculator],
    ),
    "current_time": (
        ["from datetime import UTC, datetime"],
        [_catalog.CurrentTimeArgs, _catalog.current_time],
    ),
    "http_get": (
        [],  # httpx is imported lazily inside the tool body itself
        [_catalog.HttpGetArgs, _catalog.http_get],
    ),
}

# The calculator's module-level helpers, inlined ahead of its model+func.
_CALCULATOR_HELPERS: list[Any] = []


def _calculator_helper_source() -> str:
    ops_src: str = (
        "_BIN_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {\n"
        "    ast.Add: operator.add,\n    ast.Sub: operator.sub,\n"
        "    ast.Mult: operator.mul,\n    ast.Div: operator.truediv,\n"
        "    ast.FloorDiv: operator.floordiv,\n    ast.Mod: operator.mod,\n"
        "    ast.Pow: operator.pow,\n}\n"
        "_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {\n"
        "    ast.USub: operator.neg,\n    ast.UAdd: operator.pos,\n}\n"
    )
    return ops_src + "\n\n" + inspect.getsource(_catalog._safe_eval)


_LOOP_TEMPLATE: str = """
# ─── the loop: yours now, line by line ───────────────────────────────────────

TOOLS: dict[str, tuple[type[BaseModel], Any]] = {{
{tools_dict}
}}

MODEL: str = {model!r}
API_BASE: str | None = {api_base!r}
SYSTEM_PROMPT: str = {system_prompt!r}
MAX_TURNS: int = {max_turns}
MAX_COST_USD: float = {max_cost_usd}


def _tools_schema() -> list[dict[str, Any]] | None:
    schema: list[dict[str, Any]] = [
        {{
            "type": "function",
            "function": {{
                "name": name,
                "description": (func.__doc__ or "").strip(),
                "parameters": args_model.model_json_schema(),
            }},
        }}
        for name, (args_model, func) in TOOLS.items()
    ]
    return schema or None


async def run(user_input: str) -> str:
    messages: list[dict[str, Any]] = [
        {{"role": "system", "content": SYSTEM_PROMPT}},
        {{"role": "user", "content": user_input}},
    ]
    cost_usd: float = 0.0
    kwargs: dict[str, Any] = {{"api_base": API_BASE}} if API_BASE else {{}}

    for _turn in range(MAX_TURNS):
        response: Any = await litellm.acompletion(
            model=MODEL, messages=messages, tools=_tools_schema(), **kwargs
        )
        try:
            cost_usd += float(litellm.completion_cost(completion_response=response) or 0.0)
        except Exception:
            pass  # a local model has no price — genuinely $0
        if cost_usd >= MAX_COST_USD:
            return f"[stopped: cost cap ${{MAX_COST_USD}} reached]"

        message: Any = response.choices[0].message
        tool_calls: list[Any] = message.tool_calls or []
        if not tool_calls:
            return message.content or ""

        messages.append(
            {{
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {{
                        "id": call.id,
                        "type": "function",
                        "function": {{
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        }},
                    }}
                    for call in tool_calls
                ],
            }}
        )
        for call in tool_calls:
            args_model, func = TOOLS[call.function.name]
            try:
                args: BaseModel = args_model.model_validate_json(call.function.arguments or "{{}}")
                content: str = str(await func(args))
            except Exception as error:
                content = f"error: {{type(error).__name__}}: {{error}}"
            messages.append({{"role": "tool", "tool_call_id": call.id, "content": content}})

    return "[stopped: max turns reached]"


if __name__ == "__main__":
    question: str = " ".join(sys.argv[1:]) or "Introduce yourself in one sentence."
    print(asyncio.run(run(question)))
"""


def eject(flow: ResolvedFlow) -> str:
    """Render the self-contained agent.py for a resolved flow."""
    extra_imports: list[str] = []
    tool_sources: list[str] = []
    tools_dict_rows: list[str] = []

    for tool_id in flow.tool_ids:
        imports, objects = _TOOL_BUNDLES[tool_id]
        extra_imports.extend(i for i in imports if i not in extra_imports)
        if tool_id == "calculator":
            tool_sources.append(_calculator_helper_source())
        tool_sources.extend(inspect.getsource(obj) for obj in objects)
        entry: _catalog.CatalogEntry = _catalog.CATALOG[tool_id]
        tools_dict_rows.append(
            f"    {entry.func.__name__!r}: ({entry.args_model.__name__}, {entry.func.__name__}),"
        )

    is_local: bool = flow.agent.model.startswith(("ollama/", "ollama_chat/"))
    header: str = (
        f'"""{flow.name} — generated by bare-agent studio. ZERO bare-agent dependency.\n\n'
        "Run it:  uv run --with litellm --with pydantic "
        + ("--with httpx " if "http_get" in flow.tool_ids else "")
        + 'agent.py "your question"\n'
        '"""\n\n'
        "from __future__ import annotations\n\n"
        "import asyncio\nimport sys\nfrom typing import Any\n\n"
        + "\n".join(extra_imports)
        + ("\n" if extra_imports else "")
        + "\nimport litellm\nfrom pydantic import BaseModel, Field\n\n\n"
    )

    body: str = _LOOP_TEMPLATE.format(
        tools_dict="\n".join(tools_dict_rows),
        model=flow.agent.model,
        api_base="http://localhost:11434" if is_local else None,
        system_prompt=flow.agent.system_prompt,
        max_turns=flow.agent.max_turns,
        max_cost_usd=flow.agent.max_cost_usd,
    )

    return header + "\n\n".join(tool_sources) + "\n" + body
