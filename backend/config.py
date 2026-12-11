from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = Field(default="Resume Auto-Apply API", alias="APP_NAME")
    debug: bool = Field(default=True, alias="APP_DEBUG")
    trusted_proxy: bool = Field(default=False, alias="TRUSTED_PROXY")

    supabase_db_url: Optional[str] = Field(default=None, alias="SUPABASE_DB_URL")
    supabase_url: Optional[str] = Field(default=None, alias="SUPABASE_URL")
    supabase_service_role_key: Optional[str] = Field(default=None, alias="SUPABASE_SERVICE_ROLE_KEY")
    supabase_storage_bucket: str = Field(default="jobsdeck-private-resumes", alias="SUPABASE_STORAGE_BUCKET")

    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: Optional[str] = Field(default=None, alias="GEMINI_MODEL")

    gmail_client_id: Optional[str] = Field(default=None, alias="GMAIL_CLIENT_ID")
    gmail_client_secret: Optional[str] = Field(default=None, alias="GMAIL_CLIENT_SECRET")
    gmail_redirect_uri: Optional[str] = Field(default=None, alias="GMAIL_REDIRECT_URI")
    gmail_token_encryption_key: Optional[str] = Field(default=None, alias="GMAIL_TOKEN_ENCRYPTION_KEY")
    jwt_secret_key: Optional[str] = Field(default=None, alias="JWT_SECRET_KEY")
    frontend_base_url: str = Field(default="http://localhost:5173", alias="FRONTEND_BASE_URL")

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"],
        alias="CORS_ORIGINS",
    )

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
