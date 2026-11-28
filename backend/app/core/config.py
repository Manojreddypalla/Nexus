from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    NEXUS_APP_NAME: str = "Nexus"
    NEXUS_ENV: str = "development"
    NEXUS_HOST: str = "0.0.0.0"
    NEXUS_PORT: int = 8000
    NEXUS_CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    NEXUS_SECRET_KEY: str = "dev-nexus-secret-key-change-in-production-64-chars-minimum-ok"
    NEXUS_CREDENTIAL_KEY: str = ""
    NEXUS_ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080  # 7 days

    DATABASE_URL: str = "sqlite:///./nexus_dev.db"
    NEXUS_STORAGE_DIR: str = str(Path(__file__).resolve().parents[3] / "storage")

    NEXUS_SYNC_CHECK_INTERVAL_SECONDS: int = 60
    NEXUS_DEMO_MODE_AVAILABLE: bool = True

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.NEXUS_CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.NEXUS_STORAGE_DIR)
        p.mkdir(parents=True, exist_ok=True)
        (p / "artwork").mkdir(parents=True, exist_ok=True)
        (p / "backups").mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
