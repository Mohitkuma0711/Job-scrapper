from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = Field(default="Resume Auto-Apply API", alias="APP_NAME")
    debug: bool = Field(default=True, alias="APP_DEBUG")

    supabase_db_url: Optional[str] = Field(default=None, alias="SUPABASE_DB_URL")

    jwt_secret: str = Field(default="change-me", alias="JWT_SECRET")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7

    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"],
        alias="CORS_ORIGINS",
    )
    auto_apply_mode: str = Field(default="dry-run", alias="AUTO_APPLY_MODE")

    internshala_email: Optional[str] = Field(default=None, alias="INTERNSHALA_EMAIL")
    internshala_password: Optional[str] = Field(default=None, alias="INTERNSHALA_PASSWORD")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
