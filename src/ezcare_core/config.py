"""Validated settings for the local API."""

import re
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_CORS_ORIGINS = ("http://127.0.0.1:5173", "http://localhost:5173")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="EZCARE_",
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    supabase_url: str | None = None
    supabase_publishable_key: SecretStr | None = None

    @model_validator(mode="after")
    def validate_supabase(self) -> Self:
        if self.supabase_url is None and self.supabase_publishable_key is None:
            return self
        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", self.supabase_url or "")
        if match is None or int(match[1]) > 65535:
            raise ValueError("Supabase must use a canonical IPv4 loopback origin with a port")
        key = self.supabase_publishable_key
        if key is None or not re.fullmatch(
            r"sb_publishable_[A-Za-z0-9_-]{16,128}", key.get_secret_value()
        ):
            raise ValueError("Supabase requires a project publishable key")
        return self

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        message = "CORS origins must be explicit HTTP(S) loopback origins"
        for origin in origins:
            try:
                parsed = urlsplit(origin)
                host, port = parsed.hostname, parsed.port
            except ValueError:
                raise ValueError(message) from None

            if parsed.scheme not in {"http", "https"} or host not in LOOPBACK_HOSTS or port == 0:
                raise ValueError(message)

            authority = "[::1]" if host == "::1" else host
            default_port = 443 if parsed.scheme == "https" else 80
            if port is not None and port != default_port:
                authority = f"{authority}:{port}"
            if origin != f"{parsed.scheme}://{authority}":
                raise ValueError(message)
        return origins
