from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"

    database_url: str
    # Kept out of `public`, which Supabase exposes through its Data API.
    db_schema: str = "dorm"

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
    ai_evaluation_timeout_seconds: float = 100


@lru_cache
def get_settings() -> Settings:
    return Settings()
