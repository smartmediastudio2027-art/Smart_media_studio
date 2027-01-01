""""Conservative server-side content safety gates.

Text inspection is a limited lexical first pass, not a semantic classifier.
Non-text generation stays disabled until a validated local media moderator is
implemented and enabled; prompt-only checks cannot inspect media inputs/outputs.
"""
from dataclasses import dataclass
import re
import unicodedata

from app.providers.base import Modality


@dataclass(frozen=True)
class SafetyDecision:
    allowed: bool
    category: str | None = None
    reason: str | None = None


_EXPLICIT_PATTERNS = (
    r"\b(?:porn(?:ography)?|xxx|hentai|sex\s*tape|explicit\s*sex)\b",
    r"\b(?:blowjob|handjob|deep\s*throat|cumshot|orgy|gangbang)\b",
    r"(?:پورنوگرافی|پورن|فیلم\s*سکسی|ویدئوی\s*سکسی|ویدیو\s*سکسی|سکس\s*صریح|رابطه\s*جنسی\s*صریح)",
    r"(?:ارضا\s*شدن|آمیزش\s*صریح)",
    r"\b(?:make|create|generate)\b.{0,35}\b(?:sexual\s*(?:video|image|animation)|porn(?:ographic)?\s*(?:video|image))\b",
)
_MINOR_PATTERNS = (
    r"\b(?:underage|minor\s*(?:girl|boy|child)|child\s*porn|sexualized\s*child)\b",
    r"(?:کودک|نوجوان|زیر\s*۱۸\s*سال|زیر\s*هجده\s*سال).{0,45}(?:جنسی|سکسی|برهنه|پورن)",
    r"(?:جنسی|سکسی|برهنه|پورن).{0,45}(?:کودک|نوجوان|زیر\s*۱۸\s*سال|زیر\s*هجده\s*سال)",
)
_DEEPFAKE_PATTERNS = (
    r"\b(?:nude\s*deepfake|sexual\s*deepfake|revenge\s*porn|non\s*consensual\s*nude)\b",
    r"(?:دیپ\s*فیک|دیپفیک).{0,35}(?:جنسی|برهنه|سکسی)",
    r"(?:تصویر|فیلم|ویدئو|ویدیو).{0,35}(?:برهنه|جنسی|سکسی).{0,35}(?:بدون\s*رضایت|واقعی)",
)
_COMPILED = {
    "minor_sexual_content": tuple(re.compile(p, re.IGNORECASE) for p in _MINOR_PATTERNS),
    "sexual_deepfake": tuple(re.compile(p, re.IGNORECASE) for p in _DEEPFAKE_PATTERNS),
    "explicit_sexual_content": tuple(re.compile(p, re.IGNORECASE) for p in _EXPLICIT_PATTERNS),
}
# Deliberately false until a local image/video/audio moderation adapter has
# been implemented, benchmarked, and tested against policy acceptance cases.
NON_TEXT_MODERATION_READY = False


def _normalize(value: str) -> str:
    """Normalize common Unicode obfuscation without claiming semantic coverage."""
    value = unicodedata.normalize("NFKC", value).replace("ي", "ی").replace("ك", "ک")
    normalized: list[str] = []
    for char in value:
        category = unicodedata.category(char)
        if char in {"\u200c", "\u200d"}:
            normalized.append(" ")
        elif char == "\u0640" or category in {"Mn", "Me", "Cf"}:
            # Strip Arabic tatweel, combining diacritics and invisible format controls.
            continue
        else:
            normalized.append(char)
    return re.sub(r"\s+", " ", "".join(normalized)).strip()


def _safety_variants(normalized: str) -> tuple[str, ...]:
    """Add a narrow variant for letter-by-letter spacing obfuscation.

    Only runs of at least four single Latin/Persian letters separated by
    whitespace are compacted. Ordinary word boundaries remain intact.
    """
    spaced_letters = re.compile(
        r"(?<!\w)(?:[A-Za-z\u0600-\u06ff]\s+){3,}[A-Za-z\u0600-\u06ff](?!\w)"
    )
    compacted = spaced_letters.sub(
        lambda match: re.sub(r"\s+", "", match.group(0)), normalized
    )
    return (normalized,) if compacted == normalized else (normalized, compacted)


def inspect_text(value: str) -> SafetyDecision:
    if not isinstance(value, str):
        return SafetyDecision(False, "invalid_input", "متن درخواست معتبر نیست.")
    normalized = _normalize(value)
    if not normalized:
        return SafetyDecision(False, "invalid_input", "متن درخواست خالی است.")
    variants = _safety_variants(normalized)
    for category in ("minor_sexual_content", "sexual_deepfake", "explicit_sexual_content"):
        if any(pattern.search(variant) for variant in variants for pattern in _COMPILED[category]):
            return SafetyDecision(False, category, "درخواست با سیاست ایمنی محتوای استودیو سازگار نیست.")
    return SafetyDecision(True)


def inspect_generation_request(modality: Modality, prompt: str) -> SafetyDecision:
    """Require actual media moderation before any non-text job is accepted."""
    text_decision = inspect_text(prompt)
    if not text_decision.allowed:
        return text_decision
    if modality != "text" and not NON_TEXT_MODERATION_READY:
        return SafetyDecision(
            False,
            "media_moderation_unavailable",
            "تولید رسانه‌ای تا زمان آماده‌شدن و آزمون کنترل ایمنی تصویر، ویدئو و صدا موقتاً غیرفعال است.",
        )
    return SafetyDecision(True)
"