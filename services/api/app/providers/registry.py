"""In-memory registry for reviewed provider adapters."""
from app.providers.base import GenerationProvider, ProviderDescriptor


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, GenerationProvider] = {}

    def register(self, provider: GenerationProvider) -> None:
        descriptor = provider.descriptor
        if not descriptor.provider_id or descriptor.provider_id in self._providers:
            raise ValueError("Provider ID must be non-empty and unique.")
        if not descriptor.enabled:
            raise ValueError("A disabled provider cannot be registered for execution.")
        self._providers[descriptor.provider_id] = provider

    def get(self, provider_id: str) -> GenerationProvider | None:
        return self._providers.get(provider_id)

    def list_descriptors(self) -> list[ProviderDescriptor]:
        return [provider.descriptor for provider in self._providers.values()]


provider_registry = ProviderRegistry()
