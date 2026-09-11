"""An LLM in a tool-use loop: a stateless reducer over an explicit message list."""

from __future__ import annotations

from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any, Protocol

import orjson

from bare_agent.budget import Budget, BudgetState, BudgetStop
from bare_agent.events import EventSink, emit
from bare_agent.llm import LLMResponse, TokenSink
from bare_agent.logging import get_logger
from bare_agent.registry import Approver, ToolCall, ToolRegistry, ToolResult
from bare_agent.transcript import ChatCompletionsTranscript, Transcript

log = get_logger(__name__)


class CompletionClient(Protocol):
    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        on_token: TokenSink | None = None,
    ) -> LLMResponse: ...


@dataclass(frozen=True)
class AgentResult:
    answer: str
    stop_reason: str
    turns: int
    tokens: int
    cost_usd: float
    transcript: list[dict[str, Any]] = field(default_factory=list)


def _parse_arguments(raw: str) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        loaded: Any = orjson.loads(raw)
    except orjson.JSONDecodeError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _call_signature(name: str, args: dict[str, Any]) -> str:
    return orjson.dumps({"n": name, "a": args}, option=orjson.OPT_SORT_KEYS).decode()


class AgentLoop:
    def __init__(
        self,
        *,
        registry: ToolRegistry,
        llm: CompletionClient,
        budget: Budget,
        system_prompt: str,
        approver: Approver | None = None,
        transcript: Transcript | None = None,
    ) -> None:
        self._registry: ToolRegistry = registry
        self._llm: CompletionClient = llm
        self._budget: Budget = budget
        self._system_prompt: str = system_prompt
        self._approver: Approver | None = approver
        self._transcript: Transcript = transcript or ChatCompletionsTranscript()

    async def run(
        self,
        user_input: str,
        *,
        on_event: EventSink | None = None,
        stream_tokens: bool = False,
    ) -> AgentResult:
        state: BudgetState = BudgetState(self._budget)
        messages: list[dict[str, Any]] = self._transcript.seed(self._system_prompt, user_input)
        tools: list[dict[str, Any]] | None = self._registry.schema() or None
        answer: str = ""
        stop_reason: str = "completed"

        token_sink: TokenSink | None = None
        if stream_tokens and on_event is not None:

            async def token_sink(delta: str) -> None:
                await emit(on_event, "token", text=delta)

        async with AsyncExitStack() as stack:
            stack.callback(lambda: log.debug("agent_loop_teardown", turns=state.turns))

            while True:
                stop: BudgetStop | None = state.exceeded()
                if stop is not None:
                    stop_reason = stop.value
                    answer = answer or f"[stopped: {stop.value} budget reached]"
                    break

                response: LLMResponse = await self._llm.complete(
                    messages, tools=tools, on_token=token_sink
                )
                state.record_turn(
                    tokens=response.prompt_tokens + response.completion_tokens,
                    cost_usd=response.cost_usd,
                )
                log.info(
                    "turn",
                    n=state.turns,
                    tokens=state.tokens,
                    cost_usd=round(state.cost_usd, 4),
                    tool_calls=len(response.tool_calls),
                )
                await emit(
                    on_event,
                    "turn",
                    n=state.turns,
                    tool_calls=len(response.tool_calls),
                    cost_usd=round(state.cost_usd, 4),
                )
                if response.reasoning:
                    await emit(on_event, "reasoning", text=response.reasoning)

                if not response.tool_calls:
                    answer = response.content or ""
                    stop_reason = "completed"
                    break

                messages.extend(self._transcript.assistant_message(response))

                cycling: bool = False
                for call in response.tool_calls:
                    parsed: dict[str, Any] = _parse_arguments(call.arguments)
                    result: ToolResult = await self._registry.dispatch(
                        ToolCall(name=call.name, arguments=parsed),
                        approver=self._approver,
                    )
                    await emit(on_event, "tool_call", name=call.name, ok=result.ok)
                    messages.append(self._transcript.tool_message(call, result))
                    if state.record_call(_call_signature(call.name, parsed)):
                        cycling = True

                if cycling:
                    stop_reason = BudgetStop.CYCLE.value
                    answer = answer or "[stopped: repeated the same tool call — likely a loop]"
                    log.warning("agent_cycle", turns=state.turns)
                    break

        return AgentResult(
            answer=answer,
            stop_reason=stop_reason,
            turns=state.turns,
            tokens=state.tokens,
            cost_usd=round(state.cost_usd, 6),
            transcript=messages,
        )
