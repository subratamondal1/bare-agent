"""The loop runs against a FAKE CompletionClient — zero network. This is the
stateless-reducer payoff: feed canned responses, assert the transcript."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from bare_agent import AgentLoop, AgentResult, Budget, LLMResponse, ToolRegistry
from bare_agent.llm import TokenSink, ToolCallRequest


# Module-level so get_type_hints resolves it for the @tool annotation (see test_registry).
class AddArgs(BaseModel):
    a: int = Field(description="a")
    b: int = Field(description="b")


class FakeLLM:
    """A scripted CompletionClient (duck-types the Protocol). Returns canned
    LLMResponses in order; repeats the last once the script is exhausted."""

    def __init__(self, script: list[LLMResponse]) -> None:
        self._script: list[LLMResponse] = script
        self._i: int = 0
        self.seen_messages: list[list[dict[str, Any]]] = []

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        on_token: TokenSink | None = None,
    ) -> LLMResponse:
        self.seen_messages.append(list(messages))
        response: LLMResponse = self._script[min(self._i, len(self._script) - 1)]
        self._i += 1
        return response


def _budget(**over: float) -> Budget:
    return Budget(
        max_turns=int(over.get("max_turns", 10)),
        max_tokens=int(over.get("max_tokens", 10_000)),
        max_wallclock_s=over.get("max_wallclock_s", 100.0),
        max_cost_usd=over.get("max_cost_usd", 10.0),
    )


def _add_registry() -> ToolRegistry:
    reg: ToolRegistry = ToolRegistry()

    @reg.tool()
    async def add(args: AddArgs) -> int:
        """Add two integers."""
        return args.a + args.b

    return reg


def _tool_call(name: str, args_json: str, call_id: str = "1") -> LLMResponse:
    return LLMResponse(
        content=None,
        tool_calls=[ToolCallRequest(id=call_id, name=name, arguments=args_json)],
        prompt_tokens=10,
        completion_tokens=5,
        cost_usd=0.0,
    )


def _final(text: str) -> LLMResponse:
    return LLMResponse(
        content=text, tool_calls=[], prompt_tokens=8, completion_tokens=4, cost_usd=0.0
    )


async def test_calls_tool_then_answers() -> None:
    agent: AgentLoop = AgentLoop(
        registry=_add_registry(),
        llm=FakeLLM([_tool_call("add", '{"a": 17, "b": 25}'), _final("The answer is 42.")]),
        budget=_budget(),
        system_prompt="sys",
    )
    result: AgentResult = await agent.run("add 17 and 25")

    assert result.answer == "The answer is 42."
    assert result.stop_reason == "completed"
    assert result.turns == 2

    tool_messages: list[dict[str, Any]] = [m for m in result.transcript if m.get("role") == "tool"]
    assert len(tool_messages) == 1
    assert "42" in tool_messages[0]["content"]
    # successful tool output is framed as untrusted external data (injection containment)
    assert "<untrusted_tool_output>" in tool_messages[0]["content"]


async def test_immediate_answer_no_tools() -> None:
    agent: AgentLoop = AgentLoop(
        registry=ToolRegistry(),
        llm=FakeLLM([_final("hi")]),
        budget=_budget(),
        system_prompt="sys",
    )
    result: AgentResult = await agent.run("hello")
    assert result.answer == "hi"
    assert result.turns == 1
    assert result.stop_reason == "completed"


async def test_budget_stops_the_loop_on_turns() -> None:
    # The model keeps calling a (nonexistent) tool with DIFFERENT args each turn,
    # so the cycle detector never fires and the turn cap is what stops it.
    script: list[LLMResponse] = [
        _tool_call("noop", f'{{"i": {n}}}', call_id=str(n)) for n in range(6)
    ]
    agent: AgentLoop = AgentLoop(
        registry=ToolRegistry(),
        llm=FakeLLM(script),
        budget=_budget(max_turns=3),
        system_prompt="sys",
    )
    result: AgentResult = await agent.run("go")
    assert result.stop_reason == "max_turns"
    assert result.turns == 3


async def test_repeated_identical_call_trips_cycle_guard() -> None:
    # Same (tool, args) three times -> cycle stop, even with turns left.
    script: list[LLMResponse] = [_tool_call("noop", '{"q": "same"}') for _ in range(5)]
    agent: AgentLoop = AgentLoop(
        registry=ToolRegistry(),
        llm=FakeLLM(script),
        budget=_budget(max_turns=20),
        system_prompt="sys",
    )
    result: AgentResult = await agent.run("go")
    assert result.stop_reason == "cycle"
