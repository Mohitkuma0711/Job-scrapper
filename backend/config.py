from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = Field(default="Resume Auto-Apply API", alias="APP_NAME")
    debug: bool = Field(default=True, alias="APP_DEBUG")

    supabase_db_url: Optional[str] = Field(default=None, alias="SUPABASE_DB_URL")

    jwt_secret_key: Optional[str] = Field(default=None, alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=60 * 24 * 7, alias="ACCESS_TOKEN_EXPIRE_MINUTES")

    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")

    cors_origins: Annotated[list[str], NoDecode] = Field(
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
