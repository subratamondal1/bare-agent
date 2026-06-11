from __future__ import annotations

import pytest
from pydantic import BaseModel, Field

from bare_agent import Permission, ToolCall, ToolRegistry, ToolResult


# Tool arg-models live at MODULE level — the real usage pattern. (Under
# `from __future__ import annotations`, get_type_hints resolves a tool's arg
# annotation against the module globals, so a function-local model wouldn't
# resolve. That's idiomatic anyway: you define tools at module scope.)
class EchoArgs(BaseModel):
    text: str = Field(description="text to echo")


class IntArg(BaseModel):
    x: int = Field(description="an integer")


def _echo_registry() -> ToolRegistry:
    reg: ToolRegistry = ToolRegistry()

    @reg.tool()
    async def echo(args: EchoArgs) -> str:
        """Echo the text back."""
        return args.text

    return reg


async def test_register_and_dispatch() -> None:
    reg: ToolRegistry = _echo_registry()
    assert reg.names() == ["echo"]
    result: ToolResult = await reg.dispatch(ToolCall(name="echo", arguments={"text": "hi"}))
    assert result.ok
    assert result.content == "hi"


async def test_schema_carries_docstring_and_params() -> None:
    reg: ToolRegistry = _echo_registry()
    schema: list[dict] = reg.schema()
    fn: dict = schema[0]["function"]
    assert fn["name"] == "echo"
    assert fn["description"] == "Echo the text back."
    assert "text" in fn["parameters"]["properties"]


async def test_unknown_tool_is_a_typed_failure() -> None:
    result: ToolResult = await _echo_registry().dispatch(ToolCall(name="nope", arguments={}))
    assert not result.ok
    assert result.error is not None
    assert "unknown tool" in result.error


async def test_invalid_arguments_is_a_typed_failure() -> None:
    result: ToolResult = await _echo_registry().dispatch(ToolCall(name="echo", arguments={}))
    assert not result.ok
    assert result.error is not None
    assert "invalid arguments" in result.error


async def test_tool_exception_never_escapes() -> None:
    reg: ToolRegistry = ToolRegistry()

    @reg.tool()
    async def boom(args: IntArg) -> int:
        """Always raises."""
        raise RuntimeError("kaboom")

    result: ToolResult = await reg.dispatch(ToolCall(name="boom", arguments={"x": 1}))
    assert not result.ok
    assert result.error is not None
    assert "RuntimeError" in result.error


async def test_deny_permission_blocks() -> None:
    reg: ToolRegistry = ToolRegistry()

    @reg.tool(permission=Permission.DENY)
    async def secret(args: IntArg) -> int:
        """Denied by policy."""
        return args.x

    result: ToolResult = await reg.dispatch(ToolCall(name="secret", arguments={"x": 1}))
    assert not result.ok
    assert result.error is not None
    assert "denied by policy" in result.error


async def test_ask_permission_consults_approver() -> None:
    reg: ToolRegistry = ToolRegistry()

    @reg.tool(permission=Permission.ASK)
    async def maybe(args: IntArg) -> int:
        """Runs only if approved."""
        return args.x

    denied: ToolResult = await reg.dispatch(ToolCall(name="maybe", arguments={"x": 5}))
    assert not denied.ok  # no approver -> denied

    async def approve(call: ToolCall) -> bool:
        return True

    allowed: ToolResult = await reg.dispatch(
        ToolCall(name="maybe", arguments={"x": 5}), approver=approve
    )
    assert allowed.ok
    assert allowed.content == 5


def test_tool_without_docstring_is_rejected() -> None:
    reg: ToolRegistry = ToolRegistry()

    with pytest.raises(ValueError):

        @reg.tool()
        async def nodoc(args: IntArg) -> int:
            return args.x
