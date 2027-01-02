from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

SupportedLanguage = Literal["fa", "en", "ar", "tr", "de", "fr"]


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserPublic(BaseModel):
    id: str
    email: EmailStr
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=5000)
    content_language: SupportedLanguage = "fa"
    voice_language: SupportedLanguage = "fa"
    subtitle_language: SupportedLanguage = "fa"


class ProjectPublic(BaseModel):
    id: str
    name: str
    description: str
    content_language: SupportedLanguage
    voice_language: SupportedLanguage
    subtitle_language: SupportedLanguage
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class GenerationJobCreate(BaseModel):
    project_id: str = Field(min_length=1, max_length=36)
    modality: Literal["text", "image", "audio", "video"]
    prompt: str = Field(min_length=1, max_length=10000)
    language: SupportedLanguage = "fa"
    output_format: str | None = Field(default=None, max_length=30)


class GenerationJobPublic(BaseModel):
    id: str
    project_id: str
    modality: Literal["text", "image", "audio", "video"]
    prompt: str
    language: SupportedLanguage
    output_format: str | None
    status: Literal["queued", "running", "succeeded", "failed"]
    attempts: int
    provider_id: str | None
    provider_job_id: str | None
    output_asset_id: str | None
    last_error: str | None
    claimed_at: datetime | None
    lease_expires_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
