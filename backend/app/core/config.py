"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration for RK-NEURAL OS backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "RK-NEURAL OS"
    app_version: str = "0.4.0"
    app_env: Literal["development", "staging", "production"] = "development"
    debug: bool = True
    log_level: str = "INFO"

    api_v1_prefix: str = "/api/v1"
    host: str = "127.0.0.1"
    port: int = 8000

    cors_origins: Annotated[list[str], NoDecode] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]

    # PostgreSQL database settings (must be provided via environment / .env)
    database_url: str = Field(min_length=1)
    test_database_url: str | None = None
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)
    db_pool_recycle: int = Field(default=1800, ge=60, le=86400)
    db_pool_timeout: int = Field(default=30, ge=5, le=120)
    db_echo: bool = False

    # Phase 9/10 API Rate Limiting & Large-Document RAG Limits
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = Field(default=60, ge=1, le=10000)
    rate_limit_api_per_minute: int = Field(default=300, ge=1, le=10000)
    max_upload_bytes: int = Field(default=100 * 1024 * 1024, ge=1024 * 1024, le=512 * 1024 * 1024)
    embed_batch_size: int = Field(default=32, ge=1, le=100)
    rag_background_threshold_bytes: int = Field(default=2 * 1024 * 1024, ge=65536)
    redis_url: str | None = None
    trusted_hosts: Annotated[list[str], NoDecode] = [
        "127.0.0.1",
        "localhost",
        "testserver",
    ]

    @field_validator("trusted_hosts", mode="before")
    @classmethod
    def parse_trusted_hosts(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [h.strip() for h in value.split(",") if h.strip()]
        return value

    # JWT Security settings (must be provided via environment / .env)
    jwt_secret_key: str = Field(min_length=16)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)

    # Phase 4 LLM Provider & Orchestration Configuration (env-only secrets)
    default_llm_provider: str | None = None
    default_llm_model: str | None = None
    llm_request_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_retry_backoff_seconds: float = Field(default=0.75, ge=0.1, le=10.0)
    max_revisions_per_execution: int = Field(default=2, ge=0, le=5)

    # OpenAI
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_default_model: str = "gpt-4o-mini"

    # Anthropic
    anthropic_api_key: str | None = None
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_default_model: str = "claude-3-5-sonnet-latest"

    # Google Gemini (primary Phase 4 provider via official google-genai SDK)
    gemini_api_key: str | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    gemini_default_model: str = "gemini-helium"
    ai_context_max_messages: int = Field(default=20, ge=2, le=100)

    # Ollama (local LLM server — no API key required)
    ollama_base_url: str | None = None
    ollama_default_model: str = "llama3.1:8b"

    # Generic OpenAI-compatible endpoint (OpenRouter, Groq, DeepSeek, vLLM, etc.)
    openai_compatible_base_url: str | None = None
    openai_compatible_api_key: str | None = None
    openai_compatible_default_model: str = "gpt-4o-mini"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Parse comma-separated CORS origins from environment strings."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        """Reject empty or unmodified placeholder JWT secrets."""
        cleaned = value.strip()
        if cleaned == "replace-with-a-cryptographically-random-secret-key":
            raise ValueError(
                "JWT_SECRET_KEY must be replaced with a generated random secret"
            )
        return cleaned


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
