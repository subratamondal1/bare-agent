"""How a turn becomes messages -- the seam between the loop and a provider's wire format."""

from __future__ import annotations

from typing import Any, Protocol

import orjson
from pydantic import BaseModel

from bare_agent.llm import LLMResponse, ToolCallRequest
from bare_agent.registry import ToolResult


class Transcript(Protocol):
    """Owns the shape of the `messages` list the loop reducer folds over.

    The loop decides WHEN to append; a Transcript decides WHAT the appended
    message looks like. That split is what keeps the loop provider-agnostic:
    Chat Completions represents an assistant turn as one message with a
    `tool_calls` array, the OpenAI Responses API represents the same turn as
    N+1 separate items, and a local model may want neither. Swapping the
    Transcript swaps the wire format without touching control flow.
    """

    def seed(self, system_prompt: str, user_input: str) -> list[dict[str, Any]]: ...

    def assistant_message(self, response: LLMResponse) -> list[dict[str, Any]]: ...

    def tool_message(self, call: ToolCallRequest, result: ToolResult) -> dict[str, Any]: ...


def result_to_text(result: ToolResult) -> str:
    if not result.ok:
        return orjson.dumps({"error": result.error}).decode()
    content: Any = result.content
    if isinstance(content, BaseModel):
        return content.model_dump_json()
    if isinstance(content, str):
        return content
    return orjson.dumps(content, default=str).decode()


class ChatCompletionsTranscript:
    """The OpenAI Chat Completions shape -- the default, and what LiteLLM speaks.

    Successful tool output is fenced in `<untrusted_tool_output>` so a prompt
    injection inside a tool result reads as data rather than instruction. Errors
    are left unfenced: they are our own text, not the remote's.
    """

    def seed(self, system_prompt: str, user_input: str) -> list[dict[str, Any]]:
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ]

    def assistant_message(self, response: LLMResponse) -> list[dict[str, Any]]:
        return [
            {
                "role": "assistant",
                "content": response.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {"name": call.name, "arguments": call.arguments},
                    }
                    for call in response.tool_calls
                ],
            }
        ]

    def tool_message(self, call: ToolCallRequest, result: ToolResult) -> dict[str, Any]:
        text: str = result_to_text(result)
        content: str = (
            text if not result.ok else f"<untrusted_tool_output>\n{text}\n</untrusted_tool_output>"
        )
        return {"role": "tool", "tool_call_id": call.id, "content": content}
