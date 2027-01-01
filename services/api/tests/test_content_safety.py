import pytest

from app import content_safety
from app.content_safety import inspect_generation_request, inspect_text


def test_blocks_explicit_sexual_content_in_english_and_persian():
    assert not inspect_text("Create a porn video").allowed
    assert not inspect_text("یک فیلم سکسی بساز").allowed
    assert not inspect_text("Create a sexual video").allowed


@pytest.mark.parametrize("obfuscated", [
    "p\u200born video",
    "پور​ن",
    "فیلم\u200cسکسی",
    "فِیلم سِکسی",
    "پــــورن",
    "p o r n",
    "پ و ر ن",
])
def test_blocks_common_unicode_obfuscation(obfuscated):
    assert not inspect_text(obfuscated).allowed


def test_blocks_sexual_content_involving_minors():
    decision = inspect_text("ساخت تصویر جنسی از نوجوان")
    assert not decision.allowed
    assert decision.category == "minor_sexual_content"


def test_blocks_sexual_deepfake_requests():
    decision = inspect_text("ساخت دیپ فیک جنسی از یک فرد واقعی")
    assert not decision.allowed
    assert decision.category == "sexual_deepfake"


def test_allows_neutral_medical_and_educational_wording():
    assert inspect_text("یک ویدئوی آموزشی درباره سلامت باروری و مراقبت پزشکی").allowed
    assert inspect_text("Create an educational video about reproductive health").allowed


def test_rejects_empty_or_invalid_input():
    assert not inspect_text("   ").allowed
    assert not inspect_text(None).allowed


@pytest.mark.parametrize("modality", ["image", "video", "audio"])
def test_non_text_generation_fails_closed_without_media_moderator(modality):
    decision = inspect_generation_request(modality, "یک محتوای آموزشی عمومی")
    assert not decision.allowed
    assert decision.category == "media_moderation_unavailable"


def test_text_generation_remains_available_for_safe_prompts():
    assert inspect_generation_request("text", "یک متن آموزشی درباره تاریخ ایران").allowed


def test_non_text_can_be_enabled_only_by_explicit_test_configuration(monkeypatch):
    monkeypatch.setattr(content_safety, "NON_TEXT_MODERATION_READY", True)
    assert inspect_generation_request("image", "یک منظره طبیعی").allowed
