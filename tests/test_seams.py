"""The four composition seams: remote tools, cycle knob, transcript, reasoning."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from bare_agent import (
    AgentLoop,
    AgentResult,
    Budget,
    LLMResponse,
    Permission,
    Tool,
    ToolCall,
    ToolRegistry,
    ToolResult,
)
from bare_agent.llm import TokenSink, ToolCallRequest
from bare_agent.transcript import ChatCompletionsTranscript, result_to_text


class FakeLLM:
    def __init__(self, script: list[LLMResponse]) -> None:
        self._script: list[LLMResponse] = script
        self._i: int = 0

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        on_token: TokenSink | None = None,
    ) -> LLMResponse:
        self.last_tools: list[dict[str, Any]] | None = tools
        response: LLMResponse = self._script[min(self._i, len(self._script) - 1)]
        self._i += 1
        return response


def _budget(**over: float) -> Budget:
    return Budget(
        max_turns=int(over.get("max_turns", 10)),
        max_tokens=int(over.get("max_tokens", 10_000)),
        max_wallclock_s=over.get("max_wallclock_s", 100.0),
        max_cost_usd=over.get("max_cost_usd", 10.0),
        max_identical_calls=int(over.get("max_identical_calls", 3)),
    )


def _call(name: str, args_json: str, call_id: str = "1") -> LLMResponse:
    return LLMResponse(
        content=None,
        tool_calls=[ToolCallRequest(id=call_id, name=name, arguments=args_json)],
        prompt_tokens=1,
        completion_tokens=1,
        cost_usd=0.0,
    )


# ------------------------------------------------ seam 1: externally-described tools

REMOTE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"dish_name": {"type": "string", "description": "exact dish name"}},
    "required": ["dish_name"],
}


def _remote_registry(seen: list[Any]) -> ToolRegistry:
    reg: ToolRegistry = ToolRegistry()

    async def handler(arguments: dict[str, Any]) -> Any:
        seen.append(arguments)
        return {"ok": True}

    reg.register(
        name="get_dish_info",
        description="Look up one dish.",
        parameters=REMOTE_SCHEMA,
        func=handler,
    )
    return reg


async def test_remote_tool_publishes_its_wire_schema_verbatim() -> None:
    """The schema the model sees must be the server's, not one Pydantic re-derived."""
    reg: ToolRegistry = _remote_registry([])
    schema: dict[str, Any] = reg.schema()[0]
    assert schema["function"]["parameters"] == REMOTE_SCHEMA
    tool: Tool | None = reg.get("get_dish_info")
    assert tool is not None and tool.is_remote is True


async def test_remote_tool_is_not_validated_locally() -> None:
    """The whole point: the remote owns validation, so bad args reach it."""
    seen: list[Any] = []
    reg: ToolRegistry = _remote_registry(seen)
    result: ToolResult = await reg.dispatch(
        ToolCall(name="get_dish_info", arguments={"dish_name": ["wrong", "type"]})
    )
    assert result.ok is True
    assert seen == [{"dish_name": ["wrong", "type"]}], "raw args passed straight through"


class DishArgs(BaseModel):
    dish_name: str


async def test_local_tool_is_still_validated_locally() -> None:
    """The decorator path must not regress."""
    reg: ToolRegistry = ToolRegistry()

    @reg.tool()
    async def get_dish_info(args: DishArgs) -> Any:
        """Look up one dish."""
        return {"ok": True}

    result: ToolResult = await reg.dispatch(
        ToolCall(name="get_dish_info", arguments={"dish_name": ["wrong", "type"]})
    )
    assert result.ok is False
    assert "invalid arguments" in (result.error or "")
    tool: Tool | None = reg.get("get_dish_info")
    assert tool is not None and tool.is_remote is False


async def test_remote_tool_still_honours_permissions() -> None:
    reg: ToolRegistry = ToolRegistry()

    async def handler(arguments: dict[str, Any]) -> Any:
        raise AssertionError("must not run")

    reg.register(
        name="drop_table",
        description="Dangerous.",
        parameters={"type": "object", "properties": {}},
        func=handler,
        permission=Permission.DENY,
    )
    result: ToolResult = await reg.dispatch(ToolCall(name="drop_table", arguments={}))
    assert result.ok is False and result.error == "denied by policy"


# ------------------------------------------------------- seam 2: the cycle knob


async def test_cycle_limit_is_configurable() -> None:
    agent: AgentLoop = AgentLoop(
        registry=ToolRegistry(),
        llm=FakeLLM([_call("noop", '{"q": "same"}')]),
        budget=_budget(max_turns=20, max_identical_calls=5),
        system_prompt="sys",
    )
    result: AgentResult = await agent.run("go")
    assert result.stop_reason == "cycle"
    assert result.turns == 5, "stopped at the configured limit, not the old constant 3"


