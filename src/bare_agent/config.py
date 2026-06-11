"""Typed runtime configuration via Pydantic Settings. NEVER os.getenv().

Defaults are local-first: the agent runs on a local Ollama model at $0 with no
API key. To use a frontier model instead, set BARE_AGENT_MODEL to any LiteLLM
id (e.g. anthropic/claude-haiku-4-5) and export that provider's key — LiteLLM
reads it from the environment. Either way the loop code is unchanged.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BARE_AGENT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Model (local-first; point at any LiteLLM provider for frontier) ---
    model: str = Field(
        default="ollama_chat/qwen3",
        description=(
            "LiteLLM model id for the loop. Default is a LOCAL Ollama model ($0, no key). "
            "On an M1 Max 32GB, ollama_chat/qwen3:30b-a3b-thinking is the tool-calling sweet "
            "spot. For a frontier model set e.g. anthropic/claude-haiku-4-5 and export its key."
        ),
    )
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Ollama server URL; passed to LiteLLM as api_base for ollama_chat/ models.",
    )
    fallback_models: list[str] = Field(
        default_factory=list,
        description=(
            "Models LiteLLM falls back to, in order, if the primary errors after its retries. "
            'Set BARE_AGENT_FALLBACK_MODELS as a JSON list, e.g. ["anthropic/claude-haiku-4-5"].'
        ),
    )
    num_retries: int = Field(
        default=2, ge=0, description="LiteLLM transient-failure retries before falling back."
    )
    temperature: float | None = Field(
        default=None, description="Sampling temperature; None leaves the provider default."
    )
    reasoning_effort: str | None = Field(
        default=None,
        description=(
            "Passed to LiteLLM. On a local Ollama reasoning model (Qwen3.x) 'disable'/'minimal' "
            "maps to think:false, cutting the thinking trace off every call. None = provider default."
        ),
    )
    request_timeout_s: float = Field(default=120.0, gt=0, description="Per-LLM-call timeout.")

    # --- Budget (the loop stops on the FIRST axis to trip) ---
    max_turns: int = Field(default=8, gt=0, description="Maximum LLM turns per run.")
    max_tokens: int = Field(default=120_000, gt=0, description="Maximum cumulative tokens per run.")
    max_wallclock_s: float = Field(default=180.0, gt=0, description="Maximum wall-clock per run.")
    max_cost_usd: float = Field(
        default=0.50, gt=0, description="Hard cost cap per run in USD (0 on a local model)."
    )

    # --- Logging ---
    log_level: str = Field(default="INFO", description="structlog/stdlib level (DEBUG, INFO, ...).")
    log_json: bool = Field(default=False, description="Emit JSON logs (vs dev console).")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
