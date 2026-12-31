import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import asr


def test_parse_whisper_cpp_transcription_and_timestamps():
    transcript, segments = asr.parse_whisper_json({
        "transcription": [
            {"timestamps": {"from": "00:00:00,000", "to": "00:00:01,250"}, "text": " سلام "},
            {"timestamps": {"from": "00:00:01,300", "to": "00:00:02,000"}, "text": "دنیا"},
        ]
    })
    assert transcript == "سلام دنیا"
    assert segments == [
        {"start_seconds": 0.0, "end_seconds": 1.25, "text": "سلام"},
        {"start_seconds": 1.3, "end_seconds": 2.0, "text": "دنیا"},
    ]


def test_parser_ignores_invalid_timestamp_segments_and_uses_fallback_text():
    transcript, segments = asr.parse_whisper_json({
        "text": "متن جایگزین",
        "transcription": [
            {"timestamps": {"from": "bad", "to": "00:00:01,000"}, "text": "نادیده"},
            {"timestamps": {"from": "00:00:02,000", "to": "00:00:01,000"}, "text": "نامعتبر"},
        ],
    })
    assert transcript == "متن جایگزین"
    assert segments == []


def test_parser_limits_segment_text_and_count():
    rows = [
        {"timestamps": {"from": f"00:00:{i:02d},000", "to": f"00:00:{i:02d},500"}, "text": "الف" * 5000}
        for i in range(510)
    ]
    transcript, segments = asr.parse_whisper_json({"transcription": rows})
    assert len(segments) == 500
    assert all(len(item["text"]) == 4000 for item in segments)
    assert len(transcript) <= 30000


def test_whisper_cpp_json_accepts_actual_cli_shape_with_offsets():
    transcript, segments = asr.parse_whisper_json({
        "transcription": [{
            "timestamps": {"from": "00:00:00,000", "to": "00:00:01,250"},
            "offsets": {"from": 0, "to": 125},
            "text": "سلام",
        }],
        "result": {"language": "fa"},
    })
    assert transcript == "سلام"
    assert segments[0]["start_seconds"] == 0.0
    assert segments[0]["end_seconds"] == 1.25


def test_parser_rejects_non_object_payload():
    with pytest.raises(ValueError):
        asr.parse_whisper_json([])


