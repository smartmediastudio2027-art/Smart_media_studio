import pytest
from pydantic import ValidationError

from app.speech_quality import PersianSpeechInput, evaluate_persian_speech, normalize_persian


def test_normalizes_arabic_yah_and_kaf():
    assert normalize_persian("كتاب علي") == "کتاب علی"


def test_flags_overly_fast_persian_narration():
    result = evaluate_persian_speech(PersianSpeechInput(
        transcript=" ".join(["آزمایش"] * 120), duration_seconds=20
    ))
    assert result["estimated_words_per_minute"] == 360
    assert result["status"] == "needs_review"
    assert result["verified"] is False


def test_accepts_conversational_speech_rate():
    result = evaluate_persian_speech(PersianSpeechInput(
        transcript="امروز درباره حقوق قرارداد صحبت می‌کنیم. ابتدا نکات مهم را بررسی می‌کنیم.",
        duration_seconds=6
    ))
    assert result["estimated_words_per_minute"] <= 190
    assert result["status"] == "preflight_pass"


def test_detects_long_sentence_and_possible_fillers():
    result = evaluate_persian_speech(PersianSpeechInput(
        transcript=("اِم " + " ".join(["این"] * 30) + " است."),
        duration_seconds=20
    ))
    assert result["long_sentence_count"] == 1
    assert result["possible_filler_count"] == 1
    assert result["status"] == "needs_review"


def test_detects_subtitle_segment_gaps_and_overlaps():
    result = evaluate_persian_speech(PersianSpeechInput(
        transcript="سلام. حال شما چطور است؟",
        duration_seconds=8,
        segments=[
            {"start_seconds": 0, "end_seconds": 1, "text": "سلام"},
            {"start_seconds": 2.5, "end_seconds": 3, "text": "حال شما"},
            {"start_seconds": 2.9, "end_seconds": 4, "text": "چطور است"},
        ],
    ))
    assert result["segment_gap_seconds"] == [1.5]
    assert result["segment_overlap_seconds"] == [0.1]


def test_rejects_segment_outside_media_duration():
    with pytest.raises(ValidationError):
        PersianSpeechInput(
            transcript="سلام", duration_seconds=2,
            segments=[{"start_seconds": 1, "end_seconds": 3, "text": "سلام"}],
        )
