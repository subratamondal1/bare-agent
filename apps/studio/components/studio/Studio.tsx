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
import { Code2, Download, Loader2, Play, Square, Wrench, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  type AgentData,
  type CatalogTool,
  initialEdges,
  initialNodes,
  MODEL_PRESETS,
  type RunEvent,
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

type RunResult = {
  answer: string;
  stopReason: string;
  turns: number;
  tokens: number;
  costUsd: number;
};

export default function Studio() {
  const [nodes, setNodes, onNodesChange] = useNodesState<StudioNode>(initialNodes());
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(initialEdges());
  const [catalog, setCatalog] = useState<CatalogTool[]>([]);
  const [input, setInput] = useState<string>("What is (17 + 25) * 3? Use the calculator.");
  const [runState, setRunState] = useState<RunState>("idle");
  const [logs, setLogs] = useState<LogRow[]>([]);
  const [streamText, setStreamText] = useState<string>("");
  const [result, setResult] = useState<RunResult | null>(null);
  const [ejected, setEjected] = useState<{ filename: string; code: string } | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const logSeq = useRef<number>(0);

  const pushLog = useCallback((row: LogRowInput) => {
    logSeq.current += 1;
    setLogs((l) => [...l, { ...row, id: logSeq.current }]);
  }, []);

  useEffect(() => {
    fetch("/backend/api/tools")
      .then((r) => (r.ok ? r.json() : []))
      .then((tools: CatalogTool[]) => setCatalog(tools))
      .catch(() => setCatalog([]));
  }, []);

  const agentNode: StudioNode | undefined = nodes.find((n) => n.type === "agent");
  const agent: AgentData = (agentNode?.data as AgentData) ?? ({} as AgentData);

  const updateAgent = useCallback(
    (patch: Partial<AgentData>) => {
      setNodes((current) =>
        current.map((n) => (n.type === "agent" ? { ...n, data: { ...n.data, ...patch } } : n)),
      );
    },
    [setNodes],
  );

  const enabledToolIds: string[] = nodes
    .filter((n) => n.type === "tool")
    .map((n) => (n.data as { toolId: string }).toolId);

  const toggleTool = useCallback(
    (tool: CatalogTool) => {
      const id = `tool-${tool.toolId}`;
      const exists: boolean = nodes.some((n) => n.id === id);
      if (exists) {
        setNodes((current) => current.filter((n) => n.id !== id));
        setEdges((current) => current.filter((e) => e.source !== id && e.target !== id));
        return;
      }
      const index: number = enabledToolIds.length;
      setNodes((current) => [
        ...current,
        {
          id,
          type: "tool",
          position: { x: 200 + index * 190, y: 330 },
          data: { toolId: tool.toolId, summary: tool.summary },
        },
      ]);
      setEdges((current) => [
        ...current,
        { id: `e-${id}`, source: id, target: "agent", animated: true },
      ]);
    },
    [nodes, enabledToolIds.length, setNodes, setEdges],
  );

  const onConnect = useCallback(
    (connection: Connection) => setEdges((current) => addEdge(connection, current)),
    [setEdges],
  );

  const run = useCallback(async () => {
    if (runState === "running") {
      abortRef.current?.abort();
      setRunState("idle");
      return;
    }
    setLogs([]);
    setStreamText("");
    setResult(null);
    setRunState("running");
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await streamRun(
        { graph: toGraphSpec("studio-agent", nodes, edges), userInput: input },
        (event: RunEvent) => {
          if (event.kind === "turn") {
            pushLog({
              type: "turn",
              n: event.data.n,
              toolCalls: event.data.tool_calls,
              costUsd: event.data.cost_usd,
            });
          } else if (event.kind === "tool_call") {
            pushLog({ type: "tool_call", name: event.data.name, ok: event.data.ok });
          } else if (event.kind === "token") {
            setStreamText((t) => t + event.data.text);
          } else if (event.kind === "result") {
            setResult(event.data);
          } else if (event.kind === "error") {
            pushLog({ type: "error", message: event.data.message });
          }
        },
        controller.signal,
      );
    } catch (error) {
      if (!controller.signal.aborted) {
        pushLog({ type: "error", message: String(error) });
      }
    } finally {
      setRunState("idle");
    }
  }, [runState, nodes, edges, input, pushLog]);

  const eject = useCallback(async () => {
    const response: Response = await fetch("/backend/api/compile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ graph: toGraphSpec("studio-agent", nodes, edges) }),
    });
    if (!response.ok) {
      pushLog({ type: "error", message: `compile failed (${response.status})` });
      return;
    }
    const payload: { filename: string; code: string } = await response.json();
    setEjected(payload);
  }, [nodes, edges, pushLog]);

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

  return (
    <div className="flex h-screen flex-col">
      <header className="flex items-center justify-between border-b border-hairline bg-white px-5 py-3">
        <div className="flex items-baseline gap-3">
          <Link href="/" className="font-bold tracking-tight">
            bare-agent
          </Link>
          <span className="text-xs text-ink-soft">
            studio — the graph is a convenience, never a cage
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
              <Wrench size={12} /> Tools — wired into the agent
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
        </aside>

        <div className="min-w-0 flex-1">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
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
              rows={3}
              className="w-full rounded-lg border border-hairline px-2 py-1.5 text-sm"
            />
          </div>

          <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-4 text-sm">
            {runState === "running" && (
              <p className="flex items-center gap-2 text-ink-soft">
                <Loader2 size={14} className="animate-spin" /> running…
              </p>
            )}
            {logs.map((row) => (
              <div key={row.id} className="text-xs">
                {row.type === "turn" && (
                  <span className="inline-block rounded-full bg-canvas px-2 py-0.5 text-ink-soft">
                    turn {row.n} · {row.toolCalls} tool call{row.toolCalls === 1 ? "" : "s"} · $
                    {row.costUsd}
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
            {streamText && !result && <Markdown>{streamText}</Markdown>}
            {result && (
              <div className="rounded-xl border border-hairline bg-canvas p-3">
                <div className="mb-2">
                  <Markdown>{result.answer}</Markdown>
                </div>
                <p className="text-[11px] text-ink-soft">
                  {result.stopReason} · {result.turns} turns · {result.tokens} tokens · $
                  {result.costUsd}
                  {result.costUsd === 0 ? " — genuinely free, local model" : ""}
                </p>
              </div>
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
