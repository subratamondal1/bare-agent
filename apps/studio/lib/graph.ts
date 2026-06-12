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

export type RunEvent =
  | { kind: "start"; data: { model: string; tools: string[] } }
  | { kind: "turn"; data: { n: number; tool_calls: number; cost_usd: number } }
  | { kind: "tool_call"; data: { name: string; ok: boolean } }
  | { kind: "token"; data: { text: string } }
  | {
      kind: "result";
      data: { answer: string; stopReason: string; turns: number; tokens: number; costUsd: number };
    }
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
    { id: "in", type: "io", position: { x: 40, y: 170 }, data: { label: "Input" } },
    { id: "agent", type: "agent", position: { x: 240, y: 120 }, data: { ...DEFAULT_AGENT } },
    { id: "out", type: "io", position: { x: 560, y: 170 }, data: { label: "Output" } },
  ];
}

export function initialEdges(): Edge[] {
  return [
    { id: "e-in", source: "in", target: "agent", animated: true },
    { id: "e-out", source: "agent", target: "out", animated: true },
  ];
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
