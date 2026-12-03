"""Application configuration management using pydantic-settings."""

from typing import List
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_DEFAULT_SECRET = "dev-secret-key-change-in-production-1234567890"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    DATABASE_URL: str = "postgresql://mario:mariopassword@localhost:5432/mario_analytics"
    SECRET_KEY: str = DEV_DEFAULT_SECRET
    ENVIRONMENT: str = "development"
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:3000,http://localhost,http://127.0.0.1"
    )
    LOGIN_RATE_LIMIT_MAX: int = 10
    LOGIN_RATE_LIMIT_WINDOW_SEC: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a cleaned list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @model_validator(mode="after")
    def normalize_and_validate(self) -> "Settings":
        """Normalize Neon/Render postgres:// URLs and enforce strong production secrets."""
        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = self.DATABASE_URL.replace("postgres://", "postgresql://", 1)

        if self.ENVIRONMENT.lower() == "production" and self.SECRET_KEY == DEV_DEFAULT_SECRET:
            raise ValueError("SECRET_KEY must be overridden with a strong secret in production.")
        return self


def get_settings() -> Settings:
    """Return an instance of application settings."""
    return Settings()


settings = get_settings()
