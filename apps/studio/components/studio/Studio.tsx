"use client";

import {
  addEdge,
  Background,
  type Connection,
  Controls,
  type Edge,
  ReactFlow,
  useEdgesState,
  useNodesState,
} from "@xyflow/react";
import { Code2, Download, Loader2, Play, Plus, Square, Trash2, Wrench, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  type AgentData,
  agentIdsInOrder,
  type CatalogTool,
  chainEdges,
  DEFAULT_AGENT,
  initialEdges,
  initialNodes,
  MODEL_PRESETS,
  nextAgentNumber,
  type RunEvent,
  type StepResult,
  type StudioNode,
  toGraphSpec,
} from "@/lib/graph";
import { streamRun } from "@/lib/sse";
import { Markdown } from "./Markdown";
import { nodeTypes } from "./nodes";

type RunState = "idle" | "running";

type LogRowInput =
  | { type: "turn"; n: number; toolCalls: number; costUsd: number }
  | { type: "tool_call"; name: string; ok: boolean }
  | { type: "error"; message: string };

type LogRow = LogRowInput & { id: number };

type AgentSection = {
  index: number;
  label: string;
  model: string;
  logs: LogRow[];
  streamText: string;
  result: StepResult | null;
};

const DEMO_INPUT =
  "A training cluster runs 512 GPUs at 700W each for 21 days straight. " +
  "At $0.14 per kWh, what does the electricity cost? " +
  "Then, if the run wastes 8% of that to idle time, how many dollars are wasted? " +
  "Use the calculator and show the steps.";

