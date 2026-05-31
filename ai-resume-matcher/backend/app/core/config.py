import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Resume Matcher API"
    environment: str = "local"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://ai_resume_matcher:ai_resume_matcher_password@postgres:5432/ai_resume_matcher"
    redis_url: str = "redis://localhost:6379/0"
    redis_cache_parsed_jd_ttl_seconds: int = 24 * 60 * 60
    redis_cache_market_analysis_ttl_seconds: int = 60 * 60
    redis_cache_llm_response_ttl_seconds: int = 60 * 60
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None
    local_storage_dir: Path = Path("uploads")
    max_resume_upload_size_bytes: int = 10 * 1024 * 1024
    llm_provider: str = "openai"
    llm_model: str | None = None
    openai_api_key: str | None = None
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2
    llm_retry_backoff_seconds: float = 0.5
    frontend_cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("frontend_cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str] | Any:
        if not isinstance(value, str):
            return value

        value = value.strip()
        if not value:
            return []

        if value.startswith("["):
            return json.loads(value)

        return [origin.strip() for origin in value.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
