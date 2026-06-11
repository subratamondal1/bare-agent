"""The builtin demo-tool catalog: safe, dependency-light tools the studio offers.

Each entry registers into a FRESH ToolRegistry per run (no shared mutable state
across requests). The catalog also carries the tool's SOURCE SNIPPET so the
eject artifact can inline it — the generated agent.py owns its tools the same
way it owns its loop.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from bare_agent import ToolRegistry

# ─── calculator ──────────────────────────────────────────────────────────────

_BIN_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval(node: ast.expr) -> float:
    """AST-walk arithmetic only — no names, no calls, no attribute access."""
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left: float = _safe_eval(node.left)
        right: float = _safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 64:
            raise ValueError("exponent too large")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"unsupported expression: {ast.dump(node)[:60]}")


class CalculatorArgs(BaseModel):
    expression: str = Field(description="arithmetic expression, e.g. '17 + 25' or '(3.5*2)**2'")


async def calculator(args: CalculatorArgs) -> float:
    """Evaluate an arithmetic expression (+ - * / // % **, parentheses) and return the number."""
    tree: ast.Expression = ast.parse(args.expression, mode="eval")
    return _safe_eval(tree.body)


# ─── current_time ────────────────────────────────────────────────────────────


class CurrentTimeArgs(BaseModel):
    timezone_note: str = Field(
        default="UTC", description="informational only; the result is always UTC"
    )


async def current_time(args: CurrentTimeArgs) -> str:
    """Return the current date and time in UTC (ISO 8601)."""
    return datetime.now(UTC).isoformat(timespec="seconds")


# ─── http_get ────────────────────────────────────────────────────────────────


class HttpGetArgs(BaseModel):
    url: str = Field(description="http(s) URL to fetch")


async def http_get(args: HttpGetArgs) -> str:
    """Fetch a URL over HTTP GET and return the first 4000 characters of the body."""
    import httpx  # lazy: only the api extra ships httpx

    if not args.url.startswith(("http://", "https://")):
        raise ValueError("only http(s) URLs are allowed")
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
        response: httpx.Response = await client.get(args.url)
        return response.text[:4000]


# ─── the catalog ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class CatalogEntry:
    tool_id: str
    func: Any
    args_model: type[BaseModel]
    summary: str


CATALOG: dict[str, CatalogEntry] = {
    "calculator": CatalogEntry(
        tool_id="calculator",
        func=calculator,
        args_model=CalculatorArgs,
        summary="Safe arithmetic — AST-walked, no eval()",
    ),
    "current_time": CatalogEntry(
        tool_id="current_time",
        func=current_time,
        args_model=CurrentTimeArgs,
        summary="Current UTC date-time (ISO 8601)",
    ),
    "http_get": CatalogEntry(
        tool_id="http_get",
        func=http_get,
        args_model=HttpGetArgs,
        summary="Fetch a URL, return the first 4000 chars",
    ),
}


def build_registry(tool_ids: list[str]) -> ToolRegistry:
    """A FRESH registry per run, holding exactly the graph's connected tools."""
    registry: ToolRegistry = ToolRegistry()
    for tool_id in tool_ids:
        entry: CatalogEntry | None = CATALOG.get(tool_id)
        if entry is None:
            raise ValueError(f"unknown tool id: {tool_id!r}")
        registry.tool()(entry.func)
    return registry


def catalog_listing() -> list[dict[str, str]]:
    return [
        {"toolId": e.tool_id, "summary": e.summary, "description": e.func.__doc__ or ""}
        for e in CATALOG.values()
    ]