def _settings(model_path: Path, **overrides):
    values = {
        "asr_enabled": True,
        "asr_binary_path": "whisper-cli",
        "asr_model_path": str(model_path),
        "asr_timeout_seconds": 30,
        "asr_max_duration_seconds": 60,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _install_fake_binary(tmp_path, monkeypatch):
    binary = tmp_path / "whisper-cli"
    binary.write_text("test executable", encoding="utf-8")
    monkeypatch.setattr(asr.shutil, "which", lambda _: str(binary))


def test_local_transcription_pipeline_uses_persian_and_returns_segments(tmp_path, monkeypatch):
    source = tmp_path / "owned-audio.wav"
    source.write_bytes(b"fake audio")
    model = tmp_path / "model.bin"
    model.write_bytes(b"model")
    calls = []

    _install_fake_binary(tmp_path, monkeypatch)

    async def fake_run(*args, timeout):
        calls.append((args, timeout))
        if args[0] == "ffprobe":
            return 0, "8.5", ""
        if args[0] == "ffmpeg":
            Path(args[-1]).write_bytes(b"wav")
            return 0, "", ""
        output_base = Path(args[args.index("-of") + 1])
        output_base.with_suffix(".json").write_text(json.dumps({
            "transcription": [{
                "timestamps": {"from": "00:00:00,000", "to": "00:00:01,000"},
                "text": "سلام",
            }]
        }), encoding="utf-8")
        return 0, "", ""

    monkeypatch.setattr(asr, "_run", fake_run)
    result = asyncio.run(asr.transcribe_persian_audio(source, _settings(model)))

    assert result["transcript"] == "سلام"
    assert result["duration_seconds"] == 8.5
    assert result["segments"][0]["end_seconds"] == 1.0
    whisper_args = calls[-1][0]
    assert whisper_args[whisper_args.index("-l") + 1] == "fa"
    assert "-oj" in whisper_args
    assert all(timeout > 0 for _, timeout in calls)


def test_local_transcription_rejects_overlong_audio_before_conversion(tmp_path, monkeypatch):
    source = tmp_path / "owned-audio.wav"
    source.write_bytes(b"fake audio")
    model = tmp_path / "model.bin"
    model.write_bytes(b"model")
    calls = []
    _install_fake_binary(tmp_path, monkeypatch)

    async def fake_run(*args, timeout):
        calls.append(args)
        return 0, "61.0", ""

    monkeypatch.setattr(asr, "_run", fake_run)
    with pytest.raises(asr.ASRError, match="حداکثر"):
        asyncio.run(asr.transcribe_persian_audio(source, _settings(model)))
    assert len(calls) == 1
    assert calls[0][0] == "ffprobe"


def test_local_transcription_fails_closed_when_model_missing(tmp_path, monkeypatch):
    source = tmp_path / "owned-audio.wav"
    source.write_bytes(b"fake audio")
    _install_fake_binary(tmp_path, monkeypatch)
    with pytest.raises(asr.ASRNotConfiguredError, match="مدل فارسی"):
        asyncio.run(asr.transcribe_persian_audio(
            source, _settings(tmp_path / "missing-model.bin")
        ))


def test_local_transcription_is_disabled_by_default(tmp_path):
    source = tmp_path / "owned-audio.wav"
    source.write_bytes(b"fake audio")
    settings = _settings(tmp_path / "model.bin", asr_enabled=False)
    with pytest.raises(asr.ASRNotConfiguredError, match="فعال نشده"):
        asyncio.run(asr.transcribe_persian_audio(source, settings))



def test_parser_rejects_non_finite_timestamps():
    transcript, segments = asr.parse_whisper_json({
        "transcription": [
            {"start": float("nan"), "end": 1.0, "text": "نامعتبر"},
            {"start": 0.0, "end": float("inf"), "text": "نامعتبر"},
            {"start": 0.0, "end": 1.0, "text": "معتبر"},
        ]
    })
    assert transcript == "معتبر"
    assert len(segments) == 1


def test_local_transcription_rejects_oversized_json_output(tmp_path, monkeypatch):
    source = tmp_path / "owned-audio.wav"
    source.write_bytes(b"fake audio")
    model = tmp_path / "model.bin"
    model.write_bytes(b"model")
    _install_fake_binary(tmp_path, monkeypatch)

    async def fake_run(*args, timeout):
        if args[0] == "ffprobe":
            return 0, "8.5", ""
        if args[0] == "ffmpeg":
            Path(args[-1]).write_bytes(b"wav")
            return 0, "", ""
        output_base = Path(args[args.index("-of") + 1])
        output_base.with_suffix(".json").write_text(" " * (4 * 1024 * 1024 + 1), encoding="utf-8")
        return 0, "", ""

    monkeypatch.setattr(asr, "_run", fake_run)
    with pytest.raises(asr.ASRError, match="حجم خروجی"):
        asyncio.run(asr.transcribe_persian_audio(source, _settings(model)))



def test_local_transcription_rejects_segments_beyond_audio_duration(tmp_path, monkeypatch):
    source = tmp_path / "owned-audio.wav"
    source.write_bytes(b"fake audio")
    model = tmp_path / "model.bin"
    model.write_bytes(b"model")
    _install_fake_binary(tmp_path, monkeypatch)

    async def fake_run(*args, timeout):
        if args[0] == "ffprobe":
            return 0, "8.5", ""
        if args[0] == "ffmpeg":
            Path(args[-1]).write_bytes(b"wav")
            return 0, "", ""
        output_base = Path(args[args.index("-of") + 1])
        output_base.with_suffix(".json").write_text(json.dumps({
            "transcription": [{
                "timestamps": {"from": "00:00:09,000", "to": "00:00:10,000"},
                "text": "بیرون از بازه صوت",
            }]
        }), encoding="utf-8")
        return 0, "", ""

    monkeypatch.setattr(asr, "_run", fake_run)
    with pytest.raises(asr.ASRError, match="گفتار قابل تشخیصی"):
        asyncio.run(asr.transcribe_persian_audio(source, _settings(model)))
