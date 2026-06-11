"""bare-agent — a framework-free agent runtime you can read, run, and leave.

A small library (the agent loop + tool registry + budget + LiteLLM gateway) you
import and call. You own main(); nothing calls you. Runs fully local on Ollama
at $0, or point it at any frontier model — same code.

    from bare_agent import AgentLoop, Budget, LLMClient, ToolRegistry, get_settings

See examples/quickstart.py for a complete agent in ~30 lines.
"""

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

__version__ = "0.0.1"

__all__ = [
    "AgentEvent",
    "AgentLoop",
    "AgentResult",
    "Approver",
    "Budget",
    "BudgetState",
    "BudgetStop",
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
    "__version__",
    "configure_logging",
    "emit",
    "get_logger",
    "get_settings",
]
