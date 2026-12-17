from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_PREFIX = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        extra="ignore",
        case_sensitive=False,
    )

    database_url: SecretStr
    test_database_url: SecretStr | None = None

    jwt_secret: SecretStr
    access_token_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_days: int = Field(default=7, ge=1, le=30)
    cookie_secure: bool = False
    frontend_origin: str = "http://localhost:5173"

    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-haiku-5-5"
    anthropic_qa_model: str = "claude-haiku-5-5"
    llm_timeout_seconds: float = Field(default=2.5, gt=0, le=30)

    outro_window_seconds: int = Field(default=20, ge=5, le=120)
    host_grace_seconds: int = Field(default=30, ge=5, le=300)
    sentiment_window_seconds: int = Field(default=60, ge=10, le=600)
    batch_flush_seconds: float = Field(default=1.0, gt=0, le=10)
    batch_flush_events: int = Field(default=50, ge=1, le=1000)
    gateway_autotick: bool = True
    ws_queue_limit: int = Field(default=256, ge=4, le=4096)

    log_level: str = "INFO"
    bcrypt_rounds: int = Field(default=12, ge=4, le=16)
    rate_limit_enabled: bool = True
    media_dir: str = "media"
    seed_admin_password: SecretStr | None = None
    seed_host_password: SecretStr | None = None
    seed_codj_password: SecretStr | None = None
    seed_listener_password: SecretStr | None = None

    web_concurrency: int = 1

    @field_validator("jwt_secret")
    @classmethod
    def _strong_secret(cls, v: SecretStr) -> SecretStr:
        raw = v.get_secret_value()
        if len(raw.encode()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 bytes long")
        if raw.startswith(_PLACEHOLDER_PREFIX):
            raise ValueError("JWT_SECRET is still the .env.example placeholder; generate one")
        return v

    @field_validator("web_concurrency")
    @classmethod
    def _single_worker(cls, v: int) -> int:
        if v > 1:
            raise ValueError(
                "WEB_CONCURRENCY must be 1: live room state is held in memory in one process"
            )
        return v

    @field_validator("anthropic_api_key")
    @classmethod
    def _blank_key_is_none(cls, v: SecretStr | None) -> SecretStr | None:
        return v if v is not None and v.get_secret_value().strip() else None

    @property
    def llm_enabled(self) -> bool:
        return self.anthropic_api_key is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
