"""bare-agent: a framework-free agent runtime. Own the loop, not the framework."""

from __future__ import annotations

from bare_agent.budget import Budget, BudgetState, BudgetStop
from bare_agent.config import Settings, get_settings
from bare_agent.events import AgentEvent, EventSink, emit
from bare_agent.llm import LLMClient, LLMResponse, TokenSink, ToolCallRequest
from bare_agent.logging import configure_logging, get_logger
from bare_agent.loop import AgentLoop, AgentResult, CompletionClient
from bare_agent.registry import (
    Approver,
    Permission,
    Tool,
    ToolCall,
    ToolRegistry,
    ToolResult,
)
from bare_agent.transcript import ChatCompletionsTranscript, Transcript

__version__ = "0.0.2"

__all__ = [
    "AgentEvent",
    "AgentLoop",
    "AgentResult",
    "Approver",
    "Budget",
    "BudgetState",
    "BudgetStop",
    "ChatCompletionsTranscript",
    "CompletionClient",
    "EventSink",
    "LLMClient",
    "LLMResponse",
    "Permission",
    "Settings",
    "TokenSink",
    "Tool",
    "ToolCall",
    "ToolCallRequest",
    "ToolRegistry",
    "ToolResult",
    "Transcript",
    "__version__",
    "configure_logging",
    "emit",
    "get_logger",
    "get_settings",
]
