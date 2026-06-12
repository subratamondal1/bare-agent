from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import orjson

from apps.api.catalog import build_registry
from apps.api.graph import ResolvedFlow
from bare_agent import (
    AgentEvent,
    AgentLoop,
    AgentResult,
    Budget,
    LLMClient,
    get_logger,
    get_settings,
)

log = get_logger(__name__)


def build_agent(flow: ResolvedFlow) -> AgentLoop:
    is_local: bool = flow.agent.model.startswith(("ollama/", "ollama_chat/"))
    llm: LLMClient = LLMClient(
        model=flow.agent.model,
        timeout_s=180.0,
        api_base=get_settings().ollama_base_url if is_local else None,
    )
    budget: Budget = Budget(
        max_turns=flow.agent.max_turns,
        max_tokens=flow.agent.max_tokens,
        max_wallclock_s=flow.agent.max_wallclock_s,
        max_cost_usd=flow.agent.max_cost_usd,
    )
    return AgentLoop(
        registry=build_registry(flow.tool_ids),
        llm=llm,
        budget=budget,
        system_prompt=flow.agent.system_prompt,
    )


def sse_frame(kind: str, data: dict[str, Any]) -> str:
    return f"event: {kind}\ndata: {orjson.dumps(data).decode()}\n\n"


def result_payload(result: AgentResult) -> dict[str, Any]:
    return {
        "answer": result.answer,
        "stopReason": result.stop_reason,
        "turns": result.turns,
        "tokens": result.tokens,
        "costUsd": result.cost_usd,
    }


async def _run_streaming(flow: ResolvedFlow, user_input: str) -> AsyncIterator[Any]:
    queue: asyncio.Queue[AgentEvent] = asyncio.Queue()

    async def sink(event: AgentEvent, q: asyncio.Queue[AgentEvent] = queue) -> None:
        await q.put(event)

    agent: AgentLoop = build_agent(flow)
    task: asyncio.Task[AgentResult] = asyncio.create_task(
        agent.run(user_input, on_event=sink, stream_tokens=True)
    )
    try:
        while True:
            get: asyncio.Task[AgentEvent] = asyncio.create_task(queue.get())
            done, _pending = await asyncio.wait({get, task}, return_when=asyncio.FIRST_COMPLETED)
            if get in done:
                event: AgentEvent = get.result()
                yield event.kind, event.data
                continue
            get.cancel()
            while not queue.empty():
                event = queue.get_nowait()
                yield event.kind, event.data
            break
    finally:
        if not task.done():
            task.cancel()
    yield "_done", task.result()


async def produce_chain_events(
    chain: list[ResolvedFlow], user_input: str
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    last: AgentResult | None = None
    step_input: str = user_input
    for index, flow in enumerate(chain):
        yield (
            "agent_start",
            {"index": index, "label": flow.agent.label, "model": flow.agent.model},
        )
        try:
            async for kind, payload in _run_streaming(flow, step_input):
                if kind == "_done":
                    last = payload
                    break
                yield kind, payload
        except Exception as error:
            log.warning("chain_step_failed", index=index, error=str(error))
            yield "error", {"message": f"{type(error).__name__}: {error}"}
            return
        if last is None:
            return
        yield "agent_result", {"index": index, **result_payload(last)}
        step_input = f"{user_input}\n\nOutput of the previous step:\n{last.answer}"

    if last is not None:
        yield "result", result_payload(last)


async def chain_event_stream(chain: list[ResolvedFlow], user_input: str) -> AsyncIterator[str]:
    async for kind, data in produce_chain_events(chain, user_input):
        yield sse_frame(kind, data)
