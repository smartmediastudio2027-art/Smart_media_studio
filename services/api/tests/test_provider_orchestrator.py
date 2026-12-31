import asyncio
from dataclasses import dataclass

import pytest

from app.providers.base import GenerationRequest, GenerationResult, ProviderDescriptor, ProviderUnavailableError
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
        registry.register(FakeProvider(ProviderDescriptor(f"p{index}", f"Primary {index}", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True)))
    with pytest.raises(ValueError, match="capacity"):
        registry.register(FakeProvider(ProviderDescriptor("p-over", "Overflow", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True)))
    for index in range(7):
        registry.register(FakeProvider(ProviderDescriptor(f"s{index}", f"Standby {index}", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby")))
    with pytest.raises(ValueError, match="capacity"):
        registry.register(FakeProvider(ProviderDescriptor("s-over", "Overflow", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby")))
    assert registry.counts() == {"primary": 5, "standby": 7}


def test_orchestrator_fails_over_from_unavailable_primary_to_standby():
    registry = ProviderRegistry()
    primary = FakeProvider(ProviderDescriptor("primary", "Primary", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True), should_fail=True)
    standby = FakeProvider(ProviderDescriptor("standby", "Standby", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby"))
    registry.register(primary)
    registry.register(standby)
    orchestrator = GenerationOrchestrator(registry)
    request = GenerationRequest("project-1", "video", "test", "fa")
    result = asyncio.run(orchestrator.submit(request))
    assert result.provider_id == "standby"
    assert primary.calls == 1
    assert standby.calls == 1


def test_orchestrator_round_robins_healthy_primary_providers():
    registry = ProviderRegistry()
    first = FakeProvider(ProviderDescriptor("first", "First", ("image",), pricing_model="free", commercial_use_verified=True, enabled=True))
    second = FakeProvider(ProviderDescriptor("second", "Second", ("image",), pricing_model="free", commercial_use_verified=True, enabled=True))
    registry.register(first)
    registry.register(second)
    orchestrator = GenerationOrchestrator(registry)
    request = GenerationRequest("project-1", "image", "test", "fa")

    async def run_twice():
        return [await orchestrator.submit(request), await orchestrator.submit(request)]

    results = asyncio.run(run_twice())
    assert [result.provider_id for result in results] == ["first", "second"]


def test_orchestrator_rejects_nonpositive_concurrency():
    with pytest.raises(ValueError):
        GenerationOrchestrator(ProviderRegistry(), max_concurrent_jobs=0)

def test_orchestrator_does_not_fail_over_when_submission_timeout_is_ambiguous():
    from app.providers.base import ProviderOutcomeUnknownError

    @dataclass
    class SlowProvider:
        descriptor: ProviderDescriptor
        calls: int = 0

        async def submit(self, request):
            self.calls += 1
            await asyncio.sleep(0.05)
            return GenerationResult(self.descriptor.provider_id, "slow-job", "succeeded")

    registry = ProviderRegistry()
    primary = SlowProvider(ProviderDescriptor("slow-primary", "Slow primary", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True))
    standby = FakeProvider(ProviderDescriptor("fast-standby", "Fast standby", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby"))
    registry.register(primary)
    registry.register(standby)
    orchestrator = GenerationOrchestrator(registry, provider_timeout_seconds=0.005)
    request = GenerationRequest("project-1", "video", "test", "fa")

    with pytest.raises(ProviderOutcomeUnknownError):
        asyncio.run(orchestrator.submit(request))

    assert primary.calls == 1
    assert standby.calls == 0


def test_orchestrator_rejects_nonpositive_provider_timeout():
    with pytest.raises(ValueError, match="provider_timeout_seconds"):
        GenerationOrchestrator(ProviderRegistry(), provider_timeout_seconds=0)
