from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any

import orjson
from redis.asyncio import Redis

from apps.api.graph import GraphSpec, resolve
from apps.api.runner import build_agent, result_payload, sse_frame
from bare_agent import AgentEvent, AgentResult, get_logger, get_settings

log = get_logger(__name__)

_END: str = "_end"


@lru_cache(maxsize=1)
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url)


def _channel(run_id: str) -> str:
    return f"bare-agent:run:{run_id}"


async def enqueue(redis: Redis, run_id: str, graph: dict[str, Any], user_input: str) -> None:
    job: bytes = orjson.dumps({"runId": run_id, "graph": graph, "userInput": user_input})
    await redis.lpush(get_settings().runs_queue_key, job)


async def queued_event_stream(
    redis: Redis, run_id: str, graph: dict[str, Any], user_input: str
) -> AsyncIterator[str]:
    pubsub = redis.pubsub()
    await pubsub.subscribe(_channel(run_id))
    try:
        await enqueue(redis, run_id, graph, user_input)
        async for message in pubsub.listen():
            if message.get("type") != "message":
                continue
            payload: dict[str, Any] = orjson.loads(message["data"])
            if payload["kind"] == _END:
                break
            yield sse_frame(payload["kind"], payload["data"])
    finally:
        await pubsub.unsubscribe(_channel(run_id))
        await pubsub.aclose()


async def _run_one(redis: Redis, raw: bytes) -> None:
    job: dict[str, Any] = orjson.loads(raw)
    channel: str = _channel(job["runId"])

    async def publish(kind: str, data: dict[str, Any]) -> None:
        await redis.publish(channel, orjson.dumps({"kind": kind, "data": data}))

    async def sink(event: AgentEvent) -> None:
        await publish(event.kind, event.data)

    try:
        flow = resolve(GraphSpec.model_validate(job["graph"]))
        await publish("start", {"model": flow.agent.model, "tools": flow.tool_ids})
        result: AgentResult = await build_agent(flow).run(
            job["userInput"], on_event=sink, stream_tokens=True
        )
        await publish("result", result_payload(result))
    except Exception as error:
        log.warning("queued_run_failed", error=str(error))
        await publish("error", {"message": f"{type(error).__name__}: {error}"})
    finally:
        await publish(_END, {})


async def worker_loop(redis: Redis, *, once: bool = False) -> None:
    key: str = get_settings().runs_queue_key
    while True:
        popped: Any = await redis.brpop([key], timeout=2)
        if popped is None:
            if once:
                return
            continue
        await _run_one(redis, popped[1])
        if once:
            return
