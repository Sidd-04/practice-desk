from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Practice Desk"
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "dev-secret-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    DATABASE_URL: str = (
        "postgresql+psycopg2://practicedesk:practicedesk@localhost:5432/practicedesk"
    )

    STORAGE_DIR: str = "./storage"
    MAX_FILE_SIZE_MB: int = 25
    MAX_PDFS_PER_CLIENT: int = 50

    WORKER_POLL_INTERVAL_SECONDS: float = 2.0
    WORKER_LEASE_SECONDS: int = 120
    WORKER_MAX_ATTEMPTS: int = 3
    WORKER_BACKOFF_BASE_SECONDS: int = 5

    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"

    TESSERACT_CMD: str = "tesseract"

    CACHE_TTL_SECONDS: int = 3600
    CACHE_MAX_ENTRIES_PER_CLIENT: int = 200


@lru_cache
def get_settings() -> Settings:
    return Settings()
