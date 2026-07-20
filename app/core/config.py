from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SeatLock"
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://seatlock:seatlock@localhost:5432/seatlock"
    jwt_secret: str = Field(default="development-only-secret-change-me-now", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_days: int = Field(default=30, ge=1, le=365)
    reservation_ttl_minutes: int = Field(default=10, ge=1, le=60)
    max_seats_per_reservation: int = Field(default=10, ge=1, le=50)
    worker_interval_seconds: float = Field(default=10, ge=0.1, le=300)
    worker_batch_size: int = Field(default=100, ge=1, le=1000)
    worker_metrics_port: int = Field(default=9000, ge=1, le=65535)
    test_payment_success: bool = True
    email_enabled: bool = False
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from_email: str = "noreply@seatlock.local"
    smtp_from_name: str = "SeatLock"
    smtp_use_tls: bool = False
    smtp_start_tls: bool = False
    email_max_attempts: int = Field(default=5, ge=1, le=20)
    email_retry_base_seconds: int = Field(default=30, ge=1, le=3600)
    email_batch_size: int = Field(default=50, ge=1, le=500)
    frontend_base_url: str = "http://localhost:3000"
    log_level: str = "INFO"

    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("+asyncpg", "").replace("+aiosqlite", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
