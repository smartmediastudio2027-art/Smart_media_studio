from dataclasses import asdict

from fastapi import APIRouter

from app.config import settings

from app.providers.registry import MAX_PRIMARY_PROVIDERS, MAX_STANDBY_PROVIDERS, provider_registry

router = APIRouter(prefix="/capabilities", tags=["capabilities"])

LANGUAGE_CAPABILITIES = [
    {"code": "fa", "name": "Persian", "direction": "rtl"},
    {"code": "en", "name": "English", "direction": "ltr"},
    {"code": "ar", "name": "Arabic", "direction": "rtl"},
    {"code": "tr", "name": "Turkish", "direction": "ltr"},
    {"code": "de", "name": "German", "direction": "ltr"},
    {"code": "fr", "name": "French", "direction": "ltr"},
]


@router.get("/languages")
def get_language_capabilities() -> dict:
    return {
        "interface_languages": [item["code"] for item in LANGUAGE_CAPABILITIES],
        "project_language_settings": ["content_language", "voice_language", "subtitle_language"],
        "languages": [
            {
                **item,
                "interface_available": True,
                "project_settings_available": True,
                "generation_verified": False,
                "providers": [],
                "status": "not_verified",
            }
            for item in LANGUAGE_CAPABILITIES
        ],
        "notice": "Project language preferences can be saved. AI generation support has not yet been verified for any provider.",
    }


@router.get("/providers")
def get_provider_capabilities() -> dict:
    descriptors = [asdict(item) for item in provider_registry.list_descriptors()]
    return {
        "providers": descriptors,
        "registered_count": len(descriptors),
        "capacity": {
            "primary_target": MAX_PRIMARY_PROVIDERS,
            "standby_target": MAX_STANDBY_PROVIDERS,
            "registered": provider_registry.counts(),
            "max_concurrent_generation_jobs": 5,
        },
        "spending_safety": {
            "paid_providers_enabled": settings.allow_paid_providers,
            "default_policy": "paid providers blocked; provider pricing and commercial-use terms must be verified",
        },
        "failover": {
            "implemented_in_code": True,
            "connected_to_generation_jobs": False,
            "policy": "primary providers first; transient failures move to standby; rejected or unsafe requests are not retried",
            "circuit_breaker": {"failure_threshold": 2, "cooldown_seconds": 60},
        },
        "notice": "Provider slots and failover orchestration are implemented, but no real provider adapter is connected or enabled yet.",
    }
