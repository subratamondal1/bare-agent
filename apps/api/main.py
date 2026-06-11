"""The bare-agent studio control plane: compile a graph, run it, stream events.

Three endpoints, no framework on top of the runtime:
  GET  /api/tools         — the builtin tool catalog
  POST /api/compile       — graph JSON → the self-contained agent.py (eject)
  POST /api/run           — graph JSON + input → SSE stream of live agent events

Run it:  make api   (= uv run uvicorn apps.api.main:app --port 8000)
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import orjson
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from apps.api.catalog import build_registry, catalog_listing
from apps.api.eject import eject
from apps.api.graph import GraphSpec, ResolvedFlow, resolve
from bare_agent import AgentEvent, AgentLoop, AgentResult, Budget, LLMClient, get_logger

log = get_logger(__name__)

app: FastAPI = FastAPI(title="bare-agent studio api", version="0.0.1")


class CompileRequest(BaseModel):
    graph: GraphSpec


class CompileResponse(BaseModel):
    filename: str
    code: str


class RunRequest(BaseModel):
    graph: GraphSpec
    user_input: str = Field(alias="userInput", min_length=1)

    model_config = {"populate_by_name": True}


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/tools")
async def tools() -> list[dict[str, str]]:
    return catalog_listing()


@app.post("/api/compile")
async def compile_graph(request: CompileRequest) -> CompileResponse:
    try:
        flow: ResolvedFlow = resolve(request.graph)
        code: str = eject(flow)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return CompileResponse(filename=f"{flow.name or 'agent'}.py", code=code)


def _build_agent(flow: ResolvedFlow) -> AgentLoop:
    is_local: bool = flow.agent.model.startswith(("ollama/", "ollama_chat/"))
    llm: LLMClient = LLMClient(
        model=flow.agent.model,
        timeout_s=180.0,
        api_base="http://localhost:11434" if is_local else None,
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


def _sse(kind: str, data: dict[str, Any]) -> str:
    return f"event: {kind}\ndata: {orjson.dumps(data).decode()}\n\n"


async def _event_stream(flow: ResolvedFlow, user_input: str) -> AsyncIterator[str]:
    queue: asyncio.Queue[AgentEvent] = asyncio.Queue()

    async def sink(event: AgentEvent) -> None:
        await queue.put(event)

    agent: AgentLoop = _build_agent(flow)
    task: asyncio.Task[AgentResult] = asyncio.create_task(
        agent.run(user_input, on_event=sink, stream_tokens=True)
    )
    yield _sse("start", {"model": flow.agent.model, "tools": flow.tool_ids})

    try:
        while True:
            get: asyncio.Task[AgentEvent] = asyncio.create_task(queue.get())
            done, _pending = await asyncio.wait({get, task}, return_when=asyncio.FIRST_COMPLETED)
            if get in done:
                event: AgentEvent = get.result()
                yield _sse(event.kind, event.data)
                continue
            get.cancel()
            while not queue.empty():  # drain events emitted in the final turn
                event = queue.get_nowait()
                yield _sse(event.kind, event.data)
            error: BaseException | None = task.exception()
            if error is not None:
                log.warning("run_failed", error=str(error))
                yield _sse("error", {"message": f"{type(error).__name__}: {error}"})
            else:
                result: AgentResult = task.result()
                yield _sse(
                    "result",
                    {
                        "answer": result.answer,
                        "stopReason": result.stop_reason,
                        "turns": result.turns,
                        "tokens": result.tokens,
                        "costUsd": result.cost_usd,
                    },
                )
            break
    finally:
        if not task.done():  # client disconnected mid-run — stop generating
            task.cancel()


@app.post("/api/run")
async def run(request: RunRequest) -> StreamingResponse:
    try:
        flow: ResolvedFlow = resolve(request.graph)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return StreamingResponse(
        _event_stream(flow, request.user_input),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
