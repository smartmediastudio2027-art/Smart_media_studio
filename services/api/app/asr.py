"""Optional, self-hosted Persian ASR adapter backed by whisper.cpp.

The executable and model are supplied by the deployment operator. Nothing is
downloaded at runtime and this feature is disabled unless explicitly enabled.
"""
import asyncio
import json
import math
import shutil
import tempfile
from pathlib import Path
from typing import Any


class ASRError(RuntimeError):
    pass


class ASRNotConfiguredError(ASRError):
    pass


class ASRTimeoutError(ASRError):
    pass


def _timestamp_seconds(value: str) -> float:
    value = value.strip().replace(",", ".")
    parts = value.split(":")
    if len(parts) != 3:
        raise ValueError("Invalid ASR timestamp")
    hours, minutes, seconds = parts
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def parse_whisper_json(payload: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Parse whisper.cpp JSON without trusting any model-generated paths."""
    if not isinstance(payload, dict):
        raise ValueError("ASR JSON root must be an object")
    raw_segments = payload.get("transcription")
    if not isinstance(raw_segments, list):
        raw_segments = payload.get("segments", [])
    segments: list[dict[str, Any]] = []
    for item in raw_segments:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        times = item.get("timestamps") or {}
        if not isinstance(times, dict):
            times = {}
        start = times.get("from", item.get("start"))
        end = times.get("to", item.get("end"))
        if not text or start is None or end is None:
            continue
        try:
            start_seconds = _timestamp_seconds(str(start)) if isinstance(start, str) else float(start)
            end_seconds = _timestamp_seconds(str(end)) if isinstance(end, str) else float(end)
        except (TypeError, ValueError):
            continue
        if math.isfinite(start_seconds) and math.isfinite(end_seconds) and start_seconds >= 0 and end_seconds > start_seconds:
            segments.append({
                "start_seconds": round(start_seconds, 3),
                "end_seconds": round(end_seconds, 3),
                "text": text[:4000],
            })
    full_text = " ".join(segment["text"] for segment in segments).strip()
    if not full_text:
        full_text = str(payload.get("text", "")).strip()
    return full_text[:30000], segments[:500]


async def _run(*args: str, timeout: int) -> tuple[int, str, str]:
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except asyncio.TimeoutError as exc:
        if "process" in locals() and process.returncode is None:
            process.kill()
            await process.communicate()
        raise ASRTimeoutError("پردازش گفتار از مهلت مجاز عبور کرد.") from exc
    except FileNotFoundError as exc:
        raise ASRNotConfiguredError("ابزار محلی تشخیص گفتار نصب یا پیکربندی نشده است.") from exc
    return process.returncode or 0, stdout.decode("utf-8", "replace")[:4000], stderr.decode("utf-8", "replace")[:4000]


async def transcribe_persian_audio(source: Path, settings) -> dict[str, Any]:
    """Convert an owned audio asset to 16 kHz mono WAV and run local Persian ASR."""
    binary = str(settings.asr_binary_path).strip()
    model = str(settings.asr_model_path).strip()
    if not settings.asr_enabled:
        raise ASRNotConfiguredError("تشخیص گفتار محلی هنوز فعال نشده است.")
    if not binary or not model:
        raise ASRNotConfiguredError("مسیر موتور یا مدل گفتار تنظیم نشده است.")
    executable = shutil.which(binary) if not Path(binary).is_absolute() else binary
    if not executable or not Path(executable).is_file():
        raise ASRNotConfiguredError("برنامه whisper-cli در تصویر سرویس نصب نیست.")
    if not Path(model).is_file():
        raise ASRNotConfiguredError("مدل فارسی در پوشه مدل‌ها نصب نشده است.")
    if not source.is_file():
        raise ASRError("فایل صوتی در دسترس نیست.")

    timeout = int(settings.asr_timeout_seconds)
    max_duration = int(settings.asr_max_duration_seconds)
    with tempfile.TemporaryDirectory(prefix="sms-asr-") as temp_dir:
        work = Path(temp_dir)
        probe_code, probe_out, _ = await _run(
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(source), timeout=min(timeout, 30),
        )
        if probe_code != 0:
            raise ASRError("خواندن مدت فایل صوتی ناموفق بود.")
        try:
            duration = float(probe_out.strip())
        except ValueError as exc:
            raise ASRError("مدت فایل صوتی قابل تشخیص نیست.") from exc
        if not math.isfinite(duration) or duration <= 0 or duration > max_duration:
            raise ASRError(f"مدت فایل باید حداکثر {max_duration} ثانیه باشد.")

        wav_path = work / "normalized.wav"
        ffmpeg_code, _, _ = await _run(
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(source),
            "-t", str(max_duration), "-ac", "1", "-ar", "16000",
            "-c:a", "pcm_s16le", "-y", str(wav_path), timeout=min(timeout, 120),
        )
        if ffmpeg_code != 0 or not wav_path.is_file():
            raise ASRError("تبدیل فایل صوتی برای تشخیص گفتار ناموفق بود.")

        output_base = work / "transcript"
        code, _, _ = await _run(
            executable, "-m", model, "-f", str(wav_path), "-l", "fa",
            "-oj", "-of", str(output_base), "-np", timeout=timeout,
        )
        json_path = output_base.with_suffix(".json")
        if code != 0 or not json_path.is_file():
            raise ASRError("موتور تشخیص گفتار نتوانست فایل را پردازش کند.")
        try:
            if json_path.stat().st_size > 4 * 1024 * 1024:
                raise ASRError("حجم خروجی تشخیص گفتار بیش از حد مجاز است.")
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ASRError("خروجی موتور تشخیص گفتار معتبر نیست.") from exc
        transcript, segments = parse_whisper_json(payload)
        parsed_segment_count = len(segments)
        segments = [segment for segment in segments if segment["end_seconds"] <= duration + 0.25]
        if parsed_segment_count and len(segments) != parsed_segment_count:
            transcript = " ".join(segment["text"] for segment in segments).strip()
        if not transcript:
            raise ASRError("گفتار قابل تشخیصی در فایل پیدا نشد.")
        return {
            "transcript": transcript,
            "segments": segments,
            "duration_seconds": duration,
            "engine": "whisper.cpp",
        }
