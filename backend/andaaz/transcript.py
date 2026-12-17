"""Reading a saved Transcribe batch result."""

from collections.abc import Iterable

from andaaz.contracts import Word

LOW_CONFIDENCE = 0.5


def words_from_transcribe(result: dict) -> tuple[Word, ...]:
    """Every spoken word with its time and confidence. Punctuation is dropped:
    Transcribe guesses it, and it has no time of its own."""
    words = []
    for item in result["results"]["items"]:
        if item["type"] != "pronunciation":
            continue
        best = item["alternatives"][0]
        words.append(
            Word(
                text=best["content"],
                start=float(item["start_time"]),
                end=float(item["end_time"]),
                confidence=float(best["confidence"]),
            )
        )
    return tuple(words)


def low_confidence_words(
    words: Iterable[Word], threshold: float = LOW_CONFIDENCE
) -> list[tuple[int, Word]]:
    """(1-based position, word) for every word Transcribe was unsure about."""
    return [(n, word) for n, word in enumerate(words, start=1) if word.confidence < threshold]
