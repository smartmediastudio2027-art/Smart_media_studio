"""Deterministic technical preflight checks for media metadata.

This module never claims to inspect audiovisual content. Until a sandboxed
media probe is installed, submitted measurements remain explicitly unverified.
"""
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class QualityInput(BaseModel):
    modality: Literal["image", "video", "audio"]
    width: int | None = Field(default=None, ge=1, le=16384)
    height: int | None = Field(default=None, ge=1, le=16384)
    duration_seconds: float | None = Field(default=None, gt=0, le=86400)
    frame_rate: float | None = Field(default=None, gt=0, le=240)
    audio_peak_dbfs: float | None = Field(default=None, ge=-120, le=0)
    clipping_percent: float | None = Field(default=None, ge=0, le=100)
    subtitle_sync_ms: int | None = Field(default=None, ge=-60000, le=60000)
    black_frame_percent: float | None = Field(default=None, ge=0, le=100)
    measurement_source: Literal["provider_reported", "external_probe", "user_supplied"] = "user_supplied"

    @model_validator(mode="after")
    def validate_modality_fields(self):
        if self.modality in {"image", "video"} and (self.width is None or self.height is None):
            raise ValueError("Image and video checks require width and height.")
        if self.modality == "video" and self.duration_seconds is None:
            raise ValueError("Video checks require duration.")
        if self.modality == "audio" and self.duration_seconds is None:
            raise ValueError("Audio checks require duration.")
        return self


def evaluate_quality(data: QualityInput) -> dict:
    checks: list[dict] = []

    def add(code: str, passed: bool, severity: str, message: str):
        checks.append({"code": code, "passed": passed, "severity": severity, "message": message})

    if data.modality in {"image", "video"}:
        pixels = (data.width or 0) * (data.height or 0)
        add("resolution", pixels >= 1280 * 720, "warning",
            "Resolution meets the 720p minimum." if pixels >= 1280 * 720 else "Resolution is below the 720p minimum.")
    if data.modality == "video":
        add("vertical_format", (data.height or 0) > (data.width or 0), "warning",
            "Vertical format detected." if (data.height or 0) > (data.width or 0) else "Output is not vertical; check the requested platform format.")
        add("frame_rate", data.frame_rate is None or data.frame_rate >= 24, "warning",
            "Frame rate is acceptable or was not supplied." if data.frame_rate is None or data.frame_rate >= 24 else "Frame rate is below 24 fps.")
        if data.black_frame_percent is not None:
            add("black_frames", data.black_frame_percent <= 1, "warning",
                "Black-frame ratio is within the 1% threshold." if data.black_frame_percent <= 1 else "Black-frame ratio exceeds 1%.")
    if data.modality in {"video", "audio"}:
        add("duration", (data.duration_seconds or 0) > 0, "error", "Duration is present.")
        if data.audio_peak_dbfs is not None:
            add("audio_peak", data.audio_peak_dbfs <= -1, "warning",
                "Peak level leaves 1 dBFS headroom." if data.audio_peak_dbfs <= -1 else "Audio peak may clip; leave at least 1 dBFS headroom.")
        if data.clipping_percent is not None:
            add("audio_clipping", data.clipping_percent <= 0.1, "error",
                "Clipping is within tolerance." if data.clipping_percent <= 0.1 else "Clipping exceeds 0.1%.")
    if data.subtitle_sync_ms is not None:
        add("subtitle_sync", abs(data.subtitle_sync_ms) <= 200, "warning",
            "Subtitle timing is within ±200 ms." if abs(data.subtitle_sync_ms) <= 200 else "Subtitle timing differs by more than ±200 ms.")

    failed_errors = [item for item in checks if not item["passed"] and item["severity"] == "error"]
    failed_warnings = [item for item in checks if not item["passed"] and item["severity"] == "warning"]
    return {
        "status": "needs_review" if failed_errors or failed_warnings else "preflight_pass",
        "score": max(0, round(100 - 20 * len(failed_errors) - 8 * len(failed_warnings))),
        "checks": checks,
        "verified": data.measurement_source == "external_probe",
        "measurement_source": data.measurement_source,
        "limitations": [
            "This is a metadata-based technical preflight, not an AI review of visual meaning, speech quality, lip sync, or legal accuracy.",
            "Measurements are not independently verified by the server in this version.",
            "A preflight pass is not a guarantee that the final media is publication-ready.",
        ],
    }
