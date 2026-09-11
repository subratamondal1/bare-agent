"""Self-registering tool registry with permission gating and async dispatch."""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol, get_type_hints

from pydantic import BaseModel, ValidationError


class Permission(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class ToolFunction(Protocol):
    __name__: str

    async def __call__(self, args: Any, /) -> Any: ...


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    name: str
    ok: bool
    content: Any = None
    error: str | None = None


Approver = Callable[[ToolCall], Awaitable[bool]]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[BaseModel] | None
    func: ToolFunction
    permission: Permission
    # Set only for externally-described tools (args_model is None): the JSON Schema
    # arrived over a wire instead of being derived from a Python class.
    parameters: dict[str, Any] | None = None

    @property
    def is_remote(self) -> bool:
        """Whether the tool's own implementation owns argument validation.

        A locally-defined tool is validated here, against its Pydantic model.
        A remote tool (MCP, OpenAPI, another agent) is validated by whatever is
        on the other end -- re-validating locally would duplicate the check and,
        worse, swallow the remote's own error response, which is often the thing
        the caller actually needs to see.
        """
        return self.args_model is None

    def json_schema(self) -> dict[str, Any]:
        parameters: dict[str, Any] = (
            {"type": "object", "properties": {}}
            if self.args_model is None
            else self.args_model.model_json_schema()
        )
        if self.parameters is not None:
            parameters = self.parameters
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": parameters,
            },
        }


def _extract_args_model(func: ToolFunction) -> type[BaseModel]:
    parameters: list[inspect.Parameter] = [
        parameter
        for parameter in inspect.signature(func).parameters.values()
        if parameter.name != "self"
    ]
    if len(parameters) != 1:
        raise ValueError(f"tool {func.__name__!r} must take exactly one Pydantic-model argument")
    annotation: Any = get_type_hints(func).get(parameters[0].name)
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    raise ValueError(f"tool {func.__name__!r} argument must be annotated with a BaseModel subclass")


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def tool(
        self, *, permission: Permission = Permission.ALLOW
    ) -> Callable[[ToolFunction], ToolFunction]:
        def decorator(func: ToolFunction) -> ToolFunction:
            description: str | None = inspect.getdoc(func)
            if not description:
                raise ValueError(
                    f"tool {func.__name__!r} needs a docstring; it becomes the LLM description"
                )
            self._tools[func.__name__] = Tool(
                name=func.__name__,
                description=description,
                args_model=_extract_args_model(func),
                func=func,
                permission=permission,
            )
            return func

        return decorator

    def register(
        self,
        *,
        name: str,
        description: str,
        parameters: dict[str, Any],
        func: ToolFunction,
        permission: Permission = Permission.ALLOW,
    ) -> Tool:
        """Register a tool that is DESCRIBED somewhere else.

        The `@tool()` decorator derives both the schema and the validation from a
        Python class, which only works when the tool is defined in this process.
        A tool reached over a protocol -- MCP, OpenAPI, another agent -- is instead
        described by a JSON Schema that arrives at runtime, and validated by the
        server that owns it. This is the seam for that case: hand over the schema
        and a coroutine, and `dispatch` passes the raw argument dict straight
        through.
        """
        if not description:
            raise ValueError(f"tool {name!r} needs a description; it is what the LLM reads")
        tool: Tool = Tool(
            name=name,
            description=description,
            args_model=None,
            func=func,
            permission=permission,
            parameters=parameters,
        )
        self._tools[name] = tool
        return tool

    def names(self) -> list[str]:
        return list(self._tools)

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def schema(self) -> list[dict[str, Any]]:
        return [tool.json_schema() for tool in self._tools.values()]

    async def dispatch(self, call: ToolCall, *, approver: Approver | None = None) -> ToolResult:
        tool: Tool | None = self._tools.get(call.name)
        if tool is None:
            return ToolResult(call.name, ok=False, error=f"unknown tool: {call.name!r}")

        if tool.permission is Permission.DENY:
            return ToolResult(call.name, ok=False, error="denied by policy")
        if tool.permission is Permission.ASK:
            is_approved: bool = await approver(call) if approver is not None else False
            if not is_approved:
                return ToolResult(call.name, ok=False, error="denied (no approval granted)")

        payload: BaseModel | dict[str, Any]
        if tool.args_model is None:
            payload = call.arguments  # the remote end validates; see Tool.is_remote
        else:
            try:
                payload = tool.args_model.model_validate(call.arguments)
            except ValidationError as error:
                return ToolResult(call.name, ok=False, error=f"invalid arguments: {error}")

        try:
            content: Any = await tool.func(payload)
        except Exception as error:
            return ToolResult(call.name, ok=False, error=f"{type(error).__name__}: {error}")

        return ToolResult(call.name, ok=True, content=content)
