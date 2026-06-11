import { ArrowRight, Cpu, Eye, GitFork, Lock, Terminal, Zap } from "lucide-react";
import Link from "next/link";

// The landing page is a SERVER component — zero client JS, statically generated,
// instant LCP. The studio (the interactive part) lives behind /studio.

const QUICKSTART = `from bare_agent import AgentLoop, Budget, LLMClient, ToolRegistry, get_settings

registry = ToolRegistry()

@registry.tool()                      # docstring becomes the tool description
async def add(args: AddArgs) -> int:
    """Add two integers and return their sum."""
    return args.a + args.b

settings = get_settings()             # local Ollama by default — $0, no API key
agent = AgentLoop(
    registry=registry,
    llm=LLMClient.from_settings(settings),
    budget=Budget.from_settings(settings),
    system_prompt="You are a precise assistant.",
)
result = await agent.run("What is 17 + 25, then add 100?")
print(result.answer)                  # -> "142"`;

const PRIMITIVES: { icon: typeof Eye; name: string; blurb: string }[] = [
  { icon: Terminal, name: "Tool registry", blurb: "@tool → JSON-schema → permission-gated dispatch. A tool exception never crashes the loop." },
  { icon: Eye, name: "The loop", blurb: "A stateless reducer over an explicit messages list. Every prompt in plain sight." },
  { icon: Lock, name: "Budget", blurb: "Turns × tokens × wall-clock × cost. The run stops on the first axis to trip." },
  { icon: Zap, name: "LLM gateway", blurb: "One LiteLLM seam: local Ollama or any frontier key. Retries + fallbacks built in." },
  { icon: Cpu, name: "Events", blurb: "An optional EventSink streams turns, tool calls and tokens to any UI over SSE." },
  { icon: GitFork, name: "Eject", blurb: "The studio compiles your graph to plain Python with zero bare-agent dependency." },
];

export default function Home() {
  return (
    <main className="mx-auto max-w-5xl px-6 py-16">
      {/* Hero */}
      <section className="mb-20">
        <p className="mb-4 inline-block rounded-full border border-hairline bg-white px-3 py-1 text-xs font-medium text-ink-soft">
          MIT · framework-free · local-first
        </p>
        <h1 className="mb-5 max-w-3xl text-5xl font-bold leading-tight tracking-tight">
          An agent runtime you can <span className="text-accent">read</span>,{" "}
          <span className="text-accent">run</span>, and <span className="text-accent">leave</span>.
        </h1>
        <p className="mb-8 max-w-2xl text-lg text-ink-soft">
          bare-agent is a small library — the agent loop, a tool registry, a hard budget, one LLM
          seam — that you import and call. You own <code className="font-[family-name:var(--font-mono)] text-base">main()</code>.
          No hidden DAG executor, no god-object, no framework session. Runs fully local on Ollama
          at $0, or with any frontier model on your own key.
        </p>
        <div className="flex flex-wrap gap-3">
          <Link
            href="/studio"
            className="inline-flex items-center gap-2 rounded-lg bg-ink px-5 py-2.5 font-medium text-white transition-opacity hover:opacity-85"
          >
            Open the studio <ArrowRight size={16} />
          </Link>
          <a
            href="https://github.com/subratamondal1/bare-agent"
            className="inline-flex items-center gap-2 rounded-lg border border-hairline bg-white px-5 py-2.5 font-medium transition-colors hover:border-ink"
          >
            <GitFork size={16} /> GitHub
          </a>
        </div>
      </section>

      {/* The pitch, in code */}
      <section className="mb-20">
        <h2 className="mb-2 text-2xl font-bold">A complete agent in ~30 lines</h2>
        <p className="mb-5 max-w-2xl text-ink-soft">
          No magic. The whole control flow fits on one screen, and the same code runs on a local
          qwen3 or on Claude — the model id picks the provider.
        </p>
        <pre className="overflow-x-auto rounded-xl bg-code p-6 text-sm leading-relaxed text-slate-200 font-[family-name:var(--font-mono)]">
          <code>{QUICKSTART}</code>
        </pre>
      </section>

      {/* Primitives */}
      <section className="mb-20">
        <h2 className="mb-2 text-2xl font-bold">Small pieces, individually usable</h2>
        <p className="mb-6 max-w-2xl text-ink-soft">
          Use the registry without the loop, the budget without the registry. Seams are Python
          Protocols — swap anything by composition, never by subclassing.
        </p>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {PRIMITIVES.map((p) => (
            <div key={p.name} className="rounded-xl border border-hairline bg-white p-5">
              <p.icon size={18} className="mb-3 text-accent" />
              <h3 className="mb-1 font-semibold">{p.name}</h3>
              <p className="text-sm text-ink-soft">{p.blurb}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Local-first */}
      <section className="mb-20 rounded-2xl border border-hairline bg-white p-8">
        <h2 className="mb-2 text-2xl font-bold">Local-first. Frontier-ready.</h2>
        <p className="mb-4 max-w-2xl text-ink-soft">
          The default model is a local Ollama checkpoint: zero cost, no API key, and your data
          never leaves the machine. Want frontier quality? Set one env var and export your key —
          Anthropic, OpenAI, Gemini, anything LiteLLM speaks. Same loop, your choice, no lock-in.
        </p>
        <pre className="overflow-x-auto rounded-lg bg-code p-4 text-sm text-slate-200 font-[family-name:var(--font-mono)]">
          <code>{`ollama pull qwen3 && make demo                  # $0, fully local
BARE_AGENT_MODEL=openai/gpt-5.4-mini make demo  # frontier, your key`}</code>
        </pre>
      </section>

      <footer className="border-t border-hairline pt-8 text-sm text-ink-soft">
        <p>
          MIT © 2026{" "}
          <a href="https://github.com/subratamondal1" className="underline hover:text-ink">
            Subrata Mondal
          </a>{" "}
          · the clean extraction of{" "}
          <a href="https://github.com/subratamondal1/argus" className="underline hover:text-ink">
            Argus
          </a>
          &apos;s runtime
        </p>
      </footer>
    </main>
  );
}
