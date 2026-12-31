import asyncio
from dataclasses import dataclass

import pytest

from app.providers.base import GenerationRequest, GenerationResult, ProviderDescriptor
from app.providers.orchestrator import GenerationOrchestrator
from app.providers.registry import ProviderRegistry
from test_provider_orchestrator import FakeProvider


def test_caller_cancellation_does_not_start_standby_provider():
    @dataclass
    class CancellableProvider:
        descriptor: ProviderDescriptor
        started: asyncio.Event
        cancelled: bool = False

        async def submit(self, request):
            self.started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise
            return GenerationResult(self.descriptor.provider_id, "never", "succeeded")

    async def scenario():
        started = asyncio.Event()
        registry = ProviderRegistry()
        primary = CancellableProvider(
            ProviderDescriptor("cancel-primary", "Cancellable primary", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True),
            started,
        )
        standby = FakeProvider(
            ProviderDescriptor("cancel-standby", "Standby", ("video",), pricing_model="free", commercial_use_verified=True, enabled=True, tier="standby")
        )
        registry.register(primary)
        registry.register(standby)
        orchestrator = GenerationOrchestrator(registry, provider_timeout_seconds=30)
        request = GenerationRequest("project-1", "video", "test", "fa")

        task = asyncio.create_task(orchestrator.submit(request))
        await asyncio.wait_for(started.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert primary.cancelled is True
        assert standby.calls == 0

    asyncio.run(scenario())
