import pytest

from app.asr_benchmark import score_transcript


def test_benchmark_normalizes_persian_character_variants():
    result = score_transcript("كتاب علي", "کتاب علی")
    assert result["wer"] == 0
    assert result["cer"] == 0
    assert result["word_errors"] == 0


def test_benchmark_reports_word_and_character_errors():
    result = score_transcript("سلام دنیای خوب", "سلام جهان خوب")
    assert result["word_errors"] == 1
    assert result["character_errors"] > 0
    assert result["wer"] == pytest.approx(1 / 3)


def test_benchmark_rejects_empty_reference():
    with pytest.raises(ValueError, match="must not be empty"):
        score_transcript("  ", "متن فرضی")


def test_benchmark_handles_empty_hypothesis():
    result = score_transcript("سلام دنیا", "")
    assert result["wer"] == 1
    assert result["cer"] == 1