export default function Studio() {
  const [nodes, setNodes, onNodesChange] = useNodesState<StudioNode>(initialNodes());
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(initialEdges());
  const [selectedAgentId, setSelectedAgentId] = useState<string>("agent-1");
  const [catalog, setCatalog] = useState<CatalogTool[]>([]);
  const [input, setInput] = useState<string>(DEMO_INPUT);
  const [runState, setRunState] = useState<RunState>("idle");
  const [sections, setSections] = useState<AgentSection[]>([]);
  const [ejected, setEjected] = useState<{ filename: string; code: string } | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const logSeq = useRef<number>(0);

  useEffect(() => {
    fetch("/backend/api/tools")
      .then((r) => (r.ok ? r.json() : []))
      .then((tools: CatalogTool[]) => setCatalog(tools))
      .catch(() => setCatalog([]));
  }, []);

  const agentNodes: StudioNode[] = nodes.filter((n) => n.type === "agent");
  const selectedNode: StudioNode | undefined = nodes.find((n) => n.id === selectedAgentId);
  const agent: AgentData = (selectedNode?.data as AgentData) ?? DEFAULT_AGENT;

  const displayNodes: StudioNode[] = useMemo(
    () =>
      nodes.map((n) =>
        n.type === "agent" ? { ...n, data: { ...n.data, selected: n.id === selectedAgentId } } : n,
      ),
    [nodes, selectedAgentId],
  );

  const updateAgent = useCallback(
    (patch: Partial<AgentData>) => {
      setNodes((current) =>
        current.map((n) =>
          n.id === selectedAgentId ? { ...n, data: { ...n.data, ...patch } } : n,
        ),
      );
    },
    [setNodes, selectedAgentId],
  );

  const addAgent = useCallback(() => {
    const ids: string[] = agentIdsInOrder(nodes);
    const seq: number = nextAgentNumber(nodes);
    const newId = `agent-${seq}`;
    const last: StudioNode | undefined = nodes.find((n) => n.id === ids[ids.length - 1]);
    const position = { x: (last?.position.x ?? 220) + 280, y: last?.position.y ?? 130 };
    const newNode: StudioNode = {
      id: newId,
      type: "agent",
      position,
      data: { ...DEFAULT_AGENT, label: `Agent ${seq}` },
    };
    const toolEdges: Edge[] = edges.filter((e) => e.source.startsWith("tool-"));
    setNodes((current) => [...current, newNode]);
    setEdges(chainEdges([...ids, newId], toolEdges));
    setSelectedAgentId(newId);
  }, [nodes, edges, setNodes, setEdges]);

  const removeAgent = useCallback(() => {
    const ids: string[] = agentIdsInOrder(nodes);
    if (ids.length <= 1) return;
    const remaining: string[] = ids.filter((id) => id !== selectedAgentId);
    const toolEdges: Edge[] = edges.filter(
      (e) => e.source.startsWith("tool-") && remaining.includes(e.target),
    );
    const keptToolNodes = new Set<string>(toolEdges.map((e) => e.source));
    setNodes((current) =>
      current.filter(
        (n) => n.id !== selectedAgentId && (n.type !== "tool" || keptToolNodes.has(n.id)),
      ),
    );
    setEdges(chainEdges(remaining, toolEdges));
    setSelectedAgentId(remaining[remaining.length - 1]);
  }, [nodes, edges, selectedAgentId, setNodes, setEdges]);

  const onNodeClick = useCallback((_: unknown, node: StudioNode) => {
    if (node.type === "agent") setSelectedAgentId(node.id);
  }, []);

  const enabledToolIds: string[] = edges
    .filter((e) => e.target === selectedAgentId && e.source.startsWith("tool-"))
    .map((e) => e.source.slice(5));

  const toggleTool = useCallback(
    (tool: CatalogTool) => {
      const nodeId = `tool-${tool.toolId}`;
      const edgeId = `e-${nodeId}-${selectedAgentId}`;
      const wired: boolean = edges.some((e) => e.id === edgeId);
      if (wired) {
        const remainingEdges: Edge[] = edges.filter((e) => e.id !== edgeId);
        setEdges(remainingEdges);
        if (!remainingEdges.some((e) => e.source === nodeId)) {
          setNodes((current) => current.filter((n) => n.id !== nodeId));
        }
        return;
      }
      const count: number = nodes.filter((n) => n.type === "tool").length;
      setNodes((current) =>
        current.some((n) => n.id === nodeId)
          ? current
          : [
              ...current,
              {
                id: nodeId,
                type: "tool",
                position: { x: 200 + count * 190, y: 360 },
                data: { toolId: tool.toolId, summary: tool.summary },
              },
            ],
      );
      setEdges((current) => [
        ...current,
        { id: edgeId, source: nodeId, target: selectedAgentId, animated: true },
      ]);
    },
    [nodes, edges, selectedAgentId, setNodes, setEdges],
  );

  const onConnect = useCallback(
    (connection: Connection) => setEdges((current) => addEdge(connection, current)),
    [setEdges],
  );

  const patchLast = useCallback((fn: (s: AgentSection) => AgentSection) => {
    setSections((prev) =>
      prev.length === 0 ? prev : prev.map((s, i) => (i === prev.length - 1 ? fn(s) : s)),
    );
  }, []);

  const run = useCallback(async () => {
    if (runState === "running") {
      abortRef.current?.abort();
      setRunState("idle");
      return;
    }
    setSections([]);
    setRunState("running");
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await streamRun(
        { graph: toGraphSpec("studio-flow", nodes, edges), userInput: input },
        (event: RunEvent) => {
          if (event.kind === "agent_start") {
            setSections((prev) => [
              ...prev,
              {
                index: event.data.index,
                label: event.data.label,
                model: event.data.model,
                logs: [],
                streamText: "",
                result: null,
              },
            ]);
          } else if (event.kind === "turn") {
            logSeq.current += 1;
            const row: LogRow = {
              type: "turn",
              n: event.data.n,
              toolCalls: event.data.tool_calls,
              costUsd: event.data.cost_usd,
              id: logSeq.current,
            };
            patchLast((s) => ({ ...s, logs: [...s.logs, row] }));
          } else if (event.kind === "tool_call") {
            logSeq.current += 1;
            const row: LogRow = {
              type: "tool_call",
              name: event.data.name,
              ok: event.data.ok,
              id: logSeq.current,
            };
            patchLast((s) => ({ ...s, logs: [...s.logs, row] }));
          } else if (event.kind === "token") {
            patchLast((s) => ({ ...s, streamText: s.streamText + event.data.text }));
          } else if (event.kind === "agent_result") {
            const { index: _index, ...result } = event.data;
            patchLast((s) => ({ ...s, result }));
          } else if (event.kind === "error") {
            logSeq.current += 1;
            const row: LogRow = { type: "error", message: event.data.message, id: logSeq.current };
            patchLast((s) => ({ ...s, logs: [...s.logs, row] }));
          }
        },
        controller.signal,
      );
    } catch (error) {
      if (!controller.signal.aborted) {
        logSeq.current += 1;
        const row: LogRow = { type: "error", message: String(error), id: logSeq.current };
        patchLast((s) => ({ ...s, logs: [...s.logs, row] }));
      }
    } finally {
      setRunState("idle");
    }
  }, [runState, nodes, edges, input, patchLast]);

  const eject = useCallback(async () => {
    const response: Response = await fetch("/backend/api/compile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ graph: toGraphSpec("studio-flow", nodes, edges) }),
    });
    if (!response.ok) return;
    const payload: { filename: string; code: string } = await response.json();
    setEjected(payload);
  }, [nodes, edges]);

  const downloadEjected = useCallback(() => {
    if (!ejected) return;
    const blob = new Blob([ejected.code], { type: "text/x-python" });
    const url: string = URL.createObjectURL(blob);
    const anchor: HTMLAnchorElement = document.createElement("a");
    anchor.href = url;
    anchor.download = ejected.filename;
    anchor.click();
    URL.revokeObjectURL(url);
  }, [ejected]);

  const total = sections.reduce(
    (a, s) => ({
      tokens: a.tokens + (s.result?.tokens ?? 0),
      cost: a.cost + (s.result?.costUsd ?? 0),
    }),
    { tokens: 0, cost: 0 },
  );

  return (
    <div className="flex h-screen flex-col">
      <header className="flex items-center justify-between border-b border-hairline bg-white px-5 py-3">
        <div className="flex items-baseline gap-3">
          <Link href="/" className="font-bold tracking-tight">
            bare-agent
          </Link>
          <span className="text-xs text-ink-soft">
            studio — chain agents, watch them run, eject to plain Python
          </span>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={eject}
            className="inline-flex items-center gap-1.5 rounded-lg border border-hairline px-3 py-1.5 text-sm font-medium transition-colors hover:border-ink"
          >
            <Code2 size={14} /> Eject to Python
          </button>
          <button
            type="button"
            onClick={run}
            className="inline-flex items-center gap-1.5 rounded-lg bg-ink px-4 py-1.5 text-sm font-medium text-white transition-opacity hover:opacity-85"
          >
            {runState === "running" ? (
              <>
                <Square size={13} /> Stop
              </>
            ) : (
              <>
                <Play size={13} /> Run
              </>
            )}
          </button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <aside className="w-72 shrink-0 space-y-5 overflow-y-auto border-r border-hairline bg-white p-4">
          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-semibold text-ink-soft">
                Agents — each feeds the next
              </span>
              <button
                type="button"
                onClick={addAgent}
                className="inline-flex items-center gap-1 rounded-md border border-hairline px-1.5 py-0.5 text-[11px] font-medium transition-colors hover:border-ink"
              >
                <Plus size={11} /> Add
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {agentNodes.map((n, i) => {
                const data = n.data as AgentData;
                const active: boolean = n.id === selectedAgentId;
                return (
                  <button
                    type="button"
                    key={n.id}
                    onClick={() => setSelectedAgentId(n.id)}
                    className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${active ? "bg-ink text-white" : "border border-hairline hover:border-ink"}`}
                  >
                    {i + 1}. {data.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="space-y-4 border-t border-hairline pt-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold">Editing · {agent.label}</span>
              {agentNodes.length > 1 && (
                <button
                  type="button"
                  onClick={removeAgent}
                  className="inline-flex items-center gap-1 text-[11px] text-err transition-opacity hover:opacity-70"
                >
                  <Trash2 size={11} /> Remove
                </button>
              )}
            </div>

            <div>
              <label htmlFor="label" className="mb-1 block text-xs font-semibold text-ink-soft">
                Name
              </label>
              <input
                id="label"
                value={agent.label}
                onChange={(e) => updateAgent({ label: e.target.value })}
                className="w-full rounded-lg border border-hairline px-2 py-1.5 text-sm"
              />
            </div>

            <div>
              <label htmlFor="model" className="mb-1 block text-xs font-semibold text-ink-soft">
                Model — local $0 or your frontier key
              </label>
              <select
                id="model"
                value={agent.model}
                onChange={(e) => updateAgent({ model: e.target.value })}
                className="w-full rounded-lg border border-hairline bg-white px-2 py-1.5 text-sm"
              >
                {MODEL_PRESETS.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="prompt" className="mb-1 block text-xs font-semibold text-ink-soft">
                System prompt
              </label>
              <textarea
                id="prompt"
                value={agent.systemPrompt}
                onChange={(e) => updateAgent({ systemPrompt: e.target.value })}
                rows={4}
                className="w-full rounded-lg border border-hairline px-2 py-1.5 text-sm"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="turns" className="mb-1 block text-xs font-semibold text-ink-soft">
                  Max turns
                </label>
                <input
                  id="turns"
                  type="number"
                  min={1}
                  max={32}
                  value={agent.maxTurns}
                  onChange={(e) => updateAgent({ maxTurns: Number(e.target.value) || 8 })}
                  className="w-full rounded-lg border border-hairline px-2 py-1.5 text-sm"
                />
              </div>
              <div>
                <label htmlFor="cost" className="mb-1 block text-xs font-semibold text-ink-soft">
                  Cost cap $
                </label>
                <input
                  id="cost"
                  type="number"
                  step={0.1}
                  min={0.1}
                  value={agent.maxCostUsd}
                  onChange={(e) => updateAgent({ maxCostUsd: Number(e.target.value) || 0.5 })}
                  className="w-full rounded-lg border border-hairline px-2 py-1.5 text-sm"
                />
              </div>
            </div>

            <div>
              <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-ink-soft">
                <Wrench size={12} /> Tools — wired into {agent.label}
              </p>
              <div className="space-y-2">
                {catalog.length === 0 ? (
                  <p className="text-xs text-ink-soft">
                    Catalog unavailable — is the API running? <code>make api</code>
                  </p>
                ) : (
                  catalog.map((tool) => (
                    <label
                      key={tool.toolId}
                      className="flex cursor-pointer items-start gap-2 rounded-lg border border-hairline p-2 text-sm transition-colors hover:border-ink"
                    >
                      <input
                        type="checkbox"
                        checked={enabledToolIds.includes(tool.toolId)}
                        onChange={() => toggleTool(tool)}
                        className="mt-0.5"
                      />
                      <span>
                        <span className="font-[family-name:var(--font-mono)] text-xs font-semibold">
                          {tool.toolId}
                        </span>
                        <span className="block text-[11px] text-ink-soft">{tool.summary}</span>
                      </span>
                    </label>
                  ))
                )}
              </div>
            </div>
          </div>
        </aside>

        <div className="min-w-0 flex-1">
          <ReactFlow
            nodes={displayNodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onNodeClick={onNodeClick}
            fitView
            proOptions={{ hideAttribution: true }}
          >
            <Background gap={18} />
            <Controls showInteractive={false} />
          </ReactFlow>
        </div>

        <aside className="flex w-96 shrink-0 flex-col border-l border-hairline bg-white">
          <div className="border-b border-hairline p-4">
            <label htmlFor="input" className="mb-1 block text-xs font-semibold text-ink-soft">
              User input
            </label>
            <textarea
              id="input"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              rows={4}
              className="w-full rounded-lg border border-hairline px-2 py-1.5 text-sm"
            />
          </div>

          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4 text-sm">
            {runState === "running" && sections.length === 0 && (
              <p className="flex items-center gap-2 text-ink-soft">
                <Loader2 size={14} className="animate-spin" /> starting…
              </p>
            )}

            {sections.map((s, i) => (
              <div key={s.index} className="rounded-xl border border-hairline">
                <div className="flex items-center justify-between border-b border-hairline px-3 py-2">
                  <span className="text-xs font-semibold">
                    {i + 1}. {s.label}
                    {runState === "running" && i === sections.length - 1 && !s.result && (
                      <Loader2 size={11} className="ml-1.5 inline animate-spin text-ink-soft" />
                    )}
                  </span>
                  <span className="font-[family-name:var(--font-mono)] text-[10px] text-ink-soft">
                    {s.model}
                  </span>
                </div>
                <div className="space-y-1.5 p-3">
                  {s.logs.map((row) => (
                    <div key={row.id} className="text-xs">
                      {row.type === "turn" && (
                        <span className="inline-block rounded-full bg-canvas px-2 py-0.5 text-ink-soft">
                          turn {row.n} · {row.toolCalls} tool call{row.toolCalls === 1 ? "" : "s"}
                          {row.costUsd > 0 ? ` · $${row.costUsd}` : ""}
                        </span>
                      )}
                      {row.type === "tool_call" && (
                        <span
                          className={`inline-block rounded-full px-2 py-0.5 font-[family-name:var(--font-mono)] ${row.ok ? "bg-green-50 text-ok" : "bg-red-50 text-err"}`}
                        >
                          {row.name} {row.ok ? "✓" : "✗"}
                        </span>
                      )}
                      {row.type === "error" && <p className="text-err">{row.message}</p>}
                    </div>
                  ))}
                  {s.streamText && !s.result && <Markdown>{s.streamText}</Markdown>}
                  {s.result && (
                    <div>
                      <Markdown>{s.result.answer}</Markdown>
                      <p className="mt-1 text-[11px] text-ink-soft">
                        {s.result.stopReason} · {s.result.turns} turns · {s.result.tokens} tokens
                        {s.result.costUsd > 0
                          ? ` · $${s.result.costUsd}`
                          : " · $0 — genuinely free, local model"}
                      </p>
                    </div>
                  )}
                </div>
              </div>
            ))}

            {sections.length > 1 && runState === "idle" && (
              <p className="text-[11px] text-ink-soft">
                chain total · {total.tokens} tokens
                {total.cost > 0 ? ` · $${total.cost.toFixed(6)}` : " · $0"}
              </p>
            )}
          </div>
        </aside>
      </div>

      {ejected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-8">
          <div className="flex max-h-full w-full max-w-3xl flex-col rounded-2xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-hairline px-5 py-3">
              <p className="text-sm font-semibold">
                {ejected.filename} — zero bare-agent dependency. Yours now.
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={downloadEjected}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-ink px-3 py-1.5 text-xs font-medium text-white"
                >
                  <Download size={12} /> Download
                </button>
                <button
                  type="button"
                  onClick={() => setEjected(null)}
                  aria-label="Close"
                  className="rounded-lg border border-hairline p-1.5"
                >
                  <X size={14} />
                </button>
              </div>
            </div>
            <pre className="min-h-0 flex-1 overflow-auto bg-code p-5 text-xs leading-relaxed text-slate-200 font-[family-name:var(--font-mono)]">
              <code>{ejected.code}</code>
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
