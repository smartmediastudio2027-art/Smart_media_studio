"""Allowlisted provider registry with explicit primary/standby capacity."""
from app.config import settings
from app.providers.base import GenerationProvider, Modality, ProviderDescriptor

MAX_PRIMARY_PROVIDERS = 5
MAX_STANDBY_PROVIDERS = 7

class ProviderRegistry:
    def __init__(self, *, allow_paid_providers: bool | None = None) -> None:
        self._providers: dict[str, GenerationProvider] = {}
        self.allow_paid_providers = settings.allow_paid_providers if allow_paid_providers is None else allow_paid_providers

    def register(self, provider: GenerationProvider) -> None:
        descriptor = provider.descriptor
        if not descriptor.provider_id or descriptor.provider_id in self._providers:
            raise ValueError("Provider ID must be non-empty and unique.")
        if not descriptor.enabled:
            raise ValueError("A disabled provider cannot be registered for execution.")
        if not descriptor.commercial_use_verified:
            raise ValueError("Provider commercial-use terms must be verified before registration.")
        if descriptor.pricing_model == "unknown":
            raise ValueError("Provider pricing must be verified before registration.")
        if descriptor.pricing_model != "free" and not self.allow_paid_providers:
            raise ValueError("Paid providers are disabled by the global spending safety switch.")
        primary_count = sum(p.descriptor.tier == "primary" for p in self._providers.values())
        standby_count = len(self._providers) - primary_count
        if descriptor.tier == "primary" and primary_count >= MAX_PRIMARY_PROVIDERS:
            raise ValueError("Primary provider capacity (5) is full.")
        if descriptor.tier == "standby" and standby_count >= MAX_STANDBY_PROVIDERS:
            raise ValueError("Standby provider capacity (7) is full.")
        self._providers[descriptor.provider_id] = provider

    def get(self, provider_id: str) -> GenerationProvider | None:
        return self._providers.get(provider_id)

    def list_descriptors(self) -> list[ProviderDescriptor]:
        return [provider.descriptor for provider in self._providers.values()]

    def candidates(self, modality: Modality, language: str, tier: str) -> list[GenerationProvider]:
        return [
            provider for provider in self._providers.values()
            if provider.descriptor.tier == tier
            and modality in provider.descriptor.modalities
            and (not provider.descriptor.supported_languages or language in provider.descriptor.supported_languages)
        ]

    def counts(self) -> dict[str, int]:
        return {
            "primary": sum(p.descriptor.tier == "primary" for p in self._providers.values()),
            "standby": sum(p.descriptor.tier == "standby" for p in self._providers.values()),
        }

provider_registry = ProviderRegistry()

# Opt-in local inference only. Importing the adapter performs no network calls.
if settings.ollama_enabled:
    from app.providers.ollama import OllamaTextProvider

    provider_registry.register(
        OllamaTextProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout_seconds=settings.ollama_timeout_seconds,
        )
    )
