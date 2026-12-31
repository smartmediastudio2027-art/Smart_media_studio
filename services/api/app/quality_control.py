"""Deterministic media QC plus bounded FFprobe/FFmpeg analysis."""
import json
import re
import subprocess
from pathlib import Path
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
    silence_percent: float | None = Field(default=None, ge=0, le=100)
    measurement_source: Literal["provider_reported", "external_probe", "user_supplied"] = "user_supplied"

    @model_validator(mode="after")
    def validate_modality_fields(self):
        if self.modality in {"image", "video"} and (self.width is None or self.height is None):
            raise ValueError("Image and video checks require width and height.")
        if self.modality in {"video", "audio"} and self.duration_seconds is None:
            raise ValueError("Video and audio checks require duration.")
        return self


def _run(command: list[str], timeout: int, output_limit: int = 256_000) -> str:
    try:
        completed = subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=timeout,
        )
        if len(completed.stdout) > output_limit or len(completed.stderr) > output_limit:
            raise ValueError("Media analysis output exceeded limit.")
        return completed.stdout if completed.stdout else completed.stderr
    except (subprocess.SubprocessError, OSError, UnicodeError) as exc:
        raise ValueError("Media could not be safely analyzed.") from exc


def probe_media(path: Path, modality: str) -> QualityInput:
    """Read stream metadata from a stored file with strict resource bounds."""
    if modality not in {"image", "video", "audio"} or not path.is_file():
        raise ValueError("Unsupported media or missing file.")
    entries = "format=duration:stream=codec_type,width,height,avg_frame_rate"
    output = _run([
        "ffprobe", "-v", "error", "-max_alloc", "67108864",
        "-probesize", "5000000", "-analyzeduration", "5000000",
        "-protocol_whitelist", "file,pipe", "-show_entries", entries,
        "-of", "json", str(path),
    ], timeout=10)
    try:
        data = json.loads(output)
    except json.JSONDecodeError as exc:
        raise ValueError("Media metadata was invalid.") from exc
    streams = data.get("streams") or []
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
    duration_raw = (data.get("format") or {}).get("duration")
    try:
        duration = float(duration_raw) if duration_raw is not None else None
    except (TypeError, ValueError):
        duration = None

    if modality == "image":
        if video is None:
            raise ValueError("No image stream was found.")
        return QualityInput(modality="image", width=video.get("width"),
                            height=video.get("height"), measurement_source="external_probe")
    if modality == "video":
        if video is None or duration is None or duration <= 0:
            raise ValueError("A valid video stream and duration were not found.")
        rate = None
        raw_rate = video.get("avg_frame_rate")
        if isinstance(raw_rate, str) and "/" in raw_rate:
            try:
                numerator, denominator = raw_rate.split("/", 1)
                if float(denominator):
                    rate = float(numerator) / float(denominator)
            except (TypeError, ValueError):
                pass
        return QualityInput(modality="video", width=video.get("width"),
                            height=video.get("height"), duration_seconds=duration,
                            frame_rate=rate, measurement_source="external_probe")
    if audio is None or duration is None or duration <= 0:
        raise ValueError("A valid audio stream and duration were not found.")
    return QualityInput(modality="audio", duration_seconds=duration,
                        measurement_source="external_probe")



def verify_media_integrity(path: Path, modality: str, duration: float | None = None) -> dict:
    """Decode media with FFmpeg so truncated/corrupt streams are not mistaken for healthy files.

    Images are decoded as one frame. Audio/video are decoded for up to ten minutes;
    longer files explicitly report partial coverage rather than a full-file pass.
    """
    if modality not in {"image", "video", "audio"} or not path.is_file():
        raise ValueError("Unsupported media or missing file.")
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-xerror",
        "-err_detect", "explode", "-max_alloc", "67108864",
        "-protocol_whitelist", "file,pipe", "-i", str(path),
    ]
    sampled_seconds = None
    if modality == "image":
        command += ["-map", "0:v:0", "-frames:v", "1"]
    else:
        sampled_seconds = min(max(float(duration or 0), 0.1), 600.0)
        if duration is not None:
            command += ["-t", f"{sampled_seconds:.3f}"]
        command += ["-map", "0:v?", "-map", "0:a?"]
    command += ["-threads", "2", "-f", "null", "-"]
    _run(command, timeout=120, output_limit=256_000)
    coverage = 100.0
    if duration and duration > 0 and sampled_seconds is not None:
        coverage = min(100.0, sampled_seconds / duration * 100)
    return {
        "passed": True,
        "method": "ffmpeg_full_decode" if coverage >= 100 else "ffmpeg_bounded_decode",
        "coverage_percent": round(coverage, 2),
        "sampled_seconds": round(sampled_seconds, 2) if sampled_seconds is not None else None,
        "limitations": [] if coverage >= 100 else [
            "Only the first 600 seconds were decoded; the remaining tail was not checked."
        ],
    }


