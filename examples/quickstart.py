"""A complete agent in ~30 lines.

Run:  ollama pull qwen3 && uv run python examples/quickstart.py
Or:   BARE_AGENT_MODEL=anthropic/claude-haiku-4-5 uv run python examples/quickstart.py
"""

from __future__ import annotations

import asyncio

from pydantic import BaseModel, Field

from bare_agent import AgentLoop, Budget, LLMClient, ToolRegistry, get_settings

registry: ToolRegistry = ToolRegistry()


class AddArgs(BaseModel):
    a: int = Field(description="first addend")
    b: int = Field(description="second addend")


@registry.tool()
async def add(args: AddArgs) -> int:
    """Add two integers and return their sum."""
    return args.a + args.b


async def main() -> None:
    settings = get_settings()
    agent: AgentLoop = AgentLoop(
        registry=registry,
        llm=LLMClient.from_settings(settings),
        budget=Budget.from_settings(settings),
        system_prompt="You are a precise assistant. Use the add tool for any arithmetic.",
    )
    result = await agent.run("What is 17 + 25, then add 100 to that?")
    print(result.answer)
    print("stop:", result.stop_reason, "| turns:", result.turns, "| cost: $", result.cost_usd)


if __name__ == "__main__":
    asyncio.run(main())
