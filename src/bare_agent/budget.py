"""Governance for a single agent run: three resource axes, a hard cost cap, and a cycle guard."""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum


class BudgetStop(StrEnum):
    TURNS = "max_turns"
    TOKENS = "max_tokens"
    WALLCLOCK = "max_wallclock_s"
    COST = "max_cost_usd"
    CYCLE = "cycle"


@dataclass(frozen=True)
class Budget:
    max_turns: int
    max_tokens: int
    max_wallclock_s: float
    max_cost_usd: float
    # How many times the SAME tool may be called with the SAME arguments before the
    # run is stopped as a loop. A knob, not a module constant, because the right
    # value is task-shaped: a retry-heavy scraper wants more, a demo that must stop
    # on a fixed turn count wants it disabled (0 or a value above max_turns).
    max_identical_calls: int = 3

    @classmethod
    def from_settings(cls, settings: object) -> Budget:
        return cls(
            max_turns=getattr(settings, "max_turns"),  # noqa: B009
            max_tokens=getattr(settings, "max_tokens"),  # noqa: B009
            max_wallclock_s=getattr(settings, "max_wallclock_s"),  # noqa: B009
            max_cost_usd=getattr(settings, "max_cost_usd"),  # noqa: B009
            max_identical_calls=getattr(settings, "max_identical_calls", 3),
        )


@dataclass
class BudgetState:
    budget: Budget
    turns: int = 0
    tokens: int = 0
    cost_usd: float = 0.0
    _start: float = field(default_factory=time.monotonic)
    _calls: Counter[str] = field(default_factory=Counter)

    @property
    def elapsed_s(self) -> float:
        return time.monotonic() - self._start

    def record_turn(self, *, tokens: int, cost_usd: float) -> None:
        self.turns += 1
        self.tokens += tokens
        self.cost_usd += cost_usd

    def record_call(self, signature: str) -> bool:
        """Count one tool call; True once this exact call has repeated too often.

        `max_identical_calls <= 0` disables the guard entirely -- termination is
        then left to the other four axes.
        """
        limit: int = self.budget.max_identical_calls
        if limit <= 0:
            return False
        self._calls[signature] += 1
        return self._calls[signature] >= limit

    def exceeded(self) -> BudgetStop | None:
        if self.turns >= self.budget.max_turns:
            return BudgetStop.TURNS
        if self.tokens >= self.budget.max_tokens:
            return BudgetStop.TOKENS
        if self.elapsed_s >= self.budget.max_wallclock_s:
            return BudgetStop.WALLCLOCK
        if self.cost_usd >= self.budget.max_cost_usd:
            return BudgetStop.COST
        return None
