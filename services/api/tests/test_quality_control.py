import pytest
from pydantic import ValidationError

from app.quality_control import QualityInput, evaluate_quality


def test_vertical_video_preflight_flags_low_resolution_and_bad_audio():
    result = evaluate_quality(QualityInput(
        modality="video", width=720, height=1280, duration_seconds=24,
        frame_rate=30, audio_peak_dbfs=-0.2, clipping_percent=1.5,
        subtitle_sync_ms=450, measurement_source="user_supplied",
    ))
    assert result["status"] == "needs_review"
    assert result["score"] < 100
    assert result["verified"] is False
    codes = {item["code"] for item in result["checks"] if not item["passed"]}
    assert {"resolution", "audio_peak", "audio_clipping", "subtitle_sync"} <= codes


def test_valid_video_preflight_passes_but_is_not_claimed_as_verified():
    result = evaluate_quality(QualityInput(
        modality="video", width=1080, height=1920, duration_seconds=30,
        frame_rate=30, audio_peak_dbfs=-3, clipping_percent=0,
        black_frame_percent=0.1, subtitle_sync_ms=80,
    ))
    assert result["status"] == "preflight_pass"
    assert result["score"] == 100
    assert result["verified"] is False


def test_audio_requires_duration():
    with pytest.raises(ValidationError):
        QualityInput(modality="audio")


def test_horizontal_video_is_flagged_for_vertical_delivery():
    result = evaluate_quality(QualityInput(
        modality="video", width=1920, height=1080, duration_seconds=15,
    ))
    vertical = next(item for item in result["checks"] if item["code"] == "vertical_format")
    assert vertical["passed"] is False
