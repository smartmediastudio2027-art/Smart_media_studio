"""Optional local Ollama text-generation adapter.

No network call occurs at import time. The adapter is registered only when
OLLAMA_ENABLED=true and the pinned model is selected.
"""
from uuid import uuid4

import httpx

from app.providers.base import (
    GenerationRequest,
    GenerationResult,
    ProviderDescriptor,
    ProviderOutcomeUnknownError,
    ProviderRejectedError,
    ProviderUnavailableError,
)

_LANGUAGE_NAMES = {
    "fa": "Persian",
    "en": "English",
    "ar": "Arabic",
    "tr": "Turkish",
    "de": "German",
    "fr": "French",
}


class OllamaTextProvider:
    health_check_non_billable = True

    def __init__(
        self,
        *,
        base_url: str = "http://ollama:11434",
        model: str = "qwen2.5:1.5b",
        timeout_seconds: float = 300.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if model != "qwen2.5:1.5b":
            raise ValueError("Only the reviewed Qwen2.5 1.5B Apache-2.0 model is allowlisted.")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    @property
    def descriptor(self) -> ProviderDescriptor:
        return ProviderDescriptor(
            provider_id="ollama-qwen2.5-1.5b-local",
            display_name="Ollama · Qwen2.5 1.5B (local)",
            modalities=("text",),
            supported_languages=("fa", "en", "ar", "tr", "de", "fr"),
            pricing_model="free",
            commercial_use_verified=True,
            enabled=True,
            tier="primary",
        )

    async def estimate_max_cost_microusd(self, request: GenerationRequest) -> int:
        return 0

    async def health_check(self) -> dict[str, str | bool]:
        """Non-billable local daemon/model availability check; never runs inference."""
        timeout = httpx.Timeout(2.5, connect=1.0)
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self.transport) as client:
                response = await client.get(f"{self.base_url}/api/tags")
            if response.status_code >= 500 or response.status_code in (408, 425, 429):
                return {"status": "unavailable", "model_available": False}
            if response.status_code >= 400:
                return {"status": "unavailable", "model_available": False}
            data = response.json()
            models = data.get("models", []) if isinstance(data, dict) else []
            installed = any(
                isinstance(item, dict)
                and (item.get("name") == self.model or item.get("model") == self.model)
                for item in models
            )
            return {
                "status": "healthy" if installed else "degraded",
                "model_available": installed,
            }
        except (httpx.HTTPError, ValueError, TypeError):
            return {"status": "unavailable", "model_available": False}

    async def submit(self, request: GenerationRequest) -> GenerationResult:
        if request.modality != "text":
            raise ProviderRejectedError("Ollama Qwen adapter supports text generation only.")
        if request.language not in _LANGUAGE_NAMES:
            raise ProviderRejectedError("Requested language is not supported by this adapter.")
        if not request.prompt.strip() or len(request.prompt) > 10000:
            raise ProviderRejectedError("Prompt must contain 1..10000 characters.")

        payload = {
            "model": self.model,
            "system": (
                "You are the text-generation engine of Smart Media Studio. "
                f"Write the complete answer in {_LANGUAGE_NAMES[request.language]}. "
                "Follow the user's requested format. Do not claim facts you cannot verify."
            ),
            "prompt": request.prompt,
            "stream": False,
            "keep_alive": "5m",
            "options": {"temperature": 0.7, "num_predict": 1024, "num_ctx": 4096},
        }
        timeout = httpx.Timeout(self.timeout_seconds, connect=5.0)
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                transport=self.transport,
            ) as client:
                response = await client.post(f"{self.base_url}/api/generate", json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise ProviderUnavailableError("Local Ollama service is not reachable.") from exc
        except httpx.ReadTimeout as exc:
            # The model may still have completed the request; automatic retry
            # could create duplicate work, so the worker must reconcile manually.
            raise ProviderOutcomeUnknownError(
                "Ollama response timed out after dispatch; completion outcome is unknown."
            ) from exc
        except httpx.TimeoutException as exc:
            raise ProviderOutcomeUnknownError(
                "Ollama request timed out after dispatch; completion outcome is unknown."
            ) from exc
        except httpx.TransportError as exc:
            raise ProviderUnavailableError("Local Ollama transport failed.") from exc

        if response.status_code == 404:
            raise ProviderRejectedError(
                f"Local model {self.model} is not installed. Pull the pinned model before enabling generation."
            )
        if response.status_code in (408, 425, 429) or response.status_code >= 500:
            raise ProviderUnavailableError(f"Ollama returned transient HTTP {response.status_code}.")
        if response.status_code >= 400:
            raise ProviderRejectedError(f"Ollama rejected the request with HTTP {response.status_code}.")

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderRejectedError("Ollama returned invalid JSON.") from exc
        if not isinstance(data, dict):
            raise ProviderRejectedError("Ollama returned an invalid response shape.")

        output = data.get("response")
        if not isinstance(output, str) or not output.strip() or len(output) > 2_000_000:
            raise ProviderRejectedError("Ollama returned empty or oversized text output.")
        prompt_tokens = data.get("prompt_eval_count", 0)
        output_tokens = data.get("eval_count", 0)
        if (
            not isinstance(prompt_tokens, int) or isinstance(prompt_tokens, bool) or prompt_tokens < 0
            or not isinstance(output_tokens, int) or isinstance(output_tokens, bool) or output_tokens < 0
        ):
            raise ProviderRejectedError("Ollama returned invalid usage counters.")

        return GenerationResult(
            provider_id=self.descriptor.provider_id,
            provider_job_id=str(data.get("created_at") or uuid4()),
            status="succeeded",
            output_text=output,
            cost_microusd=0,
            usage_quantity=prompt_tokens + output_tokens,
            usage_unit="tokens",
        )
