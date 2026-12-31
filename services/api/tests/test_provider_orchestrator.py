import asyncio
from dataclasses import dataclass

import pytest

from app.providers.base import (
    GenerationRequest, GenerationResult, ProviderDescriptor,
    ProviderUnavailableError,
)
from app.providers.orchestrator import GenerationOrchestrator
from app.providers.registry import ProviderRegistry


@dataclass
class FakeProvider:
    descriptor: ProviderDescriptor
    should_fail: bool = False
    calls: int = 0

    async def submit(self, request):
        self.calls += 1
        if self.should_fail:
            raise ProviderUnavailableError("simulated outage")
        return GenerationResult(self.descriptor.provider_id, "job-1", "succeeded")


def test_registry_enforces_five_primary_and_seven_standby_slots():
    registry = ProviderRegistry()
    for index in range(5):
        registry.register(FakeProvider(ProviderDescriptor(
            f"p{index}", f"Primary {index}", ("video",), enabled=True, tier="primary"
        )))
    with pytest.raises(ValueError, match="capacity"):
        registry.register(FakeProvider(ProviderDescriptor(
            "p-over", "Overflow", ("video",), enabled=True, tier="primary"
        )))
    for index in range(7):
        registry.register(FakeProvider(ProviderDescriptor(
            f"s{index}", f"Standby {index}", ("video",), enabled=True, tier="standby"
        )))
    with pytest.raises(ValueError, match="capacity"):
        registry.register(FakeProvider(ProviderDescriptor(
            "s-over", "Overflow", ("video",), enabled=True, tier="standby"
        )))
    assert registry.counts() == {"primary": 5, "standby": 7}


def test_orchestrator_fails_over_from_unavailable_primary_to_standby():
    registry = ProviderRegistry()
    primary = FakeProvider(ProviderDescriptor("primary", "Primary", ("video",), enabled=True), should_fail=True)
    standby = FakeProvider(ProviderDescriptor("standby", "Standby", ("video",), enabled=True, tier="standby"))
    registry.register(primary)
    registry.register(standby)
    orchestrator = GenerationOrchestrator(registry)
    request = GenerationRequest("project-1", "video", "test", "fa")
    result = asyncio.run(orchestrator.submit(request))
    assert result.provider_id == "standby"
    assert primary.calls == 1
    assert standby.calls == 1


def test_orchestrator_rejects_nonpositive_concurrency():
    with pytest.raises(ValueError):
        GenerationOrchestrator(ProviderRegistry(), max_concurrent_jobs=0)
