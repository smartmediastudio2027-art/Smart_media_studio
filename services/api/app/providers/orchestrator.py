"""Bounded-concurrency generation with transient-failure failover."""
import asyncio
import inspect
import time
from dataclasses import dataclass

from app.providers.base import (
    GenerationRequest, GenerationResult, ProviderRejectedError,
    ProviderUnavailableError, ProviderOutcomeUnknownError,
)
from app.providers.registry import ProviderRegistry


@dataclass
class Circuit:
    failures: int = 0
    opened_until: float = 0.0


async def _emit_event(callback, event: dict) -> None:
    """Best-effort telemetry must never change generation or failover decisions."""
    if callback is None:
        return
    try:
        result = callback(event)
        if inspect.isawaitable(result):
            await result
    except Exception:
        # The worker logs persistence failures; generation must remain safe and bounded.
        return


class GenerationOrchestrator:
    def __init__(
        self,
        registry: ProviderRegistry,
        max_concurrent_jobs: int = 5,
        failure_threshold: int = 2,
        cooldown_seconds: float = 60.0,
        provider_timeout_seconds: float = 90.0,
    ) -> None:
        if max_concurrent_jobs < 1:
            raise ValueError("max_concurrent_jobs must be positive")
        if provider_timeout_seconds <= 0:
            raise ValueError("provider_timeout_seconds must be positive")
        self.registry = registry
        self._semaphore = asyncio.Semaphore(max_concurrent_jobs)
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.provider_timeout_seconds = provider_timeout_seconds
        self._circuits: dict[str, Circuit] = {}
        self._round_robin: dict[str, int] = {}

    def _rotated_candidates(self, modality: str, language: str, tier: str):
        candidates = self.registry.candidates(modality, language, tier)
        if not candidates:
            return candidates
        key = f"{modality}:{tier}"
        start = self._round_robin.get(key, 0) % len(candidates)
        self._round_robin[key] = (start + 1) % len(candidates)
        return candidates[start:] + candidates[:start]

    def _available(self, provider_id: str) -> bool:
        circuit = self._circuits.get(provider_id)
        return circuit is None or circuit.opened_until <= time.monotonic()

    def _record_success(self, provider_id: str) -> None:
        self._circuits.pop(provider_id, None)

    def _record_failure(self, provider_id: str) -> None:
        circuit = self._circuits.setdefault(provider_id, Circuit())
        circuit.failures += 1
        if circuit.failures >= self.failure_threshold:
            circuit.opened_until = time.monotonic() + self.cooldown_seconds

    async def submit(self, request: GenerationRequest, *, reserve_budget=None, release_budget=None, event_callback=None) -> GenerationResult:
        async with self._semaphore:
            primary = self._rotated_candidates(request.modality, request.language, "primary")
            standby = self._rotated_candidates(request.modality, request.language, "standby")
            last_error: Exception | None = None
            budget_denied = False
            attempted = set()
            for provider in primary + standby:
                provider_id = provider.descriptor.provider_id
                if provider_id in attempted or not self._available(provider_id):
                    continue
                attempted.add(provider_id)
                attempt_number = len(attempted)
                reserved = False
                try:
                    if provider.descriptor.pricing_model != "free":
                        estimator = getattr(provider, "estimate_max_cost_microusd", None)
                        if estimator is None or reserve_budget is None:
                            raise ProviderRejectedError("Paid provider has no verified maximum quote or budget gate.")
                        quote = estimator(request)
                        if inspect.isawaitable(quote):
                            quote = await quote
                        if not isinstance(quote, int) or isinstance(quote, bool) or quote < 0:
                            raise ProviderRejectedError("Paid provider returned an invalid maximum-cost quote.")
                        try:
                            await reserve_budget(provider_id, quote)
                        except Exception as exc:
                            budget_denied = True
                            last_error = exc
                            await _emit_event(event_callback, {
                                "provider_id": provider_id, "event_type": "budget_denied",
                                "attempt_number": attempt_number, "error_type": type(exc).__name__,
                            })
                            continue
                        reserved = True

                    started = time.monotonic()
                    outcome_event_recorded = False
                    await _emit_event(event_callback, {
                        "provider_id": provider_id, "event_type": "attempt_started",
                        "attempt_number": attempt_number,
                    })
                    try:
                        result = await asyncio.wait_for(provider.submit(request), timeout=self.provider_timeout_seconds)
                    except TimeoutError as exc:
                        duration_ms = max(0, int((time.monotonic() - started) * 1000))
                        self._record_failure(provider_id)
                        await _emit_event(event_callback, {
                            "provider_id": provider_id, "event_type": "outcome_unknown",
                            "attempt_number": attempt_number, "duration_ms": duration_ms,
                            "error_type": type(exc).__name__,
                        })
                        outcome_event_recorded = True
                        raise ProviderOutcomeUnknownError(
                            "Provider submission timed out; acceptance is unknown, so automatic failover is unsafe."
                        ) from exc
                    except (ProviderUnavailableError, ConnectionError) as exc:
                        duration_ms = max(0, int((time.monotonic() - started) * 1000))
                        self._record_failure(provider_id)
                        await _emit_event(event_callback, {
                            "provider_id": provider_id, "event_type": "transient_failure",
                            "attempt_number": attempt_number, "duration_ms": duration_ms,
                            "error_type": type(exc).__name__,
                        })
                        if reserved and release_budget is not None:
                            await release_budget(provider_id)
                        last_error = exc
                        continue

                    duration_ms = max(0, int((time.monotonic() - started) * 1000))
                    if result.provider_id != provider_id:
                        raise ProviderOutcomeUnknownError("Provider result identity mismatch; reservation retained for manual reconciliation.")
                    if provider.descriptor.pricing_model != "free" and result.cost_microusd is None:
                        raise ProviderOutcomeUnknownError("Paid provider completed without reporting actual cost; reservation retained for reconciliation.")
                    if provider.descriptor.pricing_model != "free" and result.cost_microusd > quote:
                        raise ProviderOutcomeUnknownError("Paid provider exceeded its reserved maximum; reservation retained for manual reconciliation.")
                    if provider.descriptor.pricing_model == "free" and result.cost_microusd not in (None, 0):
                        raise ProviderOutcomeUnknownError("Provider marked free reported a positive charge; manual reconciliation required.")
                    if result.status == "failed":
                        self._record_failure(provider_id)
                        await _emit_event(event_callback, {
                            "provider_id": provider_id, "event_type": "transient_failure",
                            "attempt_number": attempt_number, "duration_ms": duration_ms,
                            "error_type": "ProviderReportedFailure",
                        })
                        if reserved and release_budget is not None:
                            await release_budget(provider_id)
                        last_error = ProviderUnavailableError("Provider reported a failed generation.")
                        continue
                    self._record_success(provider_id)
                    await _emit_event(event_callback, {
                        "provider_id": provider_id, "event_type": "succeeded",
                        "attempt_number": attempt_number, "duration_ms": duration_ms,
                    })
                    return result
                except ProviderRejectedError:
                    if reserved and release_budget is not None:
                        await release_budget(provider_id)
                    raise
                except ProviderOutcomeUnknownError as exc:
                    if not outcome_event_recorded:
                        await _emit_event(event_callback, {
                            "provider_id": provider_id, "event_type": "outcome_unknown",
                            "attempt_number": attempt_number, "error_type": type(exc).__name__,
                        })
                    raise
            if budget_denied and not isinstance(last_error, (ProviderUnavailableError, ConnectionError)):
                raise ProviderRejectedError(f"Monthly budget denied paid dispatch: {last_error}")
            if last_error:
                raise ProviderUnavailableError("All eligible providers failed; job must remain queued for retry.") from last_error
            raise ProviderUnavailableError("No healthy, eligible provider is configured; job must remain queued.")
