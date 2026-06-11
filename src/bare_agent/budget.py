"""Primitive ③ (part): the three-axis budget + hard cost cap for one agent run.

A run stops on the FIRST axis to trip — turns, tokens, wall-clock, or cost.
The state is a plain serializable dataclass so it checkpoints with the message
list (see loop.py): durability falls out for free.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import StrEnum


class BudgetStop(StrEnum):
    TURNS = "max_turns"
    TOKENS = "max_tokens"
    WALLCLOCK = "max_wallclock_s"
    COST = "max_cost_usd"


@dataclass(frozen=True)
class Budget:
    max_turns: int
    max_tokens: int
    max_wallclock_s: float
    max_cost_usd: float

    @classmethod
    def from_settings(cls, settings: object) -> Budget:
        """Build a Budget from a Settings-like object (duck-typed, no import cycle)."""
        return cls(
            max_turns=getattr(settings, "max_turns"),  # noqa: B009
            max_tokens=getattr(settings, "max_tokens"),  # noqa: B009
            max_wallclock_s=getattr(settings, "max_wallclock_s"),  # noqa: B009
            max_cost_usd=getattr(settings, "max_cost_usd"),  # noqa: B009
        )


@dataclass
class BudgetState:
    budget: Budget
    turns: int = 0
    tokens: int = 0
    cost_usd: float = 0.0
    _start: float = field(default_factory=time.monotonic)

    @property
    def elapsed_s(self) -> float:
        return time.monotonic() - self._start

    def record_turn(self, *, tokens: int, cost_usd: float) -> None:
        self.turns += 1
        self.tokens += tokens
        self.cost_usd += cost_usd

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
