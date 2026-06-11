"""Graph resolution + the eject compiler. The load-bearing assertion: the
generated agent.py must itself compile — the eject promise, machine-checked."""

from __future__ import annotations

import pytest
from apps.api.catalog import build_registry, catalog_listing
from apps.api.eject import eject
from apps.api.graph import GraphEdge, GraphNode, GraphSpec, ResolvedFlow, resolve


def _spec(*, with_tools: bool = True) -> GraphSpec:
    nodes: list[GraphNode] = [
        GraphNode(id="in", type="input"),
        GraphNode(
            id="agent",
            type="agent",
            data={"systemPrompt": "Be terse.", "model": "ollama_chat/qwen3", "maxTurns": 4},
        ),
        GraphNode(id="out", type="output"),
    ]
    edges: list[GraphEdge] = [
        GraphEdge(id="e1", source="in", target="agent"),
        GraphEdge(id="e2", source="agent", target="out"),
    ]
    if with_tools:
        nodes.append(GraphNode(id="t1", type="tool", data={"toolId": "calculator"}))
        nodes.append(GraphNode(id="t2", type="tool", data={"toolId": "current_time"}))
        edges.append(GraphEdge(id="e3", source="t1", target="agent"))
        edges.append(GraphEdge(id="e4", source="t2", target="agent"))
    return GraphSpec(name="demo", nodes=nodes, edges=edges)


def test_resolve_collects_connected_tools_only() -> None:
    spec: GraphSpec = _spec()
    # a dangling tool (no edge) must be ignored
    spec.nodes.append(GraphNode(id="t3", type="tool", data={"toolId": "http_get"}))
    flow: ResolvedFlow = resolve(spec)
    assert flow.tool_ids == ["calculator", "current_time"]
    assert flow.agent.system_prompt == "Be terse."
    assert flow.agent.max_turns == 4


def test_resolve_requires_exactly_one_agent() -> None:
    spec: GraphSpec = _spec()
    spec.nodes = [n for n in spec.nodes if n.type != "agent"]
    with pytest.raises(ValueError, match="exactly one agent"):
        resolve(spec)


def test_build_registry_from_tool_ids() -> None:
    registry = build_registry(["calculator", "current_time"])
    assert set(registry.names()) == {"calculator", "current_time"}
    schema: list[dict] = registry.schema()
    assert len(schema) == 2


def test_catalog_listing_shapes() -> None:
    listing: list[dict[str, str]] = catalog_listing()
    assert {e["toolId"] for e in listing} == {"calculator", "current_time", "http_get"}
    assert all(e["description"] for e in listing)


def test_eject_generates_code_that_compiles() -> None:
    flow: ResolvedFlow = resolve(_spec())
    code: str = eject(flow)
    # the promise, machine-checked: the artifact is valid standalone Python
    compile(code, "agent.py", "exec")
    assert "import litellm" in code
    assert "bare_agent" not in code  # ZERO bare-agent dependency
    assert "async def calculator" in code  # tools inlined from live sources
    assert "async def current_time" in code
    assert "ollama_chat/qwen3" in code
    assert "http://localhost:11434" in code  # local model gets its api_base


def test_eject_without_tools_compiles_too() -> None:
    flow: ResolvedFlow = resolve(_spec(with_tools=False))
    code: str = eject(flow)
    compile(code, "agent.py", "exec")
    assert "TOOLS: dict" in code


async def test_calculator_is_safe() -> None:
    from apps.api.catalog import CalculatorArgs, calculator

    assert await calculator(CalculatorArgs(expression="17 + 25")) == 42.0
    with pytest.raises(ValueError):
        await calculator(CalculatorArgs(expression="__import__('os')"))
    with pytest.raises(ValueError):
        await calculator(CalculatorArgs(expression="2 ** 9999"))
