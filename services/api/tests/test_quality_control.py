import json
import subprocess

import pytest
from pydantic import ValidationError

from app.quality_control import (
    QualityInput, analyze_media_signals, evaluate_quality, probe_media,
)


def test_vertical_video_preflight_flags_low_resolution_and_bad_audio():
    result = evaluate_quality(QualityInput(
        modality="video", width=480, height=854, duration_seconds=24,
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
    assert next(x for x in result["checks"] if x["code"] == "vertical_format")["passed"] is False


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
    monkeypatch.setattr("app.quality_control.subprocess.run",
                        lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired(a[0], 10)))
    with pytest.raises(ValueError):
        probe_media(media, "video")


def test_signal_analysis_parses_black_silence_and_peak(monkeypatch, tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake")
    log = "black_duration:1.0\nsilence_duration: 2.0\nmax_volume: -2.5 dB\n"
    monkeypatch.setattr("app.quality_control._run", lambda *a, **k: log)
    result = analyze_media_signals(media, "video", 10)
    assert result["checks"]["black_frame_percent"] == 10
    assert result["checks"]["silence_percent"] == 20
    assert result["checks"]["audio_peak_dbfs"] == -2.5
    assert result["coverage_percent"] == 100


def test_long_media_signal_analysis_is_capped_to_ten_minutes(monkeypatch, tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake")
    command_seen = {}
    def fake_run(command, **kwargs):
        command_seen["command"] = command
        return ""
    monkeypatch.setattr("app.quality_control._run", fake_run)
    report = analyze_media_signals(media, "audio", 3600)
    assert "-t" in command_seen["command"]
    assert command_seen["command"][command_seen["command"].index("-t") + 1] == "600.000"
    assert report["coverage_percent"] < 20


def test_verify_media_integrity_decodes_image_and_reports_pass(monkeypatch, tmp_path):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    calls = []

    def fake_run(command, timeout, output_limit=256_000):
        calls.append((command, timeout, output_limit))
        return ""

    monkeypatch.setattr("app.quality_control._run", fake_run)
    result = __import__(
        "app.quality_control", fromlist=["verify_media_integrity"]
    ).verify_media_integrity(media, "image")

    assert result["passed"] is True
    assert result["coverage_percent"] == 100
    command, timeout, _ = calls[0]
    assert "-xerror" in command
    assert "-err_detect" in command
    assert "0:v:0" in command
    assert timeout == 120


def test_verify_media_integrity_bounds_long_video_decode(monkeypatch, tmp_path):
    from app.quality_control import verify_media_integrity

    media = tmp_path / "long.mp4"
    media.write_bytes(b"video")
    calls = []

    def fake_run(command, timeout, output_limit=256_000):
        calls.append(command)
        return ""

    monkeypatch.setattr("app.quality_control._run", fake_run)
    result = verify_media_integrity(media, "video", 3600)

    assert result["passed"] is True
    assert result["method"] == "ffmpeg_bounded_decode"
    assert result["coverage_percent"] == round(600 / 3600 * 100, 2)
    assert command_value(calls[0], "-t") == "600.000"
    assert "-xerror" in calls[0]


def command_value(command, option):
    return command[command.index(option) + 1]


def test_verify_media_integrity_rejects_corrupt_or_truncated_stream(monkeypatch, tmp_path):
    from app.quality_control import verify_media_integrity

    media = tmp_path / "corrupt.mp4"
    media.write_bytes(b"bad")
    def fail(*args, **kwargs):
        raise ValueError("Media could not be safely analyzed.")

    monkeypatch.setattr("app.quality_control._run", fail)
    with pytest.raises(ValueError):
        verify_media_integrity(media, "video", 5)


def test_private_asset_health_endpoint_includes_decode_integrity(client, monkeypatch, tmp_path):
    from app.quality_control import QualityInput
    from test_health import register_and_login

    monkeypatch.setattr("app.routers.media.settings.media_storage_path", str(tmp_path))
    monkeypatch.setattr("app.routers.quality.settings.media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        "app.routers.quality.probe_media",
        lambda path, modality: QualityInput(
            modality="image", width=1080, height=1920,
            measurement_source="external_probe",
        ),
    )
    monkeypatch.setattr(
        "app.routers.quality.verify_media_integrity",
        lambda path, modality, duration=None: {
            "passed": True, "method": "ffmpeg_full_decode",
            "coverage_percent": 100, "sampled_seconds": None, "limitations": [],
        },
    )
    token = register_and_login(client, "asset-health@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("portrait.png", b"\\x89PNG\\r\\n\\x1a\\nmock", "image/png")},
    )
    assert uploaded.status_code == 201

    response = client.post(
        f"/api/v1/quality/assets/{uploaded.json()['id']}",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["file_integrity"]["passed"] is True
    assert response.json()["file_integrity"]["coverage_percent"] == 100
    assert response.json()["measurement_source"] == "external_probe"

    other = register_and_login(client, "asset-health-other@example.com")
    hidden = client.post(
        f"/api/v1/quality/assets/{uploaded.json()['id']}",
        headers={"Authorization": f"Bearer {other}"},
    )
    assert hidden.status_code == 404


def test_private_asset_health_check_is_rate_limited(client, monkeypatch, tmp_path):
    from app.quality_control import QualityInput
    from app.routers import quality as quality_routes
    from test_health import register_and_login

    monkeypatch.setattr("app.routers.media.settings.media_storage_path", str(tmp_path))
    monkeypatch.setattr("app.routers.quality.settings.media_storage_path", str(tmp_path))
    monkeypatch.setattr(
        quality_routes, "probe_media",
        lambda path, modality: QualityInput(
            modality="image", width=1080, height=1920,
            measurement_source="external_probe",
        ),
    )
    monkeypatch.setattr(
        quality_routes, "verify_media_integrity",
        lambda path, modality, duration=None: {
            "passed": True, "method": "ffmpeg_full_decode",
            "coverage_percent": 100, "sampled_seconds": None, "limitations": [],
        },
    )
    calls = []
    monkeypatch.setattr(
        quality_routes, "enforce_rate_limit",
        lambda request, scope, identity, limit, window: calls.append(
            (scope, identity, limit, window)
        ),
    )
    token = register_and_login(client, "asset-health-limit@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    uploaded = client.post(
        "/api/v1/media", headers=headers,
        files={"file": ("portrait.png", b"\\x89PNG\\r\\n\\x1a\\nmock", "image/png")},
    )
    assert uploaded.status_code == 201
    response = client.post(f"/api/v1/quality/assets/{uploaded.json()['id']}", headers=headers)
    assert response.status_code == 200
    assert len(calls) == 1
    assert calls[0][0] == "media-health-check"
    assert calls[0][2:] == (5, 600)
