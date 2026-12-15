from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_secret_key: str = "dev-insecure-secret-change-me"
    app_base_url: str = "http://localhost:3000"
    api_v1_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://safqati:safqati@localhost:5432/safqati"
    redis_url: str = "redis://localhost:6379/0"

    access_token_ttl_minutes: int = 10080
    password_reset_ttl_minutes: int = 60
    session_cookie_name: str = "safqati_session"
    session_cookie_secure: bool = False

    email_provider: str = "log"  # "log" | "smtp"
    email_from: str = "no-reply@safqati.local"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    ai_provider: str = "openai"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
