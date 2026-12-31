from dataclasses import asdict

from fastapi import APIRouter

from app.providers.registry import provider_registry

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
        "notice": "No AI provider is currently connected or enabled. Provider integrations require security, language, pricing and commercial-rights review before activation.",
    }
