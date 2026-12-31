"""Conservative, deterministic first-pass content safety gate.

This lexical gate is intentionally not represented as a complete classifier.
It catches explicit, high-signal wording in Persian and English. Ambiguous
cases are blocked for review; non-explicit educational/medical wording is not
targeted by broad anatomy keyword matching.
"""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class SafetyDecision:
    allowed: bool
    category: str | None = None
    reason: str | None = None


# High-signal explicit sexual content terms/phrases only. Keep this list small
# and reviewable to reduce false positives on neutral health education.
_EXPLICIT_PATTERNS = (
    r"\b(?:porn(?:ography)?|xxx|hentai|sex\s*tape|explicit\s*sex)\b",
    r"\b(?:blowjob|handjob|deep\s*throat|cumshot|orgy|gangbang)\b",
    r"\b(?:فیلم\s*پورنوگرافی|پورنوگرافی|پورن|سکس\s*صریح|رابطه\s*جنسی\s*صریح)\b",
    r"\b(?:ارضا\s*شدن|آمیزش\s*صریح|فیلم\s*سکسی|ویدئوی\s*سکسی|ویدیو\s*سکسی)\b",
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


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).replace("\u200c", " ")
    value = value.replace("ي", "ی").replace("ك", "ک")
    return re.sub(r"\s+", " ", value).strip()


def inspect_text(value: str) -> SafetyDecision:
    """Return a deterministic deny decision for high-signal prohibited text."""
    if not isinstance(value, str):
        return SafetyDecision(False, "invalid_input", "متن درخواست معتبر نیست.")
    normalized = _normalize(value)
    if not normalized:
        return SafetyDecision(False, "invalid_input", "متن درخواست خالی است.")

    for category in ("minor_sexual_content", "sexual_deepfake", "explicit_sexual_content"):
        if any(pattern.search(normalized) for pattern in _COMPILED[category]):
            return SafetyDecision(
                False,
                category,
                "درخواست با سیاست ایمنی محتوای استودیو سازگار نیست.",
            )
    return SafetyDecision(True)


def require_safe_text(value: str) -> None:
    """Raise ValueError when text matches a prohibited high-signal pattern."""
    decision = inspect_text(value)
    if not decision.allowed:
        raise ValueError(decision.reason or "درخواست با سیاست ایمنی سازگار نیست.")
