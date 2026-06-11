"""A complete agent in ~30 lines — every prompt and response in plain sight.

Runs fully local on Ollama at $0 (no API key), or point BARE_AGENT_MODEL at any
frontier model. The loop code below does not change either way.

    ollama pull qwen3                 # one-time (qwen3:30b-a3b-thinking on a 32GB Mac)
    uv run python examples/quickstart.py
"""

from __future__ import annotations

import asyncio

from pydantic import BaseModel, Field

from bare_agent import AgentLoop, Budget, LLMClient, ToolRegistry, get_settings

registry: ToolRegistry = ToolRegistry()


class AddArgs(BaseModel):
    a: int = Field(description="first addend")
    b: int = Field(description="second addend")


@registry.tool()  # the docstring below becomes the tool description the LLM sees
async def add(args: AddArgs) -> int:
    """Add two integers and return their sum."""
    return args.a + args.b


async def main() -> None:
    settings = get_settings()  # local Ollama by default; set BARE_AGENT_MODEL for a frontier model
    agent: AgentLoop = AgentLoop(
        registry=registry,
        llm=LLMClient.from_settings(settings),
        budget=Budget.from_settings(settings),
        system_prompt="You are a precise assistant. Use the add tool for any arithmetic.",
    )
    result = await agent.run("What is 17 + 25, then add 100 to that?")
    print(result.answer)  # -> "142"
    print("stop:", result.stop_reason, "| turns:", result.turns, "| cost: $", result.cost_usd)
    # -> stop: completed | turns: 3 | cost: $ 0.0   (0.0 on a local model — genuinely free)


if __name__ == "__main__":
    asyncio.run(main())
