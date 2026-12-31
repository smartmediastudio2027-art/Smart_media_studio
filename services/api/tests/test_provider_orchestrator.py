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


def test_registry_blocks_paid_provider_by_default():
    registry = ProviderRegistry()
    paid = FakeProvider(
        ProviderDescriptor(
            "paid-provider", "Paid provider", ("video",), pricing_model="per_second",
            commercial_use_verified=True, enabled=True,
        )
    )
    with pytest.raises(ValueError, match="Paid providers are disabled"):
        registry.register(paid)


def test_registry_allows_paid_provider_only_when_explicitly_enabled():
    registry = ProviderRegistry(allow_paid_providers=True)
    paid = FakeProvider(
        ProviderDescriptor(
            "approved-paid-provider", "Approved paid provider", ("video",),
            pricing_model="per_second", commercial_use_verified=True, enabled=True,
        )
    )
    registry.register(paid)
    assert registry.counts() == {"primary": 1, "standby": 0}


def test_registry_rejects_unknown_pricing_or_unverified_commercial_terms():
    registry = ProviderRegistry()
    unknown_price = FakeProvider(
        ProviderDescriptor("unknown-price", "Unknown price", ("video",), commercial_use_verified=True, enabled=True)
    )
    unverified_rights = FakeProvider(
        ProviderDescriptor("unverified-rights", "Unverified rights", ("video",), pricing_model="free", enabled=True)
    )
    with pytest.raises(ValueError, match="pricing must be verified"):
        registry.register(unknown_price)
    with pytest.raises(ValueError, match="commercial-use terms"):
        registry.register(unverified_rights)


def test_paid_provider_requires_max_quote_and_budget_reservation_before_submit():
    @dataclass
    class PaidProvider:
        descriptor: ProviderDescriptor
        calls: int = 0

        async def estimate_max_cost_microusd(self, request):
            return 240_000

        async def submit(self, request):
            self.calls += 1
            return GenerationResult(
                self.descriptor.provider_id, "paid-job-1", "succeeded",
                cost_microusd=190_000, usage_quantity=1, usage_unit="image",
            )

    registry = ProviderRegistry(allow_paid_providers=True)
    provider = PaidProvider(ProviderDescriptor(
        "paid-quoted", "Paid quoted provider", ("image",),
        pricing_model="per_image", commercial_use_verified=True, enabled=True,
    ))
    registry.register(provider)
    orchestrator = GenerationOrchestrator(registry)
    reservations = []

    async def reserve(provider_id, maximum):
        reservations.append((provider_id, maximum))

    result = asyncio.run(orchestrator.submit(
        GenerationRequest("project-1", "image", "test", "fa"),
        reserve_budget=reserve,
    ))
    assert reservations == [("paid-quoted", 240_000)]
    assert result.cost_microusd == 190_000
    assert provider.calls == 1


def test_paid_provider_without_budget_gate_is_blocked_before_submit():
    @dataclass
    class PaidProvider:
        descriptor: ProviderDescriptor
        calls: int = 0

        async def estimate_max_cost_microusd(self, request):
            return 100_000

        async def submit(self, request):
            self.calls += 1
            return GenerationResult(self.descriptor.provider_id, "paid-job-2", "succeeded", cost_microusd=10)

    from app.providers.base import ProviderRejectedError

    registry = ProviderRegistry(allow_paid_providers=True)
    provider = PaidProvider(ProviderDescriptor(
        "paid-no-gate", "Paid without gate", ("image",),
        pricing_model="per_image", commercial_use_verified=True, enabled=True,
    ))
    registry.register(provider)
    with pytest.raises(ProviderRejectedError, match="budget gate"):
        asyncio.run(GenerationOrchestrator(registry).submit(
            GenerationRequest("project-1", "image", "test", "fa")
        ))
    assert provider.calls == 0


def test_paid_primary_failure_releases_reservation_before_free_standby():
    @dataclass
    class PaidUnavailable:
        descriptor: ProviderDescriptor
        calls: int = 0

        async def estimate_max_cost_microusd(self, request):
            return 150_000

        async def submit(self, request):
            self.calls += 1
            raise ProviderUnavailableError("primary temporarily unavailable")

    registry = ProviderRegistry(allow_paid_providers=True)
    primary = PaidUnavailable(ProviderDescriptor(
        "paid-primary", "Paid primary", ("image",),
        pricing_model="per_image", commercial_use_verified=True, enabled=True,
    ))
    standby = FakeProvider(ProviderDescriptor(
        "free-standby", "Free standby", ("image",),
        pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby",
    ))
    registry.register(primary)
    registry.register(standby)
    events = []

    async def reserve(provider_id, maximum):
        events.append(("reserve", provider_id, maximum))

    async def release(provider_id):
        events.append(("release", provider_id))

    result = asyncio.run(GenerationOrchestrator(registry).submit(
        GenerationRequest("project-1", "image", "test", "fa"),
        reserve_budget=reserve,
        release_budget=release,
    ))
    assert result.provider_id == "free-standby"
    assert events == [
        ("reserve", "paid-primary", 150_000),
        ("release", "paid-primary"),
    ]


