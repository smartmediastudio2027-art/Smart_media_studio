"""Offline Persian ASR benchmark metrics; no audio or transcript data is uploaded."""
from app.speech_quality import normalize_persian


def _distance(left: list[str], right: list[str]) -> int:
    """Levenshtein distance with O(min(n, m)) memory."""
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for i, token_left in enumerate(left, start=1):
        current = [i]
        for j, token_right in enumerate(right, start=1):
            current.append(min(
                current[-1] + 1,
                previous[j] + 1,
                previous[j - 1] + (token_left != token_right),
            ))
        previous = current
    return previous[-1]


def _clean(text: str) -> str:
    return " ".join(normalize_persian(text).split())


def score_transcript(reference: str, hypothesis: str) -> dict:
    """Return word/character error rates and edit counts for one reference pair."""
    reference = _clean(reference)
    hypothesis = _clean(hypothesis)
    if not reference:
        raise ValueError("Reference transcript must not be empty.")
    reference_words = reference.split()
    hypothesis_words = hypothesis.split()
    word_errors = _distance(reference_words, hypothesis_words)
    reference_chars = list(reference.replace(" ", ""))
    hypothesis_chars = list(hypothesis.replace(" ", ""))
    char_errors = _distance(reference_chars, hypothesis_chars)
    return {
        "wer": round(word_errors / len(reference_words), 6),
        "cer": round(char_errors / max(1, len(reference_chars)), 6),
        "word_errors": word_errors,
        "character_errors": char_errors,
        "reference_word_count": len(reference_words),
        "reference_character_count": len(reference_chars),
    }
