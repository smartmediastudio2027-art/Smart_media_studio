from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Smart Media Studio API"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"
    database_url: str = "postgresql+psycopg://smart_media:replace-me@localhost:5432/smart_media_studio"
    jwt_secret_key: str = ""
    # Keep the signing algorithm fixed to prevent unsafe runtime algorithm overrides.
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_minutes: int = Field(default=20, gt=0, le=1440)
    redis_url: str = "redis://localhost:6379/0"
    media_storage_path: str = "./data/media"
    media_max_bytes: int = 52428800
    media_user_quota_bytes: int = 524288000
    # Optional existing local ONNX image moderation model. Blank means unavailable.
    # No model is downloaded and this setting does not enable production moderation.
    media_moderation_model_path: str = ""
    allow_paid_providers: bool = False
    # Optional local Ollama engine. Disabled by default; no model is pulled automatically.
    ollama_enabled: bool = False
    ollama_base_url: str = "http://ollama:11434"
    ollama_model: str = "qwen2.5:1.5b"
    ollama_timeout_seconds: int = 300
    # Local ASR is opt-in. No model weights or hosted API are downloaded/used by default.
    asr_enabled: bool = False
    asr_binary_path: str = "whisper-cli"
    asr_model_path: str = ""
    asr_timeout_seconds: int = 600
    asr_max_duration_seconds: int = 600

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
