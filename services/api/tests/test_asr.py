from app.asr import parse_whisper_json


def test_parse_whisper_cpp_transcription_and_timestamps():
    transcript, segments = parse_whisper_json({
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
    transcript, segments = parse_whisper_json({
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
    transcript, segments = parse_whisper_json({"transcription": rows})
    assert len(segments) == 500
    assert all(len(item["text"]) == 4000 for item in segments)
    assert len(transcript) <= 30000


def test_whisper_cpp_json_accepts_actual_cli_shape_with_offsets():
    transcript, segments = parse_whisper_json({
        "transcription": [
            {
                "timestamps": {"from": "00:00:00,000", "to": "00:00:01,250"},
                "offsets": {"from": 0, "to": 125},
                "text": "سلام",
            }
        ],
        "result": {"language": "fa"},
    })
    assert transcript == "سلام"
    assert segments[0]["start_seconds"] == 0.0
    assert segments[0]["end_seconds"] == 1.25


def test_parser_ignores_non_object_payload():
    import pytest
    with pytest.raises(ValueError):
        parse_whisper_json([])