def test_budget_denied_paid_primary_can_fall_back_to_free_standby():
    @dataclass
    class PaidProvider:
        descriptor: ProviderDescriptor
        calls: int = 0

        async def estimate_max_cost_microusd(self, request):
            return 80_000

        async def submit(self, request):
            self.calls += 1
            return GenerationResult(self.descriptor.provider_id, "should-not-run", "succeeded", cost_microusd=1)

    registry = ProviderRegistry(allow_paid_providers=True)
    primary = PaidProvider(ProviderDescriptor(
        "paid-over-budget", "Paid over budget", ("image",),
        pricing_model="per_image", commercial_use_verified=True, enabled=True,
    ))
    standby = FakeProvider(ProviderDescriptor(
        "free-fallback", "Free fallback", ("image",),
        pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby",
    ))
    registry.register(primary)
    registry.register(standby)

    async def deny_budget(provider_id, maximum):
        raise ValueError("monthly limit reached")

    result = asyncio.run(GenerationOrchestrator(registry).submit(
        GenerationRequest("project-1", "image", "test", "fa"),
        reserve_budget=deny_budget,
    ))
    assert result.provider_id == "free-fallback"
    assert primary.calls == 0
    assert standby.calls == 1


def test_registry_health_snapshot_only_calls_explicit_non_billable_probes():
    class ProbeProvider:
        def __init__(self, descriptor, status, supported=True):
            self.descriptor = descriptor
            self.status = status
            self.health_check_non_billable = supported
            self.calls = 0

        async def health_check(self):
            self.calls += 1
            return {"status": self.status, "model_available": self.status == "healthy"}

    registry = ProviderRegistry()
    healthy = ProbeProvider(ProviderDescriptor(
        "probe-healthy", "Probe healthy", ("text",),
        pricing_model="free", commercial_use_verified=True, enabled=True,
    ), "healthy")
    unsupported = ProbeProvider(ProviderDescriptor(
        "probe-unsupported", "Probe unsupported", ("text",),
        pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby",
    ), "healthy", supported=False)
    registry.register(healthy)
    registry.register(unsupported)
    result = asyncio.run(registry.health_snapshot())
    by_id = {item["provider_id"]: item for item in result}
    assert by_id["probe-healthy"]["status"] == "healthy"
    assert by_id["probe-healthy"]["model_available"] is True
    assert by_id["probe-unsupported"]["status"] == "not_supported"
    assert healthy.calls == 1
    assert unsupported.calls == 0


def test_orchestrator_emits_safe_attempt_events_for_failover_and_success():
    registry = ProviderRegistry()
    primary = FakeProvider(ProviderDescriptor(
        "event-primary", "Event primary", ("video",),
        pricing_model="free", commercial_use_verified=True, enabled=True,
    ), should_fail=True)
    standby = FakeProvider(ProviderDescriptor(
        "event-standby", "Event standby", ("video",),
        pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby",
    ))
    registry.register(primary)
    registry.register(standby)
    captured = []

    async def collect(event):
        captured.append(event)

    result = asyncio.run(GenerationOrchestrator(registry).submit(
        GenerationRequest("project-1", "video", "secret prompt must not be logged", "fa"),
        event_callback=collect,
    ))
    assert result.provider_id == "event-standby"
    assert [event["event_type"] for event in captured] == [
        "attempt_started", "transient_failure", "attempt_started", "succeeded",
    ]
    assert [event["provider_id"] for event in captured] == [
        "event-primary", "event-primary", "event-standby", "event-standby",
    ]
    assert all("prompt" not in event and "secret" not in str(event) for event in captured)


def test_orchestrator_does_not_fail_over_when_timeout_outcome_is_unknown_and_records_it():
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
    primary = SlowProvider(ProviderDescriptor(
        "event-slow-primary", "Slow primary", ("video",),
        pricing_model="free", commercial_use_verified=True, enabled=True,
    ))
    standby = FakeProvider(ProviderDescriptor(
        "event-fast-standby", "Fast standby", ("video",),
        pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby",
    ))
    registry.register(primary)
    registry.register(standby)
    captured = []

    async def collect(event):
        captured.append(event)

    with pytest.raises(ProviderOutcomeUnknownError):
        asyncio.run(GenerationOrchestrator(registry, provider_timeout_seconds=0.005).submit(
            GenerationRequest("project-1", "video", "test", "fa"),
            event_callback=collect,
        ))
    assert primary.calls == 1
    assert standby.calls == 0
    assert [event["event_type"] for event in captured] == ["attempt_started", "outcome_unknown"]


def test_provider_failed_status_records_transient_failure_and_uses_standby():
    primary = FakeProvider(ProviderDescriptor(
        "reported-failure-primary", "Primary", ("video",),
        pricing_model="free", commercial_use_verified=True, enabled=True,
    ))
    standby = FakeProvider(ProviderDescriptor(
        "reported-failure-standby", "Standby", ("video",),
        pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby",
    ))

    async def fail_with_result(request):
        primary.calls += 1
        return GenerationResult("reported-failure-primary", "failed-job", "failed")

    primary.submit = fail_with_result
    registry = ProviderRegistry()
    registry.register(primary)
    registry.register(standby)
    captured = []
    async def collect(event):
        captured.append(event)

    result = asyncio.run(GenerationOrchestrator(registry).submit(
        GenerationRequest("project-1", "video", "test", "fa"),
        event_callback=collect,
    ))
    assert result.provider_id == "reported-failure-standby"
    assert [event["event_type"] for event in captured] == [
        "attempt_started", "transient_failure", "attempt_started", "succeeded",
    ]
