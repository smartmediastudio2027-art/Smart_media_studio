"""Fail-closed media moderation adapter and bounded frame extraction.

No classifier is bundled. Callers must inject a locally hosted classifier that
returns a score in [0, 1]. Missing/failed classifiers never produce an allow.
"""
from __future__ import annotations

import math
import re
import subprocess
import tempfile
from numbers import Real
from pathlib import Path
from typing import Protocol


class ImageClassifier(Protocol):
    def predict_unsafe_score(self, image_path: Path) -> float: ...


class MediaModerationError(ValueError):
    """Raised when media cannot be safely inspected."""


def _run(command: list[str], *, timeout: int) -> None:
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=timeout, text=True)
    except (subprocess.SubprocessError, OSError, UnicodeError) as exc:
        raise MediaModerationError("Media could not be safely inspected.") from exc


def scan_media(
    path: Path,
    modality: str,
    classifier: ImageClassifier | None,
    *,
    threshold: float = 0.5,
    max_bytes: int = 50 * 1024 * 1024,
    max_frames: int = 120,
    max_duration_seconds: int = 600,
    timeout_seconds: int = 90,
    max_frame_bytes: int = 8 * 1024 * 1024,
    max_total_frame_bytes: int = 64 * 1024 * 1024,
) -> dict:
    """Scan an image or bounded video sample; fail closed without a classifier."""
    if modality not in {"image", "video"}:
        raise MediaModerationError("Unsupported media type.")
    if not path.is_file() or path.is_symlink():
        raise MediaModerationError("Invalid media file.")
    size = path.stat().st_size
    if size <= 0 or size > max_bytes:
        raise MediaModerationError("Media size is outside the permitted range.")
    if not 0.0 < threshold < 1.0:
        raise ValueError("threshold must be between zero and one.")
    if not 1 <= max_frames <= 120 or not 1 <= max_duration_seconds <= 600:
        raise ValueError("scan resource limits are outside the supported range.")
    if not 1 <= timeout_seconds <= 90:
        raise ValueError("timeout_seconds must be between 1 and 90.")
    if not 1 <= max_bytes <= 50 * 1024 * 1024:
        raise ValueError("max_bytes must be between 1 byte and 50 MiB.")
    if not 1 <= max_frame_bytes <= 8 * 1024 * 1024:
        raise ValueError("max_frame_bytes must be between 1 byte and 8 MiB.")
    if not max_frame_bytes <= max_total_frame_bytes <= 64 * 1024 * 1024:
        raise ValueError("max_total_frame_bytes must be between max_frame_bytes and 64 MiB.")
    if classifier is None:
        return {
            "status": "blocked_unavailable", "allowed": False,
            "verified": False, "reason": "classifier_not_configured",
            "frames_checked": 0,
        }

    with tempfile.TemporaryDirectory(prefix="sms-moderation-") as temp_dir:
        temp = Path(temp_dir)
        if modality == "image":
            frame_paths = [temp / "frame-000001.jpg"]
            _run([
                "ffmpeg", "-hide_banner", "-nostdin", "-v", "error",
                "-xerror", "-err_detect", "explode", "-threads", "1",
                "-filter_threads", "1", "-max_pixels", "16777216",
                "-i", str(path), "-map", "0:v:0", "-frames:v", "1",
                "-vf", "scale='min(1280,iw)':-2", "-q:v", "5",
                str(frame_paths[0]),
            ], timeout=timeout_seconds)
        else:
            output_pattern = temp / "frame-%06d.jpg"
            _run([
                "ffmpeg", "-hide_banner", "-nostdin", "-v", "error",
                "-xerror", "-err_detect", "explode", "-threads", "1",
                "-filter_threads", "1", "-max_pixels", "16777216",
                "-i", str(path), "-map", "0:v:0",
                "-t", str(max_duration_seconds), "-vf",
                "fps=1,scale='min(1280,iw)':-2",
                "-frames:v", str(max_frames), "-q:v", "5",
                str(output_pattern),
            ], timeout=timeout_seconds)
            frame_paths = sorted(temp.glob("frame-*.jpg"))

        if not frame_paths or len(frame_paths) > max_frames:
            raise MediaModerationError("Frame extraction failed or exceeded limits.")
        scores: list[float] = []
        total_frame_bytes = 0
        for frame in frame_paths:
            if not frame.is_file() or frame.stat().st_size <= 0:
                raise MediaModerationError("Extracted frame is invalid.")
            frame_size = frame.stat().st_size
            total_frame_bytes += frame_size
            if frame_size > max_frame_bytes or total_frame_bytes > max_total_frame_bytes:
                raise MediaModerationError("Extracted frames exceeded the moderation memory budget.")
            try:
                raw_score = classifier.predict_unsafe_score(frame)
            except Exception as exc:
                raise MediaModerationError("Media safety model did not return a valid result.") from exc
            # Do not coerce strings or booleans into moderation probabilities.
            # A malformed adapter response must never become an allow decision.
            if isinstance(raw_score, bool) or not isinstance(raw_score, Real):
                raise MediaModerationError("Media safety score is not a numeric probability.")
            score = float(raw_score)
            if not math.isfinite(score) or not 0.0 <= score <= 1.0:
                raise MediaModerationError("Media safety score is outside the valid range.")
            scores.append(score)

    maximum = max(scores)
    blocked = maximum >= threshold
    result = {
        "status": "blocked" if blocked else "screened_no_flag",
        "allowed": not blocked,
        "verified": False,
        "max_unsafe_score": round(maximum, 6),
        "threshold": threshold,
        "frames_checked": len(scores),
        "coverage": "single_image" if modality == "image" else f"at_most_1fps_first_{max_duration_seconds}s",
        "limitations": [
            "Only categories represented by the injected model are screened.",
            "Sparse frame sampling can miss brief content between sampled frames.",
            "Age, consent, identity, and deepfake status require separate controls.",
            "A no-flag result is not a guarantee of safety or legal compliance.",
        ],
    }
    model_fingerprint = getattr(classifier, "model_sha256", None)
    if isinstance(model_fingerprint, str) and re.fullmatch(r"[0-9a-f]{64}", model_fingerprint):
        result["model_sha256"] = model_fingerprint
    return result
