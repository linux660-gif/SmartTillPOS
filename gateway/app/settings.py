"""Gateway settings, read from GATEWAY_* environment variables or a .env file (see .env.example)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

GATEWAY_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GATEWAY_", env_file=".env", extra="ignore")

    environment: Literal["dev", "prod"] = "dev"
    log_level: str = "INFO"
    routes_file: Path = GATEWAY_ROOT / "config" / "routes.yaml"


    jwks_url: str | None = None
    jwt_public_key_pem: str | None = None
    jwt_issuer: str = "smarttillpos-employees"
    jwt_audience: str = "smarttillpos"
    jwt_leeway_seconds: int = 10
    jwks_cache_seconds: float = 600.0
    jwks_min_refresh_seconds: float = 30.0
    jwks_timeout_seconds: float = 3.0

    default_timeout_seconds: float = 5.0
    connect_timeout_seconds: float = 2.0
    max_get_retries: int = 2
    retry_backoff_seconds: float = 0.1

  
    breaker_failure_threshold: int = 5
    breaker_reset_seconds: float = 30.0


    rate_limit_per_user: int = 300
    rate_limit_per_ip: int = 600
    rate_limit_login_per_ip: int = 10
    trust_forwarded_for: bool = False 


    max_body_bytes: int = 1_048_576
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])


    health_timeout_seconds: float = 2.0
    openapi_cache_seconds: float = 300.0
    openapi_fetch_timeout_seconds: float = 3.0

    @field_validator("jwt_public_key_pem", mode="before")
    @classmethod
    def _unescape_pem(cls, value: object) -> object:
       
        return value.replace("\\n", "\n") if isinstance(value, str) else value

    @model_validator(mode="after")
    def _check_auth_and_environment(self) -> Settings:
        if not self.jwks_url and not self.jwt_public_key_pem:
            raise ValueError("set GATEWAY_JWKS_URL or GATEWAY_JWT_PUBLIC_KEY_PEM")
        if self.environment == "prod":
            if not self.jwks_url:
                raise ValueError("GATEWAY_JWKS_URL is required when GATEWAY_ENVIRONMENT=prod")
            if "*" in self.cors_origins:
                raise ValueError("GATEWAY_CORS_ORIGINS must list origins explicitly in prod")
        return self
