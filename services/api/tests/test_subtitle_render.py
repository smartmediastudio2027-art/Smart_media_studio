from pathlib import Path
import subprocess

import pytest

from app.subtitle_render import build_srt, render_subtitles


def test_build_srt_preserves_persian_and_orders_cues():
    result = build_srt([
        {"start_seconds": 2.25, "end_seconds": 3.5, "text": "سلام دنیا"},
        {"start_seconds": 0, "end_seconds": 1.1, "text": "آغاز"},
    ])
    assert result.startswith("1\n00:00:00,000 --> 00:00:01,100\nآغاز")
    assert "2\n00:00:02,250 --> 00:00:03,500\nسلام دنیا" in result


@pytest.mark.parametrize("cues", [
    [],
    [{"start_seconds": -1, "end_seconds": 1, "text": "bad"}],
    [{"start_seconds": 2, "end_seconds": 1, "text": "bad"}],
    [
        {"start_seconds": 0, "end_seconds": 2, "text": "first"},
        {"start_seconds": 1, "end_seconds": 3, "text": "overlap"},
    ],
])
def test_build_srt_rejects_invalid_or_overlapping_cues(cues):
    with pytest.raises(ValueError):
        build_srt(cues)


def test_build_srt_flattens_newlines_to_prevent_srt_injection():
    result = build_srt([{"start_seconds": 0, "end_seconds": 1, "text": "line one\n\n99\n00:00:00,000 --> 00:00:01,000\nspoof"}])
    assert "line one  99 00:00:00,000 --> 00:00:01,000 spoof" in result
    assert result.count("\n\n") == 0


def test_render_subtitles_invokes_ffmpeg_with_bounded_output(monkeypatch, tmp_path):
    source = tmp_path / "input.mp4"
    srt = tmp_path / "captions.srt"
    output = tmp_path / "output.mp4"
    source.write_bytes(b"video")
    srt.write_text("subtitle", encoding="utf-8")

    def fake_run(command, **kwargs):
        assert command[0] == "ffmpeg"
        assert "-fs" in command
        assert "52428800" in command
        assert any("Noto Sans Arabic" in part for part in command)
        output.write_bytes(b"rendered")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("app.subtitle_render.subprocess.run", fake_run)
    render_subtitles(source, srt, output, timeout=5, max_output_bytes=52_428_800)
    assert output.read_bytes() == b"rendered"


def test_render_subtitles_rejects_output_at_size_limit(monkeypatch, tmp_path):
    source = tmp_path / "input.mp4"
    srt = tmp_path / "captions.srt"
    output = tmp_path / "output.mp4"
    source.write_bytes(b"video")
    srt.write_text("subtitle", encoding="utf-8")

    def fake_run(command, **kwargs):
        output.write_bytes(b"x" * 10)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("app.subtitle_render.subprocess.run", fake_run)
    with pytest.raises(RuntimeError):
        render_subtitles(source, srt, output, timeout=5, max_output_bytes=10)



def test_render_trimmed_video_uses_bounded_numeric_arguments(monkeypatch, tmp_path):
    from app.subtitle_render import render_trimmed_video

    source = tmp_path / "input.mp4"
    output = tmp_path / "clip.mp4"
    source.write_bytes(b"video")

    def fake_run(command, **kwargs):
        assert command[0] == "ffmpeg"
        assert command[command.index("-ss") + 1] == "2.500"
        assert command[command.index("-t") + 1] == "7.500"
        assert "-fs" in command
        output.write_bytes(b"clip")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("app.subtitle_render.subprocess.run", fake_run)
    render_trimmed_video(source, output, 2.5, 10, timeout=5, max_output_bytes=100)
    assert output.read_bytes() == b"clip"


@pytest.mark.parametrize("start,end", [
    (-1, 2),
    (2, 2),
    (4, 3),
    (0, 601),
    (float("nan"), 2),
    (0, float("inf")),
])
def test_render_trimmed_video_rejects_invalid_ranges(tmp_path, start, end):
    from app.subtitle_render import render_trimmed_video

    with pytest.raises(ValueError):
        render_trimmed_video(tmp_path / "input.mp4", tmp_path / "clip.mp4", start, end)
