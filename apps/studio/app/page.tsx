import { ArrowRight } from "lucide-react";
import Link from "next/link";

const QUICKSTART = `from bare_agent import AgentLoop, Budget, LLMClient, ToolRegistry, get_settings

registry = ToolRegistry()

@registry.tool()
async def add(args: AddArgs) -> int:
    """Add two integers and return their sum."""
    return args.a + args.b

settings = get_settings()
agent = AgentLoop(
    registry=registry,
    llm=LLMClient.from_settings(settings),
    budget=Budget.from_settings(settings),
    system_prompt="You are a precise assistant.",
)
result = await agent.run("What is 17 + 25, then add 100?")
print(result.answer)`;

const PRIMITIVES: { name: string; blurb: string }[] = [
  {
    name: "registry.py",
    blurb:
      "@tool decorates a function into a JSON-schema, permission-gated tool. A tool that raises returns a typed error, never crashes the loop.",
  },
  {
    name: "loop.py",
    blurb:
      "A stateless reducer over an explicit message list. Durability, eject-to-code, and testability fall out of that one decision.",
  },
  {
    name: "budget.py",
    blurb:
      "Turns, tokens, wall-clock, cost. The run stops on the first axis to trip — and a repeated tool call trips a cycle guard.",
  },
  {
    name: "llm.py",
    blurb:
      "One LiteLLM seam. A local Ollama model or any frontier key is the same call; retries and fallbacks are built in.",
  },
  {
    name: "events.py",
    blurb:
      "An optional sink streams turns, tool calls, and tokens to any UI over Server-Sent Events. Omit it and the loop has zero UI coupling.",
  },
  {
    name: "eject",
    blurb:
      "The studio compiles a graph to plain async Python that runs with zero bare-agent dependency. Take your code and leave.",
  },
];

export default function Home() {
  return (
    <main className="mx-auto max-w-3xl px-6 py-24 sm:py-28">
      <p className="mb-7 font-[family-name:var(--font-mono)] text-xs tracking-tight text-ink-soft">
        MIT · framework-free · local-first
      </p>

      <h1 className="mb-6 text-balance text-4xl font-semibold leading-[1.08] tracking-tight sm:text-5xl">
        An agent runtime you can read, run, and leave.
      </h1>

      <p className="mb-9 max-w-xl text-pretty text-lg leading-relaxed text-ink-soft">
        A small library — the loop, a tool registry, a hard budget, one LLM seam — that you import
        and call. You own{" "}
        <code className="rounded bg-ink/5 px-1.5 py-0.5 font-[family-name:var(--font-mono)] text-[0.9em] text-ink">
          main()
        </code>
        . No hidden DAG executor, no god-object, no framework session. It runs fully local on Ollama
        at zero cost, or on any frontier model with your own key.
      </p>

      <div className="mb-24 flex flex-wrap items-center gap-x-7 gap-y-3">
        <Link
          href="/studio"
          className="group inline-flex items-center gap-1.5 text-sm font-medium text-accent"
        >
          Open the studio
          <ArrowRight size={15} className="transition-transform group-hover:translate-x-0.5" />
        </Link>
        <a
          href="https://github.com/subratamondal1/bare-agent"
          className="text-sm font-medium text-ink-soft transition-colors hover:text-ink"
        >
          View source
        </a>
      </div>

      <section className="mb-24">
        <p className="mb-4 font-[family-name:var(--font-mono)] text-xs text-ink-soft">
          A complete agent, in full
        </p>
        <pre className="overflow-x-auto rounded-lg border border-hairline bg-code p-5 text-[13px] leading-relaxed text-slate-200 font-[family-name:var(--font-mono)]">
          <code>{QUICKSTART}</code>
        </pre>
      </section>

      <section className="mb-24">
        <p className="mb-6 font-[family-name:var(--font-mono)] text-xs text-ink-soft">
          Six small pieces. Each usable on its own.
        </p>
        <dl className="border-t border-hairline">
          {PRIMITIVES.map((p) => (
            <div
              key={p.name}
              className="grid gap-1.5 border-b border-hairline py-4 sm:grid-cols-[9rem_1fr] sm:gap-6"
            >
              <dt className="font-[family-name:var(--font-mono)] text-sm text-ink">{p.name}</dt>
              <dd className="text-sm leading-relaxed text-ink-soft">{p.blurb}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="mb-24">
        <p className="mb-4 font-[family-name:var(--font-mono)] text-xs text-ink-soft">
          Local-first. Frontier-ready.
        </p>
        <p className="mb-5 max-w-xl text-pretty leading-relaxed text-ink-soft">
          The default model is a local Ollama checkpoint — zero cost, no API key, and your data
          never leaves the machine. For frontier quality, set one environment variable and export
          your key. Same loop, your choice, no lock-in.
        </p>
        <pre className="overflow-x-auto rounded-lg border border-hairline bg-code p-4 text-[13px] leading-relaxed text-slate-200 font-[family-name:var(--font-mono)]">
          <code>{`ollama pull qwen3 && make demo
BARE_AGENT_MODEL=openai/gpt-5.4-mini make demo`}</code>
        </pre>
      </section>

      <footer className="border-t border-hairline pt-8 text-sm text-ink-soft">
        <p>
          MIT © 2026{" "}
          <a
            href="https://github.com/subratamondal1"
            className="text-ink underline-offset-4 hover:underline"
          >
            Subrata Mondal
          </a>{" "}
          — the clean extraction of{" "}
          <a
            href="https://github.com/subratamondal1/argus"
            className="text-ink underline-offset-4 hover:underline"
          >
            Argus
          </a>
          &apos;s runtime.
        </p>
      </footer>
    </main>
  );
}
