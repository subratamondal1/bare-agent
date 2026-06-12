"""Typed runtime configuration via Pydantic Settings."""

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

    model: str = Field(
        default="ollama_chat/qwen3",
        description=(
            "LiteLLM model id. Local Ollama by default ($0, no key); any frontier id "
            "(e.g. anthropic/claude-haiku-4-5) with its provider key exported."
        ),
    )
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Ollama server URL, passed as api_base for ollama_chat/ models.",
    )
    fallback_models: list[str] = Field(
        default_factory=list,
        description='Ordered fallback model ids, e.g. ["anthropic/claude-haiku-4-5"].',
    )
    num_retries: int = Field(
        default=2, ge=0, description="LiteLLM transient-failure retries before falling back."
    )
    temperature: float | None = Field(
        default=None, description="Sampling temperature; None = provider default."
    )
    reasoning_effort: str | None = Field(
        default=None,
        description=(
            "Passed to LiteLLM; on Ollama Qwen3.x 'disable' maps to think:false. "
            "None = provider default."
        ),
    )
    request_timeout_s: float = Field(default=120.0, gt=0, description="Per-LLM-call timeout.")

    max_turns: int = Field(default=8, gt=0, description="Maximum LLM turns per run.")
    max_tokens: int = Field(default=120_000, gt=0, description="Maximum cumulative tokens per run.")
    max_wallclock_s: float = Field(default=180.0, gt=0, description="Maximum wall-clock per run.")
    max_cost_usd: float = Field(default=0.50, gt=0, description="Hard cost cap per run in USD.")

    use_queue: bool = Field(
        default=False,
        description="Run agents via a Redis job queue + worker pool (KEDA-scalable) instead of inline.",
    )
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis DSN for the run queue + event pub/sub.",
    )
    runs_queue_key: str = Field(
        default="bare-agent:runs:pending",
        description="Redis list the API LPUSHes runs to and KEDA scales the worker on.",
    )

    log_level: str = Field(default="INFO", description="structlog/stdlib level.")
    log_json: bool = Field(default=False, description="Emit JSON logs.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
