from __future__ import annotations

import asyncio
from typing import Any

import pytest
from apps.api import queue as q
from apps.api import runner
from fakeredis import aioredis

from bare_agent import AgentLoop, Budget, LLMResponse, ToolRegistry
from bare_agent.llm import TokenSink


class _FakeLLM:
    def __init__(self, text: str) -> None:
        self._text: str = text

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        on_token: TokenSink | None = None,
    ) -> LLMResponse:
        if on_token is not None:
            await on_token(self._text)
        return LLMResponse(
            content=self._text, tool_calls=[], prompt_tokens=3, completion_tokens=2, cost_usd=0.0
        )


def _agent_with(text: str) -> AgentLoop:
    return AgentLoop(
        registry=ToolRegistry(),
        llm=_FakeLLM(text),
        budget=Budget(max_turns=4, max_tokens=10_000, max_wallclock_s=100.0, max_cost_usd=10.0),
        system_prompt="sys",
    )


async def test_queue_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    redis = aioredis.FakeRedis()
    monkeypatch.setattr(runner, "build_agent", lambda flow: _agent_with("hello from the worker"))

    graph: dict[str, Any] = {
        "name": "t",
        "nodes": [{"id": "agent", "type": "agent", "data": {"model": "ollama_chat/qwen3"}}],
        "edges": [],
    }
    worker: asyncio.Task[None] = asyncio.create_task(q.worker_loop(redis, once=True))

    frames: list[str] = []
    async for frame in q.queued_event_stream(redis, "run-1", graph, "hi"):
        frames.append(frame)
    await asyncio.wait_for(worker, timeout=5)

    joined: str = "".join(frames)
    assert "event: agent_start" in joined
    assert "event: token" in joined
    assert "event: result" in joined
    assert "hello from the worker" in joined
    await redis.aclose()


async def test_enqueue_lands_on_the_keda_scale_list() -> None:
    redis = aioredis.FakeRedis()
    key: str = q.get_settings().runs_queue_key
    assert await redis.llen(key) == 0
    await q.enqueue(redis, "run-x", {"name": "t", "nodes": [], "edges": []}, "hi")
    assert await redis.llen(key) == 1
    await redis.aclose()
