import type { Edge, Node } from "@xyflow/react";

export type AgentData = {
  label: string;
  systemPrompt: string;
  model: string;
  maxTurns: number;
  maxCostUsd: number;
  [key: string]: unknown;
};

export type ToolData = {
  toolId: string;
  summary: string;
  [key: string]: unknown;
};

export type IOData = {
  label: string;
  [key: string]: unknown;
};

export type StudioNode = Node<AgentData | ToolData | IOData>;

export type CatalogTool = { toolId: string; summary: string; description: string };

export type StepResult = {
  answer: string;
  stopReason: string;
  turns: number;
  tokens: number;
  costUsd: number;
};

export type RunEvent =
  | { kind: "agent_start"; data: { index: number; label: string; model: string } }
  | { kind: "turn"; data: { n: number; tool_calls: number; cost_usd: number } }
  | { kind: "tool_call"; data: { name: string; ok: boolean } }
  | { kind: "token"; data: { text: string } }
  | { kind: "agent_result"; data: { index: number } & StepResult }
  | { kind: "result"; data: StepResult }
  | { kind: "error"; data: { message: string } };

export const MODEL_PRESETS: { id: string; label: string; local: boolean }[] = [
  { id: "ollama_chat/qwen3", label: "qwen3 · local · $0", local: true },
  {
    id: "ollama_chat/qwen3:30b-a3b-thinking",
    label: "qwen3-30b-a3b-thinking · local 32GB · $0",
    local: true,
  },
  { id: "openai/gpt-5.4-mini", label: "gpt-5.4-mini · OpenAI key", local: false },
  { id: "anthropic/claude-haiku-4-5", label: "claude-haiku-4.5 · Anthropic key", local: false },
];

export const DEFAULT_AGENT: AgentData = {
  label: "Agent",
  systemPrompt: "You are a precise assistant. Use tools when they help.",
  model: "ollama_chat/qwen3",
  maxTurns: 8,
  maxCostUsd: 0.5,
};

export function initialNodes(): StudioNode[] {
  return [
    { id: "in", type: "io", position: { x: 40, y: 180 }, data: { label: "Input" } },
    {
      id: "agent-1",
      type: "agent",
      position: { x: 220, y: 130 },
      data: { ...DEFAULT_AGENT, label: "Agent 1" },
    },
    { id: "out", type: "io", position: { x: 560, y: 180 }, data: { label: "Output" } },
  ];
}

export function initialEdges(): Edge[] {
  return [
    { id: "e-in", source: "in", target: "agent-1", animated: true },
    { id: "e-agent-1-out", source: "agent-1", target: "out", animated: true },
  ];
}

export function agentIdsInOrder(nodes: StudioNode[]): string[] {
  return nodes.filter((n) => n.type === "agent").map((n) => n.id);
}

export function nextAgentNumber(nodes: StudioNode[]): number {
  const used: number[] = agentIdsInOrder(nodes).map((id) => Number(id.split("-")[1]) || 0);
  return Math.max(0, ...used) + 1;
}

/** Rebuild the structural spine in→a1→a2→…→aN→out, preserving tool→agent edges. */
export function chainEdges(agentIds: string[], toolEdges: Edge[]): Edge[] {
  const spine: Edge[] = [];
  if (agentIds.length > 0) {
    spine.push({ id: "e-in", source: "in", target: agentIds[0], animated: true });
    for (let i = 0; i < agentIds.length - 1; i += 1) {
      spine.push({
        id: `e-${agentIds[i]}-${agentIds[i + 1]}`,
        source: agentIds[i],
        target: agentIds[i + 1],
        animated: true,
      });
    }
    const last: string = agentIds[agentIds.length - 1];
    spine.push({ id: `e-${last}-out`, source: last, target: "out", animated: true });
  }
  return [...spine, ...toolEdges];
}

export function toGraphSpec(name: string, nodes: StudioNode[], edges: Edge[]) {
  return {
    name,
    nodes: nodes.map((n) => ({
      id: n.id,
      type: n.type === "io" ? (n.id === "in" ? "input" : "output") : (n.type ?? "input"),
      data: n.data,
    })),
    edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target })),
  };
}
