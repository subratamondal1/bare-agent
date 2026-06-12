"""Optional event stream for surfacing agent progress to a UI."""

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
