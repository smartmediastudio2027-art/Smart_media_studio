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
                "providers": [
                    provider.provider_id
                    for provider in provider_registry.list_descriptors()
                    if "text" in provider.modalities and item["code"] in provider.supported_languages
                ],
                "status": (
                    "configured_not_benchmarked"
                    if any(
                        "text" in provider.modalities and item["code"] in provider.supported_languages
                        for provider in provider_registry.list_descriptors()
                    )
                    else "not_verified"
                ),
            }
            for item in LANGUAGE_CAPABILITIES
        ],
        "notice": "Configured local text engines are listed separately from languages whose generation quality has passed a benchmark.",
    }


@router.get("/providers")
async def get_provider_capabilities() -> dict:
    registered = provider_registry.list_descriptors()
    health = await provider_registry.health_snapshot()
    health_by_id = {item["provider_id"]: item for item in health}
    descriptors = [
        {
            **asdict(item),
            "registration_status": "registered_enabled",
            "runtime_health": health_by_id.get(item.provider_id, {}).get("status", "not_probed"),
            "health_model_available": health_by_id.get(item.provider_id, {}).get("model_available", False),
        }
        for item in registered
    ]
    counts = provider_registry.counts()
    return {
        "providers": descriptors,
        "registered_count": len(descriptors),
        "runtime_observability": {
            "health_probe_supported": any(item.get("status") != "not_supported" for item in health),
            "health_probe_note": "Only adapters explicitly marked as non-billable are probed; probes never submit generation requests.",
            "health_results": health,
            "registered_primary": counts["primary"],
            "registered_standby": counts["standby"],
            "unfilled_primary_slots": max(0, MAX_PRIMARY_PROVIDERS - counts["primary"]),
            "unfilled_standby_slots": max(0, MAX_STANDBY_PROVIDERS - counts["standby"]),
        },
        "capacity": {
            "primary_target": MAX_PRIMARY_PROVIDERS,
            "standby_target": MAX_STANDBY_PROVIDERS,
            "registered": provider_registry.counts(),
            "max_concurrent_generation_jobs": 1 if settings.ollama_enabled else 5,
        },
        "spending_safety": {
            "paid_providers_enabled": settings.allow_paid_providers,
            "default_policy": "paid providers blocked; provider pricing and commercial-use terms must be verified",
        },
        "failover": {
            "implemented_in_code": True,
            "connected_to_generation_jobs": bool(descriptors),
            "policy": "primary providers first; transient failures move to standby; rejected or unsafe requests are not retried",
            "circuit_breaker": {"failure_threshold": 2, "cooldown_seconds": 60},
        },
        "notice": ("Provider adapters are connected to the durable worker; language quality still requires benchmark testing." if descriptors else "no real provider adapter is connected or enabled yet."),
    }


@router.get("/safety")
def get_safety_capabilities() -> dict:
    """Expose the real moderation readiness without overstating protection."""
    from app.content_safety import NON_TEXT_MODERATION_READY

    return {
        "policy": {
            "explicit_sexual_content": "prohibited",
            "sexual_content_involving_minors": "prohibited",
            "non_consensual_sexual_deepfakes": "prohibited",
            "non_explicit_educational_medical_artistic": "permitted_subject_to_review",
        },
        "moderation": {
            "text_filter": "limited_lexical_first_pass",
            "text_filter_is_semantic": False,
            "image_video_audio_ready": bool(NON_TEXT_MODERATION_READY),
            "image_video_audio_generation_enabled": bool(NON_TEXT_MODERATION_READY),
            "media_transformations_enabled": bool(NON_TEXT_MODERATION_READY),
            "audio_transcription_enabled": bool(NON_TEXT_MODERATION_READY),
            "subtitle_rendering_enabled": bool(NON_TEXT_MODERATION_READY),
            "fail_closed_when_media_moderation_unavailable": True,
            "hosted_paid_moderation_enabled": False,
        },
        "limitations": [
            "Lexical text checks can miss indirect or obfuscated requests.",
            "The current local image model adapter is not integrated into API or worker flows.",
            "A basic NSFW classifier does not establish age, consent, identity, or deepfake status.",
            "A no-flag result is not a guarantee of safety or legal compliance.",
        ],
    }
