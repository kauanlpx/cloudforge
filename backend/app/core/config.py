from functools import lru_cache
from typing import Annotated, List

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "CloudForge"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"

    jwt_secret_key: str = "dev-only-insecure-change-before-production-64-chars-minimum"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    password_pepper: str = ""

    cors_origins: Annotated[List[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    database_url: str = "sqlite:///./cloudforge_dev.db"
    redis_url: str = ""

    prometheus_url: str = ""
    grafana_url: str = ""
    loki_url: str = ""
    docker_proxy_url: str = ""
    kubeconfig_path: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    app_public_url: str = "http://localhost:8080"

    max_failed_login_attempts: int = 5
    lockout_minutes: int = 15

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors(cls, value: object) -> List[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return value
        return ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
