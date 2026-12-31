"""Provider-neutral contracts. No provider is contacted by importing this module."""
from dataclasses import dataclass
from typing import Literal, Protocol

Modality = Literal["text", "image", "audio", "video"]
GenerationStatus = Literal["queued", "running", "succeeded", "failed"]
ProviderTier = Literal["primary", "standby"]

@dataclass(frozen=True)
class ProviderDescriptor:
    provider_id: str
    display_name: str
    modalities: tuple[Modality, ...]
    supported_languages: tuple[str, ...] = ()
    pricing_model: str = "unknown"
    commercial_use_verified: bool = False
    enabled: bool = False
    tier: ProviderTier = "primary"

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
    output_text: str | None = None
    cost_microusd: int | None = None
    usage_quantity: int = 0
    usage_unit: str = "request"

class GenerationProvider(Protocol):
    @property
    def descriptor(self) -> ProviderDescriptor: ...
    async def estimate_max_cost_microusd(self, request: GenerationRequest) -> int: ...
    async def submit(self, request: GenerationRequest) -> GenerationResult: ...

class ProviderNotAvailableError(RuntimeError):
    """No eligible provider is configured and enabled."""

class ProviderUnavailableError(RuntimeError):
    """A transient provider outage, timeout, overload or rate limit."""

class ProviderRejectedError(RuntimeError):
    """A permanent request rejection; failover must not mask it."""

class ProviderOutcomeUnknownError(RuntimeError):
    """A timed-out submission may have been accepted; automatic failover is unsafe."""
