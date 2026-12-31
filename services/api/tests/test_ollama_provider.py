import asyncio
import json

import httpx
import pytest

from app.providers.base import GenerationRequest, ProviderOutcomeUnknownError, ProviderRejectedError, ProviderUnavailableError
from app.providers.ollama import OllamaTextProvider


def request():
    return GenerationRequest(
        project_id="project-1",
        modality="text",
        prompt="برای یک ویدئوی کوتاه درباره حقوق مستأجر سناریو بنویس.",
        language="fa",
    )


def test_ollama_provider_returns_text_and_token_usage():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["payload"] = json.loads(request.content)
        return httpx.Response(200, json={
            "response": "سناریوی آزمایشی فارسی",
            "created_at": "2026-12-31T12:00:00Z",
            "prompt_eval_count": 25,
            "eval_count": 42,
            "done": True,
        })

    provider = OllamaTextProvider(transport=httpx.MockTransport(handler))
    result = asyncio.run(provider.submit(request()))

    assert seen["url"].endswith("/api/generate")
    assert seen["payload"]["model"] == "qwen2.5:1.5b"
    assert seen["payload"]["stream"] is False
    assert "Persian" in seen["payload"]["system"]
    assert result.output_text == "سناریوی آزمایشی فارسی"
    assert result.cost_microusd == 0
    assert result.usage_quantity == 67
    assert result.usage_unit == "tokens"
    assert result.provider_id == provider.descriptor.provider_id


def test_ollama_provider_rejects_non_text_and_empty_output():
    provider = OllamaTextProvider(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"response": "  "})
    ))
    with pytest.raises(ProviderRejectedError):
        asyncio.run(provider.submit(request()))

    image_request = GenerationRequest(
        project_id="project-1", modality="image", prompt="image", language="fa"
    )
    with pytest.raises(ProviderRejectedError):
        asyncio.run(provider.submit(image_request))


def test_ollama_provider_maps_connection_failure_to_unavailable():
    def handler(request):
        raise httpx.ConnectError("connection refused")

    provider = OllamaTextProvider(transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderUnavailableError):
        asyncio.run(provider.submit(request()))


def test_ollama_provider_treats_read_timeout_as_unknown_outcome():
    def handler(request):
        raise httpx.ReadTimeout("request may have completed")

    provider = OllamaTextProvider(transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderOutcomeUnknownError):
        asyncio.run(provider.submit(request()))


def test_ollama_provider_explains_missing_model():
    provider = OllamaTextProvider(transport=httpx.MockTransport(
        lambda request: httpx.Response(404, json={"error": "model not found"})
    ))
    with pytest.raises(ProviderRejectedError, match="not installed"):
        asyncio.run(provider.submit(request()))


def test_ollama_provider_only_allows_reviewed_model():
    with pytest.raises(ValueError, match="allowlisted"):
        OllamaTextProvider(model="unreviewed-model")


def test_ollama_provider_rejects_non_object_json_response():
    provider = OllamaTextProvider(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=["unexpected"])
    ))
    with pytest.raises(ProviderRejectedError, match="response shape"):
        asyncio.run(provider.submit(request()))


def test_ollama_health_check_reports_installed_model_without_generation():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:1.5b"}]})

    provider = OllamaTextProvider(transport=httpx.MockTransport(handler))
    result = asyncio.run(provider.health_check())
    assert result == {"status": "healthy", "model_available": True}
    assert seen == [("GET", "/api/tags")]


def test_ollama_health_check_reports_missing_model_as_degraded():
    provider = OllamaTextProvider(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"models": [{"name": "other-model"}]})
    ))
    assert asyncio.run(provider.health_check()) == {
        "status": "degraded", "model_available": False,
    }


def test_ollama_health_check_fails_closed_on_unreachable_daemon_or_invalid_json():
    unavailable = OllamaTextProvider(transport=httpx.MockTransport(
        lambda request: (_ for _ in ()).throw(httpx.ConnectError("offline"))
    ))
    invalid = OllamaTextProvider(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"not-json")
    ))
    assert asyncio.run(unavailable.health_check()) == {
        "status": "unavailable", "model_available": False,
    }
    assert asyncio.run(invalid.health_check()) == {
        "status": "unavailable", "model_available": False,
    }
