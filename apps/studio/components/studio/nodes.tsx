"use client";

import { Handle, type NodeProps, Position } from "@xyflow/react";
import { Bot, CircleDot, Wrench } from "lucide-react";
import type { AgentData, IOData, ToolData } from "@/lib/graph";

export function AgentNode({ data }: NodeProps) {
  const agent = data as AgentData & { selected?: boolean };
  return (
    <div
      className={`w-60 rounded-xl border-2 bg-white shadow-[4px_4px_0_rgba(22,24,29,0.85)] transition-colors ${agent.selected ? "border-accent ring-2 ring-accent/30" : "border-ink"}`}
    >
      <Handle type="target" position={Position.Left} />
      <div className="flex items-center gap-2 border-b border-hairline px-3 py-2">
        <Bot size={15} className="text-accent" />
        <span className="text-sm font-semibold">{agent.label}</span>
      </div>
      <div className="space-y-1 px-3 py-2 text-[11px] text-ink-soft">
        <p className="truncate font-[family-name:var(--font-mono)]">{agent.model}</p>
        <p className="line-clamp-2">{agent.systemPrompt}</p>
        <p>
          ≤{agent.maxTurns} turns · ≤${agent.maxCostUsd}
        </p>
      </div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

export function ToolNode({ data }: NodeProps) {
  const tool = data as ToolData;
  return (
    <div className="w-44 rounded-lg border border-hairline bg-white px-3 py-2 shadow-sm">
      <Handle type="source" position={Position.Top} />
      <div className="flex items-center gap-2">
        <Wrench size={13} className="text-ok" />
        <span className="text-xs font-semibold font-[family-name:var(--font-mono)]">
          {tool.toolId}
        </span>
      </div>
      <p className="mt-1 line-clamp-2 text-[10px] text-ink-soft">{tool.summary}</p>
    </div>
  );
}

export function IONode({ data, id }: NodeProps) {
  const io = data as IOData;
  return (
    <div className="rounded-full border border-hairline bg-white px-4 py-1.5 text-xs font-medium text-ink-soft">
      {id === "in" ? null : <Handle type="target" position={Position.Left} />}
      <span className="inline-flex items-center gap-1.5">
        <CircleDot size={11} className="text-accent" />
        {io.label}
      </span>
      {id === "in" ? <Handle type="source" position={Position.Right} /> : null}
    </div>
  );
}

export const nodeTypes = { agent: AgentNode, tool: ToolNode, io: IONode };
