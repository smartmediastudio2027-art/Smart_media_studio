"""Provider-neutral contracts. This module performs no network calls."""
from dataclasses import dataclass
from typing import Literal, Protocol, Sequence


Modality = Literal["text", "image", "audio", "video"]
GenerationStatus = Literal["queued", "running", "succeeded", "failed"]


@dataclass(frozen=True)
class ProviderDescriptor:
    provider_id: str
    display_name: str
    modalities: tuple[Modality, ...]
    supported_languages: tuple[str, ...] = ()
    pricing_model: str = "unknown"
    commercial_use_verified: bool = False
    enabled: bool = False


@dataclass(frozen=True)
class GenerationRequest:
    project_id: str
    modality: Modality
    prompt: str
    language: str
    output_format: str | None = None


@dataclass(frozen=True)
class GenerationResult:
    provider_id: str
    provider_job_id: str
    status: GenerationStatus
    output_asset_id: str | None = None


class GenerationProvider(Protocol):
    """Adapter contract implemented by a reviewed provider integration."""

    @property
    def descriptor(self) -> ProviderDescriptor: ...

    async def submit(self, request: GenerationRequest) -> GenerationResult: ...


class ProviderNotAvailableError(RuntimeError):
    """Raised when a requested provider is not configured and enabled."""
