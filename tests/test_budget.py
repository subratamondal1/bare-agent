from __future__ import annotations

from bare_agent import Budget, BudgetState, BudgetStop, get_settings


def _budget(**over: float) -> Budget:
    base: dict[str, float] = {
        "max_turns": 100,
        "max_tokens": 10_000,
        "max_wallclock_s": 100.0,
        "max_cost_usd": 10.0,
    }
    base.update(over)
    return Budget(
        max_turns=int(base["max_turns"]),
        max_tokens=int(base["max_tokens"]),
        max_wallclock_s=base["max_wallclock_s"],
        max_cost_usd=base["max_cost_usd"],
    )


def test_no_axis_tripped_initially() -> None:
    state: BudgetState = BudgetState(_budget())
    assert state.exceeded() is None


def test_turns_axis() -> None:
    state: BudgetState = BudgetState(_budget(max_turns=2))
    state.record_turn(tokens=1, cost_usd=0.0)
    assert state.exceeded() is None
    state.record_turn(tokens=1, cost_usd=0.0)
    assert state.exceeded() is BudgetStop.TURNS


def test_tokens_axis() -> None:
    state: BudgetState = BudgetState(_budget(max_tokens=50))
    state.record_turn(tokens=50, cost_usd=0.0)
    assert state.exceeded() is BudgetStop.TOKENS


def test_cost_axis() -> None:
    state: BudgetState = BudgetState(_budget(max_cost_usd=0.01))
    state.record_turn(tokens=1, cost_usd=0.02)
    assert state.exceeded() is BudgetStop.COST


def test_from_settings_threads_the_caps() -> None:
    settings = get_settings()
    budget: Budget = Budget.from_settings(settings)
    assert budget.max_turns == settings.max_turns
    assert budget.max_cost_usd == settings.max_cost_usd
