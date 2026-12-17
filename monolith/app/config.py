from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"

    database_url: str
    database_sslmode: str = "require"  # Supabase; "disable" for the PostgreSQL container in Docker

    secret_key: str
    session_cookie_name: str = "session"
    session_ttl_hours: int = 8
    cookie_secure: bool = True

    documents_path: str = "./data/documents"
    max_upload_mb: int = 10

    ocr_service_url: str = "http://localhost:3000"
    ocr_service_token: str = ""
    ocr_timeout_seconds: float = 50

    ai_evaluation_url: str = "http://localhost:8001"
    ai_evaluation_token: str = ""
    ai_evaluation_timeout_seconds: float = 100


@lru_cache
def get_settings() -> Settings:
    return Settings()