def analyze_media_signals(path: Path, modality: str, duration: float) -> dict:
    """Analyze at most the first ten minutes for black frames, silence and peak level."""
    sample_seconds = min(max(duration, 0.1), 600.0)
    filters = []
    if modality == "video":
        filters.append("blackdetect=d=0.10:pix_th=0.10")
    if modality in {"video", "audio"}:
        filters.append("silencedetect=noise=-50dB:d=0.5")
        filters.append("volumedetect")
    if not filters:
        return {"sampled_seconds": 0, "coverage_percent": 100, "checks": {}}

    command = ["ffmpeg", "-hide_banner", "-nostats", "-v", "info",
               "-protocol_whitelist", "file,pipe", "-i", str(path),
               "-t", f"{sample_seconds:.3f}"]
    if modality == "video":
        command += ["-vf", filters[0], "-af", ",".join(filters[1:])]
    else:
        command += ["-af", ",".join(filters)]
    command += ["-f", "null", "-"]
    try:
        log = _run(command, timeout=45, output_limit=512_000)
    except ValueError:
        raise

    black_duration = sum(float(x) for x in re.findall(r"black_duration:([0-9.]+)", log))
    silence_duration = sum(float(x) for x in re.findall(r"silence_duration: ([0-9.]+)", log))
    peak_matches = re.findall(r"max_volume: ([+-]?[0-9.]+) dB", log)
    peak = float(peak_matches[-1]) if peak_matches else None
    checks = {}
    if modality == "video":
        checks["black_frame_percent"] = min(100.0, black_duration / sample_seconds * 100)
    checks["silence_percent"] = min(100.0, silence_duration / sample_seconds * 100)
    if peak is not None:
        checks["audio_peak_dbfs"] = peak
    return {
        "sampled_seconds": round(sample_seconds, 2),
        "coverage_percent": round(sample_seconds / duration * 100, 2),
        "checks": checks,
        "limitations": [
            "Only the first 600 seconds are analyzed for long media.",
            "Silence detection is a signal-level heuristic; it cannot determine whether silence is intentional.",
            "Peak level is measured, but clipping percentage and subtitle synchronization are not measured.",
        ],
    }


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
        if data.silence_percent is not None:
            add("silence_ratio", data.silence_percent <= 35, "warning",
                "Silence ratio is within the review threshold." if data.silence_percent <= 35 else "Long silence detected; review whether it is intentional.")
    if data.subtitle_sync_ms is not None:
        add("subtitle_sync", abs(data.subtitle_sync_ms) <= 200, "warning",
            "Subtitle timing is within ±200 ms." if abs(data.subtitle_sync_ms) <= 200 else "Subtitle timing differs by more than ±200 ms.")

    failed_errors = [x for x in checks if not x["passed"] and x["severity"] == "error"]
    failed_warnings = [x for x in checks if not x["passed"] and x["severity"] == "warning"]
    return {
        "status": "needs_review" if failed_errors or failed_warnings else "preflight_pass",
        "score": max(0, round(100 - 20 * len(failed_errors) - 8 * len(failed_warnings))),
        "checks": checks,
        "verified": data.measurement_source == "external_probe",
        "measurement_source": data.measurement_source,
        "limitations": [
            "Signal analysis does not assess visual meaning, speech intelligibility, lip sync, or legal accuracy.",
            "A preflight pass is not a guarantee that the final media is publication-ready.",
        ],
    }



def validate_generated_text(text: str, language: str) -> dict:
    """Hard gate for generated text assets; this is structural QC, not factual review."""
    if not isinstance(text, str) or not text.strip():
        return {"passed": False, "status": "rejected", "checks": [{"code": "non_empty", "passed": False}]}
    encoded = text.encode("utf-8")
    checks = [
        {"code": "non_empty", "passed": True},
        {"code": "size_limit", "passed": len(encoded) <= 2_000_000},
        {"code": "control_characters", "passed": not any(ord(ch) < 32 and ch not in "\\n\\r\\t" for ch in text)},
    ]
    if language == "fa":
        checks.append({"code": "persian_script", "passed": any("\\u0600" <= ch <= "\\u06ff" for ch in text)})
    passed = all(item["passed"] for item in checks)
    return {
        "passed": passed,
        "status": "preflight_pass" if passed else "rejected",
        "checks": checks,
        "verified": False,
        "limitations": ["Structural checks only; factual accuracy, fluency, safety, and publication suitability require human review."],
    }
