from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration, loaded from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Database
    database_url: str = "postgresql+psycopg://asklio:asklio@localhost:5432/asklio"

    # Auth
    jwt_secret: str = "change-me-in-production-dev-only-0123456789"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days

    # OpenAI
    openai_api_key: str | None = None
    # gpt-4o-mini misread the vendor and optional rows on 2 of the 5 sample quotes at any
    # temperature; gpt-4.1-mini was clean on all of them.
    openai_model: str = "gpt-4.1-mini"

    # CORS — NoDecode lets us accept a plain comma-separated string instead of
    # the JSON list pydantic-settings would otherwise demand from env vars.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, value: object) -> object:
        """Allow CORS_ORIGINS to be provided as a comma-separated string."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