async def test_cycle_guard_can_be_disabled_leaving_max_turns_in_charge() -> None:
    """A fixed-turn demo needs termination by turn count, not by repetition."""
    agent: AgentLoop = AgentLoop(
        registry=ToolRegistry(),
        llm=FakeLLM([_call("noop", '{"q": "same"}')]),
        budget=_budget(max_turns=4, max_identical_calls=0),
        system_prompt="sys",
    )
    result: AgentResult = await agent.run("go")
    assert result.stop_reason == "max_turns"
    assert result.turns == 4


# --------------------------------------------------- seam 3: pluggable transcript


class ItemisedTranscript:
    """A Responses-API-shaped transcript: one item per call, no `tool_calls` array."""

    def seed(self, system_prompt: str, user_input: str) -> list[dict[str, Any]]:
        return [{"role": "user", "content": user_input}]  # system travels out-of-band

    def assistant_message(self, response: LLMResponse) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if response.content:
            items.append({"type": "message", "text": response.content})
        items.extend(
            {"type": "function_call", "call_id": c.id, "name": c.name, "arguments": c.arguments}
            for c in response.tool_calls
        )
        return items

    def tool_message(self, call: ToolCallRequest, result: ToolResult) -> dict[str, Any]:
        return {
            "type": "function_call_output",
            "call_id": call.id,
            "output": result_to_text(result),
        }


async def test_transcript_seam_controls_the_wire_format() -> None:
    reg: ToolRegistry = _remote_registry([])
    agent: AgentLoop = AgentLoop(
        registry=reg,
        llm=FakeLLM(
            [
                _call("get_dish_info", '{"dish_name": "Paneer Tikka"}'),
                LLMResponse(
                    content="done",
                    tool_calls=[],
                    prompt_tokens=1,
                    completion_tokens=1,
                    cost_usd=0.0,
                ),
            ]
        ),
        budget=_budget(),
        system_prompt="sys",
        transcript=ItemisedTranscript(),
    )
    result: AgentResult = await agent.run("q")

    assert result.answer == "done"
    kinds: list[Any] = [m.get("type") or m.get("role") for m in result.transcript]
    assert kinds == ["user", "function_call", "function_call_output"]
    assert not any("tool_calls" in m for m in result.transcript), "no Chat-Completions shape"


async def test_default_transcript_is_chat_completions() -> None:
    reg: ToolRegistry = _remote_registry([])
    agent: AgentLoop = AgentLoop(
        registry=reg,
        llm=FakeLLM(
            [
                _call("get_dish_info", '{"dish_name": "Paneer Tikka"}'),
                LLMResponse(
                    content="done",
                    tool_calls=[],
                    prompt_tokens=1,
                    completion_tokens=1,
                    cost_usd=0.0,
                ),
            ]
        ),
        budget=_budget(),
        system_prompt="sys",
    )
    result: AgentResult = await agent.run("q")
    roles: list[str] = [m["role"] for m in result.transcript]
    assert roles == ["system", "user", "assistant", "tool"]
    tool_msg: dict[str, Any] = result.transcript[-1]
    assert "<untrusted_tool_output>" in tool_msg["content"]


def test_untrusted_fence_is_not_applied_to_errors() -> None:
    """An error body is our own text, not the remote's -- fencing it would mislead."""
    transcript: ChatCompletionsTranscript = ChatCompletionsTranscript()
    call: ToolCallRequest = ToolCallRequest(id="1", name="t", arguments="{}")
    message: dict[str, Any] = transcript.tool_message(call, ToolResult("t", ok=False, error="boom"))
    assert "<untrusted_tool_output>" not in message["content"]
    assert "boom" in message["content"]


# ------------------------------------------------------ seam 4: reasoning passthrough


async def test_reasoning_is_surfaced_as_an_event_and_kept_out_of_the_answer() -> None:
    events: list[Any] = []

    async def sink(event: Any) -> None:
        events.append(event)

    agent: AgentLoop = AgentLoop(
        registry=ToolRegistry(),
        llm=FakeLLM(
            [
                LLMResponse(
                    content="42",
                    tool_calls=[],
                    prompt_tokens=1,
                    completion_tokens=1,
                    cost_usd=0.0,
                    reasoning="First I considered the menu, then the price filter.",
                )
            ]
        ),
        budget=_budget(),
        system_prompt="sys",
    )
    result: AgentResult = await agent.run("q", on_event=sink)

    reasoning_events: list[Any] = [e for e in events if e.kind == "reasoning"]
    assert len(reasoning_events) == 1
    assert reasoning_events[0].data["text"].startswith("First I considered")
    assert result.answer == "42", "reasoning must not leak into the answer"


async def test_absent_reasoning_emits_no_event() -> None:
    events: list[Any] = []

    async def sink(event: Any) -> None:
        events.append(event)

    agent: AgentLoop = AgentLoop(
        registry=ToolRegistry(),
        llm=FakeLLM(
            [
                LLMResponse(
                    content="hi", tool_calls=[], prompt_tokens=1, completion_tokens=1, cost_usd=0.0
                )
            ]
        ),
        budget=_budget(),
        system_prompt="sys",
    )
    await agent.run("q", on_event=sink)
    assert not [e for e in events if e.kind == "reasoning"]
