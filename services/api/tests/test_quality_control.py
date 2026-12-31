import json
import subprocess

import pytest
from pydantic import ValidationError

from app.quality_control import QualityInput, evaluate_quality, probe_media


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


def test_probe_extracts_video_stream_metadata(monkeypatch, tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake")
    payload = {"format": {"duration": "12.5"}, "streams": [
        {"codec_type": "video", "width": 1080, "height": 1920, "avg_frame_rate": "30/1"},
        {"codec_type": "audio"},
    ]}
    monkeypatch.setattr("app.quality_control.subprocess.run", lambda *a, **k: subprocess.CompletedProcess(
        args=a[0], returncode=0, stdout=json.dumps(payload), stderr=""
    ))
    result = probe_media(media, "video")
    assert result.width == 1080 and result.height == 1920
    assert result.duration_seconds == 12.5 and result.frame_rate == 30
    assert result.measurement_source == "external_probe"


def test_probe_rejects_timeout(monkeypatch, tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake")
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 10)
    monkeypatch.setattr("app.quality_control.subprocess.run", timeout)
    with pytest.raises(ValueError):
        probe_media(media, "video")
