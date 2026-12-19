from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime configuration. Secrets stay server-side and are never returned by the API."""

    model_config = SettingsConfigDict(env_prefix="FLOWMIND_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./data/flowmind.db"
    data_dir: Path = Path("./data")
    frontend_dist: Path = Path("../frontend/dist")
    max_upload_bytes: int = 20 * 1024 * 1024
    max_rows: int = 200_000
    max_field_chars: int = 400
    demo_session_limit: int = 200
    demo_ttl_hours: int = 24
    approval_ttl_minutes: int = 24 * 60
    token_ttl_hours: int = 24 * 30  # standard users; demo tokens live as long as the demo workspace
    auth_fail_limit: int = 10  # failed sign-ins per client per minute before 429
    demo_rate_limit: int = 6  # demo sessions per client per minute
    request_rate_limit: int = 600  # API requests per token per minute
    demo_max_upload_bytes: int = 2 * 1024 * 1024
    demo_max_datasets: int = 6
    demo_max_runs: int = 60
    agent_max_steps: int = 14
    agent_max_model_calls: int = 5
    sync_runs: bool = False  # run pipelines inline (tests, CLI)
    sql_allow_dir: Path | None = None  # read-only SQL sources must live here (sqlite)

    # Model provider. "offline" makes no external request at all.
    llm_provider: str = "offline"  # offline | huggingface | groq | ollama | replay
    llm_model: str = ""
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_timeout_s: float = 20.0
    llm_max_retries: int = 2
    llm_cooldown_s: float = 60.0
    llm_max_output_tokens: int = 400
    llm_token_ceiling: int = 20_000  # per process lifetime
    llm_cost_ceiling_usd: float = 0.50
    llm_price_in_per_mtok: float | None = None  # unknown stays unknown
    llm_price_out_per_mtok: float | None = None
    llm_replay_dir: Path = Path("./tests/replay")


@lru_cache
def get_settings() -> Settings:
    return Settings()
