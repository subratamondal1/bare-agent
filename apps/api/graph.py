"""The graph spec: what the studio canvas serializes and the control plane compiles.

A flow is nodes + edges. v1 has exactly one agent node; tool nodes connected to
it become the agent's registry. The spec is deliberately tiny — the graph is a
CONVENIENCE over the runtime, never a second runtime.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AgentNodeData(BaseModel):
    label: str = Field(default="Agent", description="display name on the canvas")
    system_prompt: str = Field(
        default="You are a precise assistant. Use tools when they help.",
        alias="systemPrompt",
        description="the agent's system prompt",
    )
    model: str = Field(
        default="ollama_chat/qwen3",
        description="LiteLLM model id — local Ollama or any frontier provider",
    )
    max_turns: int = Field(default=8, alias="maxTurns", gt=0)
    max_tokens: int = Field(default=120_000, alias="maxTokens", gt=0)
    max_wallclock_s: float = Field(default=180.0, alias="maxWallclockS", gt=0)
    max_cost_usd: float = Field(default=0.50, alias="maxCostUsd", gt=0)

    model_config = {"populate_by_name": True}


class ToolNodeData(BaseModel):
    tool_id: str = Field(alias="toolId", description="id from the builtin tool catalog")

    model_config = {"populate_by_name": True}


class GraphNode(BaseModel):
    id: str
    type: Literal["agent", "tool", "input", "output"]
    data: dict = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str


class GraphSpec(BaseModel):
    name: str = Field(default="my-agent")
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class ResolvedFlow(BaseModel):
    """The compiled view of a graph: one agent config + its connected tool ids."""

    name: str
    agent: AgentNodeData
    tool_ids: list[str]


def resolve(spec: GraphSpec) -> ResolvedFlow:
    """Validate the graph and reduce it to (agent config, connected tools).

    Tool nodes count only when an edge connects them to the agent node —
    a dangling tool on the canvas is visible but inert, exactly like code
    you wrote but never wired in.
    """
    agents: list[GraphNode] = [n for n in spec.nodes if n.type == "agent"]
    if len(agents) != 1:
        raise ValueError(f"a flow needs exactly one agent node, found {len(agents)}")
    agent_node: GraphNode = agents[0]
    agent: AgentNodeData = AgentNodeData.model_validate(agent_node.data)

    connected: set[str] = set()
    for edge in spec.edges:
        if edge.source == agent_node.id:
            connected.add(edge.target)
        elif edge.target == agent_node.id:
            connected.add(edge.source)

    tool_ids: list[str] = []
    for node in spec.nodes:
        if node.type == "tool" and node.id in connected:
            data: ToolNodeData = ToolNodeData.model_validate(node.data)
            if data.tool_id not in tool_ids:
                tool_ids.append(data.tool_id)

    return ResolvedFlow(name=spec.name, agent=agent, tool_ids=tool_ids)
