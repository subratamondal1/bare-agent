"""Compile a resolved chain into a self-contained agent.py (litellm + pydantic only)."""

from __future__ import annotations

import inspect
from typing import Any

from apps.api import catalog as _catalog
from apps.api.graph import ResolvedFlow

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
        [],
        [_catalog.HttpGetArgs, _catalog.http_get],
    ),
}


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


_STATIC: str = """

def _schema(tools: dict[str, tuple[type[BaseModel], Any]]) -> list[dict[str, Any]] | None:
    schema: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": (func.__doc__ or "").strip(),
                "parameters": args_model.model_json_schema(),
            },
        }
        for name, (args_model, func) in tools.items()
    ]
    return schema or None


async def _run_agent(agent: dict[str, Any], user_input: str) -> str:
    tools: dict[str, tuple[type[BaseModel], Any]] = {n: TOOLS[n] for n in agent["tools"]}
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": agent["system_prompt"]},
        {"role": "user", "content": user_input},
    ]
    cost_usd: float = 0.0
    kwargs: dict[str, Any] = {"api_base": agent["api_base"]} if agent["api_base"] else {}

    for _turn in range(agent["max_turns"]):
        response: Any = await litellm.acompletion(
            model=agent["model"], messages=messages, tools=_schema(tools), **kwargs
        )
        try:
            cost_usd += float(litellm.completion_cost(completion_response=response) or 0.0)
        except Exception:
            pass
        if cost_usd >= agent["max_cost_usd"]:
            return f"[stopped: cost cap ${agent['max_cost_usd']} reached]"

        message: Any = response.choices[0].message
        tool_calls: list[Any] = message.tool_calls or []
        if not tool_calls:
            return message.content or ""

        messages.append(
            {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in tool_calls
                ],
            }
        )
        for call in tool_calls:
            args_model, func = tools[call.function.name]
            try:
                args: BaseModel = args_model.model_validate_json(call.function.arguments or "{}")
                content: str = str(await func(args))
            except Exception as error:
                content = f"error: {type(error).__name__}: {error}"
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

    return "[stopped: max turns reached]"


async def run(user_input: str) -> str:
    step_input: str = user_input
    answer: str = ""
    for agent in AGENTS:
        answer = await _run_agent(agent, step_input)
        step_input = f"{user_input}\\n\\nOutput of the previous step:\\n{answer}"
    return answer


if __name__ == "__main__":
    question: str = " ".join(sys.argv[1:]) or "Introduce yourself in one sentence."
    print(asyncio.run(run(question)))
"""


def _agents_literal(chain: list[ResolvedFlow]) -> str:
    rows: list[str] = []
    for flow in chain:
        is_local: bool = flow.agent.model.startswith(("ollama/", "ollama_chat/"))
        api_base: str | None = "http://localhost:11434" if is_local else None
        rows.append(
            "    {\n"
            f'        "model": {flow.agent.model!r},\n'
            f'        "system_prompt": {flow.agent.system_prompt!r},\n'
            f'        "max_turns": {flow.agent.max_turns},\n'
            f'        "max_cost_usd": {flow.agent.max_cost_usd},\n'
            f'        "tools": {flow.tool_ids!r},\n'
            f'        "api_base": {api_base!r},\n'
            "    },"
        )
    return "AGENTS: list[dict[str, Any]] = [\n" + "\n".join(rows) + "\n]\n"


def eject(chain: list[ResolvedFlow]) -> str:
    tool_ids: list[str] = []
    for flow in chain:
        for tool_id in flow.tool_ids:
            if tool_id not in tool_ids:
                tool_ids.append(tool_id)

    extra_imports: list[str] = []
    tool_sources: list[str] = []
    tools_rows: list[str] = []
    for tool_id in tool_ids:
        imports, objects = _TOOL_BUNDLES[tool_id]
        extra_imports.extend(i for i in imports if i not in extra_imports)
        if tool_id == "calculator":
            tool_sources.append(_calculator_helper_source())
        tool_sources.extend(inspect.getsource(obj) for obj in objects)
        entry: _catalog.CatalogEntry = _catalog.CATALOG[tool_id]
        tools_rows.append(
            f"    {entry.func.__name__!r}: ({entry.args_model.__name__}, {entry.func.__name__}),"
        )

    name: str = chain[0].name.rsplit("-", 1)[0] if chain else "agent"
    multi: bool = len(chain) > 1
    header: str = (
        f'"""{name} — generated by bare-agent studio. Zero bare-agent dependency.\n\n'
        + (f"A {len(chain)}-agent chain; each step's answer feeds the next.\n\n" if multi else "")
        + "Run:  uv run --with litellm --with pydantic "
        + ("--with httpx " if "http_get" in tool_ids else "")
        + 'agent.py "your question"\n'
        '"""\n\n'
        "from __future__ import annotations\n\n"
        "import asyncio\nimport sys\nfrom typing import Any\n\n"
        + "\n".join(extra_imports)
        + ("\n" if extra_imports else "")
        + "\nimport litellm\nfrom pydantic import BaseModel, Field\n\n\n"
    )

    tools_dict: str = (
        "TOOLS: dict[str, tuple[type[BaseModel], Any]] = {\n" + "\n".join(tools_rows) + "\n}\n"
    )

    return (
        header
        + "\n\n".join(tool_sources)
        + ("\n\n\n" if tool_sources else "")
        + tools_dict
        + "\n"
        + _agents_literal(chain)
        + _STATIC
    )
