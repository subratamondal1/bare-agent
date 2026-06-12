"""Graph resolution + the eject compiler; the generated artifact must compile."""

from __future__ import annotations

from typing import Any

import pytest
from apps.api.catalog import build_registry, catalog_listing
from apps.api.eject import eject
from apps.api.graph import GraphEdge, GraphNode, GraphSpec, ResolvedFlow, resolve, resolve_chain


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
    code: str = eject(resolve_chain(_spec()))
    compile(code, "agent.py", "exec")
    assert "import litellm" in code
    assert "bare_agent" not in code
    assert "async def calculator" in code
    assert "async def current_time" in code
    assert "ollama_chat/qwen3" in code
    assert "http://localhost:11434" in code


def test_eject_without_tools_compiles_too() -> None:
    code: str = eject(resolve_chain(_spec(with_tools=False)))
    compile(code, "agent.py", "exec")
    assert "TOOLS: dict" in code


async def test_calculator_is_safe() -> None:
    from apps.api.catalog import CalculatorArgs, calculator

    assert await calculator(CalculatorArgs(expression="17 + 25")) == 42.0
    with pytest.raises(ValueError):
        await calculator(CalculatorArgs(expression="__import__('os')"))
    with pytest.raises(ValueError):
        await calculator(CalculatorArgs(expression="2 ** 9999"))


def _two_agent_spec() -> GraphSpec:
    nodes: list[GraphNode] = [
        GraphNode(id="a1", type="agent", data={"model": "ollama_chat/qwen3", "label": "Drafter"}),
        GraphNode(id="a2", type="agent", data={"model": "ollama_chat/qwen3", "label": "Reviewer"}),
        GraphNode(id="t1", type="tool", data={"toolId": "calculator"}),
    ]
    edges: list[GraphEdge] = [
        GraphEdge(id="e1", source="a1", target="a2"),
        GraphEdge(id="e2", source="t1", target="a2"),
    ]
    return GraphSpec(name="chain", nodes=nodes, edges=edges)


def test_resolve_chain_orders_agents_and_assigns_tools() -> None:
    chain: list[ResolvedFlow] = resolve_chain(_two_agent_spec())
    assert [f.agent.label for f in chain] == ["Drafter", "Reviewer"]
    assert chain[0].tool_ids == []
    assert chain[1].tool_ids == ["calculator"]


def test_resolve_chain_rejects_a_cycle() -> None:
    spec: GraphSpec = _two_agent_spec()
    spec.edges.append(GraphEdge(id="e3", source="a2", target="a1"))
    with pytest.raises(ValueError, match="cycle"):
        resolve_chain(spec)


def test_eject_two_agent_chain_compiles() -> None:
    code: str = eject(resolve_chain(_two_agent_spec()))
    namespace: dict[str, Any] = {"__name__": "ejected"}
    exec(compile(code, "agent.py", "exec"), namespace)
    agents: list[dict[str, Any]] = namespace["AGENTS"]
    assert len(agents) == 2
    assert agents[1]["tools"] == ["calculator"]
    assert "Output of the previous step" in code
