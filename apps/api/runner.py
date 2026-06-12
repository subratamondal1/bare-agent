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


async def inline_event_stream(flow: ResolvedFlow, user_input: str) -> AsyncIterator[str]:
    queue: asyncio.Queue[AgentEvent] = asyncio.Queue()

    async def sink(event: AgentEvent) -> None:
        await queue.put(event)

    agent: AgentLoop = build_agent(flow)
    task: asyncio.Task[AgentResult] = asyncio.create_task(
        agent.run(user_input, on_event=sink, stream_tokens=True)
    )
    yield sse_frame("start", {"model": flow.agent.model, "tools": flow.tool_ids})

    try:
        while True:
            get: asyncio.Task[AgentEvent] = asyncio.create_task(queue.get())
            done, _pending = await asyncio.wait({get, task}, return_when=asyncio.FIRST_COMPLETED)
            if get in done:
                event: AgentEvent = get.result()
                yield sse_frame(event.kind, event.data)
                continue
            get.cancel()
            while not queue.empty():
                event = queue.get_nowait()
                yield sse_frame(event.kind, event.data)
            error: BaseException | None = task.exception()
            if error is not None:
                log.warning("run_failed", error=str(error))
                yield sse_frame("error", {"message": f"{type(error).__name__}: {error}"})
            else:
                yield sse_frame("result", result_payload(task.result()))
            break
    finally:
        if not task.done():
            task.cancel()
