from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_PREFIX = "change-me"

LLM_PRESETS: dict[str, tuple[str, str]] = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.5-flash-lite"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "production"] = "development"
    database_url: SecretStr
    migration_database_url: SecretStr | None = None
    test_database_url: SecretStr | None = None

    jwt_secret: SecretStr
    access_token_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_days: int = Field(default=7, ge=1, le=30)
    cookie_secure: bool | None = None
    docs_enabled: bool | None = None
    frontend_origin: str = "http://localhost:5173"
    edge_shared_secret: SecretStr | None = None
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    llm_api_key: SecretStr | None = None
    llm_provider: str = "gemini"
    llm_model: str = ""
    llm_base_url: str = ""
    llm_timeout_seconds: float = Field(default=2.5, gt=0, le=30)
    llm_lounge_calls_per_hour: int = Field(default=120, ge=1)
    llm_daily_calls: int = Field(default=2000, ge=1)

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
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: SecretStr | None = None
    bootstrap_admin_name: str = "Administrator"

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

    @field_validator("database_url", "migration_database_url")
    @classmethod
    def _async_driver_url(cls, v: SecretStr | None) -> SecretStr | None:
        if v is None:
            return v
        raw = v.get_secret_value().strip()
        for prefix in ("postgres://", "postgresql://"):
            if raw.startswith(prefix):
                raw = "postgresql+asyncpg://" + raw[len(prefix) :]
                break
        raw = raw.replace("?sslmode=", "?ssl=").replace("&sslmode=", "&ssl=")
        return SecretStr(raw)

    @field_validator("web_concurrency")
    @classmethod
    def _single_worker(cls, v: int) -> int:
        if v > 1:
            raise ValueError(
                "WEB_CONCURRENCY must be 1: live room state is held in memory in one process"
            )
        return v

    @field_validator("cookie_secure", "docs_enabled", mode="before")
    @classmethod
    def _blank_flag_is_unset(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("edge_shared_secret")
    @classmethod
    def _edge_secret_is_strong(cls, v: SecretStr | None) -> SecretStr | None:
        if v is None or not v.get_secret_value().strip():
            return None
        raw = v.get_secret_value()
        if len(raw.encode()) < 32:
            raise ValueError("EDGE_SHARED_SECRET must be at least 32 bytes long")
        if raw.startswith(_PLACEHOLDER_PREFIX):
            raise ValueError("EDGE_SHARED_SECRET is still a placeholder; generate one")
        return v

    @field_validator("llm_api_key")
    @classmethod
    def _blank_key_is_none(cls, v: SecretStr | None) -> SecretStr | None:
        return v if v is not None and v.get_secret_value().strip() else None

    @field_validator("llm_provider")
    @classmethod
    def _provider_name(cls, v: str) -> str:
        return v.strip().lower()

    @model_validator(mode="after")
    def _cookie_matches_origin(self) -> Self:
        if self.cookie_secure is False and self.frontend_origin.lower().startswith("https://"):
            raise ValueError("COOKIE_SECURE=false cannot be used with an https FRONTEND_ORIGIN")
        return self

    @model_validator(mode="after")
    def _custom_provider_is_complete(self) -> Self:
        if self.llm_provider not in LLM_PRESETS and not (self.llm_base_url and self.llm_model):
            raise ValueError(
                "LLM_PROVIDER is not gemini, groq or openrouter: set LLM_BASE_URL and LLM_MODEL"
            )
        return self

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.app_env == "production" or self.frontend_origin.lower().startswith("https://")

    @property
    def api_docs_enabled(self) -> bool:
        if self.docs_enabled is not None:
            return self.docs_enabled
        return self.app_env != "production"

    @property
    def migration_url(self) -> str:
        chosen = self.migration_database_url or self.database_url
        return chosen.get_secret_value()

    @property
    def llm_enabled(self) -> bool:
        return self.llm_api_key is not None

    @property
    def llm_model_name(self) -> str:
        preset = LLM_PRESETS.get(self.llm_provider)
        return self.llm_model.strip() or (preset[1] if preset else "")

    @property
    def llm_endpoint(self) -> str:
        preset = LLM_PRESETS.get(self.llm_provider)
        return self.llm_base_url.strip() or (preset[0] if preset else "")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
