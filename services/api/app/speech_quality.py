"""Persian-first transcript and delivery preflight checks (no ASR claim)."""
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SpeechSegment(BaseModel):
    start_seconds: float = Field(ge=0, le=86400)
    end_seconds: float = Field(gt=0, le=86400)
    text: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def valid_range(self):
        if self.end_seconds <= self.start_seconds:
            raise ValueError("Segment end must be after start.")
        return self


class PersianSpeechInput(BaseModel):
    transcript: str = Field(min_length=1, max_length=30000)
    duration_seconds: float = Field(gt=0, le=3600)
    language: Literal["fa", "fa-IR"] = "fa"
    segments: list[SpeechSegment] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def segments_fit_duration(self):
        if any(s.end_seconds > self.duration_seconds + 0.25 for s in self.segments):
            raise ValueError("A transcript segment exceeds media duration.")
        return self


def normalize_persian(text: str) -> str:
    """Normalize common Arabic/Persian character variants without changing meaning."""
    text = unicodedata.normalize("NFKC", text)
    return (text.replace("ي", "ی").replace("ى", "ی").replace("ك", "ک")
            .replace("\u0640", "").replace("\u200f", "").replace("\u200e", "")
            .replace("\u00a0", " ").strip())


def evaluate_persian_speech(data: PersianSpeechInput) -> dict:
    text = normalize_persian(data.transcript)
    words = re.findall(r"[\wآ-ی]+", text, flags=re.UNICODE)
    word_count = len(words)
    wpm = word_count / data.duration_seconds * 60
    sentences = [s.strip() for s in re.split(r"[.!؟?؛\n]+", text) if s.strip()]
    long_sentences = [s for s in sentences if len(re.findall(r"[\wآ-ی]+", s)) > 25]
    fillers = re.findall(r"(?<!\w)(?:اِ+|اِم+|یعنی‌?ا|خب‌?خب)(?!\w)", text, flags=re.UNICODE)
    checks = []

    def add(code: str, passed: bool, severity: str, message: str):
        checks.append({"code": code, "passed": passed, "severity": severity, "message": message})

    add("speech_rate", 90 <= wpm <= 190, "warning",
        f"سرعت گفتار حدود {wpm:.0f} واژه در دقیقه است؛ بازه پیشنهادی اولیه ۹۰ تا ۱۹۰ است."
        if not 90 <= wpm <= 190 else f"سرعت گفتار حدود {wpm:.0f} واژه در دقیقه و در بازه پیشنهادی است.")
    add("sentence_length", len(long_sentences) == 0, "warning",
        "جمله بسیار طولانی شناسایی نشد." if not long_sentences else
        f"{len(long_sentences)} جمله بیش از ۲۵ واژه دارد؛ برای بیان روان‌تر بازنویسی شود.")
    add("filler_words", len(fillers) == 0, "info",
        "واژه‌/آوای پرکننده پرتکرار پیدا نشد." if not fillers else
        f"{len(fillers)} مورد آوای پرکننده احتمالی پیدا شد؛ بازبینی انسانی لازم است.")

    segment_gaps = []
    overlaps = []
    ordered = sorted(data.segments, key=lambda s: s.start_seconds)
    for previous, current in zip(ordered, ordered[1:]):
        gap = current.start_seconds - previous.end_seconds
        if gap > 1.2:
            segment_gaps.append(round(gap, 2))
        elif gap < -0.05:
            overlaps.append(round(abs(gap), 2))
    add("segment_timing", not segment_gaps and not overlaps, "warning",
        "فاصله یا هم‌پوشانی غیرعادی بین قطعات زیرنویس پیدا نشد." if not segment_gaps and not overlaps else
        f"{len(segment_gaps)} مکث بالای ۱٫۲ ثانیه و {len(overlaps)} هم‌پوشانی زمانی نیازمند بازبینی است.")

    failed = [c for c in checks if not c["passed"] and c["severity"] == "warning"]
    return {
        "status": "needs_review" if failed else "preflight_pass",
        "language": "fa",
        "normalized_transcript": text,
        "word_count": word_count,
        "duration_seconds": data.duration_seconds,
        "estimated_words_per_minute": round(wpm, 1),
        "sentence_count": len(sentences),
        "long_sentence_count": len(long_sentences),
        "possible_filler_count": len(fillers),
        "segment_gap_seconds": segment_gaps,
        "segment_overlap_seconds": overlaps,
        "checks": checks,
        "verified": False,
        "limitations": [
            "این بررسی متن و زمان‌بندی قطعات را ارزیابی می‌کند؛ فایل صوتی را به متن تبدیل نمی‌کند.",
            "تلفظ، لهجه، وضوح صدا، مکث واقعی، احساس گوینده و هماهنگی لب با صدا هنوز تحلیل نشده‌اند.",
            "بازه سرعت گفتار یک معیار اولیه است و باید با نوع محتوا و گوینده تنظیم شود.",
        ],
    }
