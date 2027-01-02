from pathlib import Path

import pytest

from app.media_moderation import MediaModerationError, scan_media


class SafeClassifier:
    def predict_unsafe_score(self, image_path: Path) -> float:
        assert image_path.is_file()
        return 0.01


class UnsafeClassifier:
    def predict_unsafe_score(self, image_path: Path) -> float:
        return 0.99


def fake_image_decode(command, *, timeout):
    Path(command[-1]).write_bytes(b"decoded-frame")


def test_missing_classifier_fails_closed(tmp_path):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    result = scan_media(media, "image", None)
    assert result["allowed"] is False
    assert result["status"] == "blocked_unavailable"


def test_rejects_unsupported_or_missing_media(tmp_path):
    media = tmp_path / "audio.wav"
    media.write_bytes(b"audio")
    with pytest.raises(MediaModerationError):
        scan_media(media, "audio", SafeClassifier())
    with pytest.raises(MediaModerationError):
        scan_media(tmp_path / "missing.png", "image", SafeClassifier())


def test_rejects_empty_oversized_and_symlink_files(tmp_path):
    empty = tmp_path / "empty.png"
    empty.write_bytes(b"")
    with pytest.raises(MediaModerationError):
        scan_media(empty, "image", SafeClassifier())
    large = tmp_path / "large.png"
    large.write_bytes(b"x" * 20)
    with pytest.raises(MediaModerationError):
        scan_media(large, "image", SafeClassifier(), max_bytes=10)
    link = tmp_path / "link.png"
    link.symlink_to(large)
    with pytest.raises(MediaModerationError):
        scan_media(link, "image", SafeClassifier())


def test_invalid_classifier_score_fails_closed(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)
    class InvalidClassifier:
        def predict_unsafe_score(self, image_path):
            return float("nan")
    with pytest.raises(MediaModerationError):
        scan_media(media, "image", InvalidClassifier())


def test_classifier_failure_fails_closed(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)
    class BrokenClassifier:
        def predict_unsafe_score(self, image_path):
            raise RuntimeError("model crashed")
    with pytest.raises(MediaModerationError):
        scan_media(media, "image", BrokenClassifier())


def test_image_scan_blocks_high_score(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)
    result = scan_media(media, "image", UnsafeClassifier())
    assert result["allowed"] is False
    assert result["status"] == "blocked"
    assert result["frames_checked"] == 1


def test_image_scan_reports_no_flag_without_claiming_verified(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)
    result = scan_media(media, "image", SafeClassifier())
    assert result["allowed"] is True
    assert result["status"] == "screened_no_flag"
    assert result["verified"] is False


def test_video_scan_is_bounded_and_counts_extracted_frames(tmp_path, monkeypatch):
    media = tmp_path / "video.mp4"
    media.write_bytes(b"video")
    def fake_run(command, *, timeout):
        pattern = Path(command[-1])
        for index in range(1, 4):
            (pattern.parent / f"frame-{index:06d}.jpg").write_bytes(b"frame")
    monkeypatch.setattr("app.media_moderation._run", fake_run)
    result = scan_media(media, "video", SafeClassifier(), max_frames=3)
    assert result["allowed"] is True
    assert result["frames_checked"] == 3
    assert result["coverage"] == "at_most_1fps_first_600s"


def test_invalid_threshold_and_limits_rejected(tmp_path):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    with pytest.raises(ValueError):
        scan_media(media, "image", SafeClassifier(), threshold=1.0)
    with pytest.raises(ValueError):
        scan_media(media, "video", SafeClassifier(), max_frames=121)


def test_rejects_unbounded_timeout_and_size_configuration(tmp_path):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    with pytest.raises(ValueError):
        scan_media(media, "image", SafeClassifier(), timeout_seconds=91)
    with pytest.raises(ValueError):
        scan_media(media, "image", SafeClassifier(), max_bytes=50 * 1024 * 1024 + 1)


