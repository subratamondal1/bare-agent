"""Graph spec: the studio canvas serialization the control plane compiles."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AgentNodeData(BaseModel):
    label: str = Field(default="Agent")
    system_prompt: str = Field(
        default="You are a precise assistant. Use tools when they help.",
        alias="systemPrompt",
    )
    model: str = Field(default="ollama_chat/qwen3")
    max_turns: int = Field(default=8, alias="maxTurns", gt=0)
    max_tokens: int = Field(default=120_000, alias="maxTokens", gt=0)
    max_wallclock_s: float = Field(default=180.0, alias="maxWallclockS", gt=0)
    max_cost_usd: float = Field(default=0.50, alias="maxCostUsd", gt=0)

    model_config = {"populate_by_name": True}


class ToolNodeData(BaseModel):
    tool_id: str = Field(alias="toolId")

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
    name: str
    agent: AgentNodeData
    tool_ids: list[str]


def resolve(spec: GraphSpec) -> ResolvedFlow:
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


def _tool_ids_for(spec: GraphSpec, agent_id: str) -> list[str]:
    connected: set[str] = set()
    for edge in spec.edges:
        if edge.source == agent_id:
            connected.add(edge.target)
        elif edge.target == agent_id:
            connected.add(edge.source)
    tool_ids: list[str] = []
    for node in spec.nodes:
        if node.type == "tool" and node.id in connected:
            data: ToolNodeData = ToolNodeData.model_validate(node.data)
            if data.tool_id not in tool_ids:
                tool_ids.append(data.tool_id)
    return tool_ids


def resolve_chain(spec: GraphSpec) -> list[ResolvedFlow]:
    agent_nodes: list[GraphNode] = [n for n in spec.nodes if n.type == "agent"]
    if not agent_nodes:
        raise ValueError("a flow needs at least one agent node")

    agent_ids: set[str] = {n.id for n in agent_nodes}
    rank: dict[str, int] = {n.id: i for i, n in enumerate(spec.nodes)}

    successors: dict[str, list[str]] = {a: [] for a in agent_ids}
    indegree: dict[str, int] = dict.fromkeys(agent_ids, 0)
    for edge in spec.edges:
        if edge.source in agent_ids and edge.target in agent_ids:
            successors[edge.source].append(edge.target)
            indegree[edge.target] += 1

    ready: list[str] = sorted([a for a in agent_ids if indegree[a] == 0], key=lambda a: rank[a])
    ordered: list[str] = []
    while ready:
        current: str = ready.pop(0)
        ordered.append(current)
        for nxt in successors[current]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)
        ready.sort(key=lambda a: rank[a])

    if len(ordered) != len(agent_ids):
        raise ValueError("the agent graph has a cycle; loops are not supported yet")

    node_by_id: dict[str, GraphNode] = {n.id: n for n in spec.nodes}
    chain: list[ResolvedFlow] = []
    for position, agent_id in enumerate(ordered, start=1):
        agent: AgentNodeData = AgentNodeData.model_validate(node_by_id[agent_id].data)
        chain.append(
            ResolvedFlow(
                name=f"{spec.name}-{position}",
                agent=agent,
                tool_ids=_tool_ids_for(spec, agent_id),
            )
        )
    return chain
