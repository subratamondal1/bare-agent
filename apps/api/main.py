"""Studio control plane. Run: make api (= uv run uvicorn apps.api.main:app --port 8000)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from apps.api.catalog import catalog_listing
from apps.api.eject import eject
from apps.api.graph import GraphSpec, ResolvedFlow, resolve_chain
from apps.api.runner import chain_event_stream
from bare_agent import get_settings

app: FastAPI = FastAPI(title="bare-agent studio api", version="0.0.1")

_SSE_HEADERS: dict[str, str] = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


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
        chain: list[ResolvedFlow] = resolve_chain(request.graph)
        code: str = eject(chain)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return CompileResponse(filename=f"{request.graph.name or 'agent'}.py", code=code)


@app.post("/api/run")
async def run(request: RunRequest) -> StreamingResponse:
    try:
        chain: list[ResolvedFlow] = resolve_chain(request.graph)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    stream: AsyncIterator[str]
    if get_settings().use_queue:
        from apps.api.queue import get_redis, queued_event_stream

        graph: dict[str, Any] = request.graph.model_dump(by_alias=True)
        stream = queued_event_stream(get_redis(), uuid4().hex, graph, request.user_input)
    else:
        stream = chain_event_stream(chain, request.user_input)

    return StreamingResponse(stream, media_type="text/event-stream", headers=_SSE_HEADERS)