def test_score_at_threshold_is_blocked(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)
    class ThresholdClassifier:
        def predict_unsafe_score(self, image_path):
            return 0.5
    result = scan_media(media, "image", ThresholdClassifier(), threshold=0.5)
    assert result["allowed"] is False
    assert result["status"] == "blocked"


def test_video_scan_fails_if_no_frames_are_extracted(tmp_path, monkeypatch):
    media = tmp_path / "video.mp4"
    media.write_bytes(b"video")
    monkeypatch.setattr("app.media_moderation._run", lambda *a, **k: None)
    with pytest.raises(MediaModerationError):
        scan_media(media, "video", SafeClassifier())


def test_scan_result_records_model_fingerprint_when_available(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)

    class FingerprintedClassifier:
        model_sha256 = "a" * 64

        def predict_unsafe_score(self, image_path):
            return 0.01

    result = scan_media(media, "image", FingerprintedClassifier())
    assert result["model_sha256"] == "a" * 64


def test_rejects_extracted_frame_larger_than_per_frame_budget(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    def oversized_frame(command, *, timeout):
        Path(command[-1]).write_bytes(b"x" * 11)
    monkeypatch.setattr("app.media_moderation._run", oversized_frame)
    with pytest.raises(MediaModerationError, match="memory budget"):
        scan_media(media, "image", SafeClassifier(), max_frame_bytes=10, max_total_frame_bytes=20)


def test_rejects_video_frames_over_total_storage_budget(tmp_path, monkeypatch):
    media = tmp_path / "video.mp4"
    media.write_bytes(b"video")
    def excessive_frames(command, *, timeout):
        pattern = Path(command[-1])
        for index in range(1, 4):
            (pattern.parent / f"frame-{index:06d}.jpg").write_bytes(b"x" * 8)
    monkeypatch.setattr("app.media_moderation._run", excessive_frames)
    with pytest.raises(MediaModerationError, match="memory budget"):
        scan_media(media, "video", SafeClassifier(), max_frames=3,
                   max_frame_bytes=8, max_total_frame_bytes=16)


def test_rejects_invalid_frame_storage_limits(tmp_path):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    with pytest.raises(ValueError):
        scan_media(media, "image", SafeClassifier(), max_frame_bytes=8 * 1024 * 1024 + 1)
    with pytest.raises(ValueError):
        scan_media(media, "image", SafeClassifier(), max_frame_bytes=1024,
                   max_total_frame_bytes=512)


def test_ffmpeg_failure_does_not_allow_media(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    def failed_decode(command, *, timeout):
        raise MediaModerationError("decode failed")
    monkeypatch.setattr("app.media_moderation._run", failed_decode)
    with pytest.raises(MediaModerationError):
        scan_media(media, "image", SafeClassifier())


def test_rejects_classifier_score_outside_probability_range(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)
    class OutOfRangeClassifier:
        def predict_unsafe_score(self, image_path):
            return 1.01
    with pytest.raises(MediaModerationError, match="outside the valid range"):
        scan_media(media, "image", OutOfRangeClassifier())


def test_ignores_malformed_model_fingerprint(tmp_path, monkeypatch):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)

    class MalformedFingerprintClassifier:
        model_sha256 = "z" * 64

        def predict_unsafe_score(self, image_path):
            return 0.01

    result = scan_media(media, "image", MalformedFingerprintClassifier())
    assert "model_sha256" not in result


@pytest.mark.parametrize("invalid_score", ["0.01", True, None])
def test_rejects_non_numeric_moderation_scores(tmp_path, monkeypatch, invalid_score):
    media = tmp_path / "image.png"
    media.write_bytes(b"image")
    monkeypatch.setattr("app.media_moderation._run", fake_image_decode)

    class MalformedClassifier:
        def predict_unsafe_score(self, image_path):
            return invalid_score

    with pytest.raises(MediaModerationError, match="not a numeric probability"):
        scan_media(media, "image", MalformedClassifier())
