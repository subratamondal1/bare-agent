"""A lightweight event stream for surfacing agent progress to a UI.

The loop takes an optional EventSink and calls emit() at milestones (turn,
token, tool_call). When the sink is None — the plain library path — emit() is a
no-op, so the core behaves identically with zero UI coupling. A web layer (the
studio in apps/) passes a sink that pushes onto a queue and relays each event
over Server-Sent Events. This is the seam, and nothing more.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AgentEvent:
    kind: str
    data: dict[str, Any] = field(default_factory=dict)


EventSink = Callable[[AgentEvent], Awaitable[None]]


async def emit(sink: EventSink | None, kind: str, /, **data: Any) -> None:
    if sink is not None:
        await sink(AgentEvent(kind, data))
