"""Builds checker inputs from the hand-labelled fixtures. Not a test file."""

import json
from pathlib import Path

from andaaz.checker import LabelledPart
from andaaz.checker.invented import first_version
from andaaz.checker.view import RecipeView
from andaaz.contracts import Label, Line, Segment, Word, from_plain
from andaaz.segmenter import segment_words
from andaaz.transcript import words_from_transcribe

TESTS = Path(__file__).parents[1]
EMPTY_LABEL = {
    "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none",
    "vessel": None, "vessel_words": [], "linked_segment": None, "cue_words": [],
    "texture_family": "none", "action_words": [], "items": [], "unsure": False, "flags": [],
}


def read_json(path):
    return json.loads((TESTS / path).read_text(encoding="utf-8"))


def full_label(segment_id, fields):
    return {"segment_id": segment_id, **EMPTY_LABEL, **fields}


def segment(sentence, number=1, part_number=1, confidence=0.95):
    words = tuple(
        Word(word, number * 10 + n * 0.3, number * 10 + n * 0.3 + 0.3, confidence)
        for n, word in enumerate(sentence.split())
    )
    return Segment(part_number, number, 1, words)


def part_of(*sentences_and_labels, part_number=1, confidence=0.95):
    """part_of(("jeera daalo", {"type": "step"}), ...)"""
    segments, labels = [], []
    for number, (sentence, fields) in enumerate(sentences_and_labels, start=1):
        segments.append(segment(sentence, number, part_number, confidence))
        if fields is not None:
            labels.append(from_plain(Label, full_label(f"S{number}", fields)))
    return LabelledPart(part_number, tuple(segments), tuple(labels))


def raw_labels(name):
    """Plain label data of a clean recipe, as {full id: label}."""
    return {
        f"P{part_number}S{number}": full_label(f"S{number}", row["label"])
        for part_number, rows in enumerate(read_json(f"fixtures/{name}.json")["parts"], start=1)
        for number, row in enumerate(rows, start=1)
    }


def clean_segments(name):
    """Segments by part. The pulao uses the real Transcribe words and times."""
    if name == "labels_part01":
        result = read_json("fixtures/transcribe_part01.json")
        return {1: tuple(segment_words(words_from_transcribe(result)))}
    parts = read_json(f"fixtures/{name}.json")["parts"]
    return {
        part_number: tuple(segment(row["words"], number, part_number)
                           for number, row in enumerate(rows, start=1))
        for part_number, rows in enumerate(parts, start=1)
    }


def parts_from(name, labels):
    return [
        LabelledPart(part_number, segments, tuple(
            from_plain(Label, label) for full_id, label in labels.items()
            if full_id.startswith(f"P{part_number}S")
        ))
        for part_number, segments in clean_segments(name).items()
    ]


def correct_lines(parts):
    """The lines a correct builder makes: one per item, or one for a segment without items."""
    view = RecipeView(parts)
    lines = []
    for full_id, label in view.labels.items():
        words = view.segments[full_id]
        for item in label.items or (None,):
            ingredient = amount = None
            positions = item.ingredient_words if item else ()
            if positions:
                ingredient = " ".join(word.text for word in words.words_at(positions))
            elif item:
                first = view.labels[first_version(view, full_id)].items[0].ingredient_words
                source = view.segments[first_version(view, full_id)]
                ingredient = " ".join(word.text for word in source.words_at(first))
            if item:
                amount = view.amount(full_id, item.amount_words)
            lines.append(Line(
                line_number=len(lines) + 1, segment_id=full_id, type=label.type,
                her_words=words.text, start=words.start, end=words.end, ingredient=ingredient,
                ingredient_words=positions, amount=amount, cue_sense=label.cue_sense,
                amount_text=amount and " ".join(w.text for w in words.words_at(amount.positions)),
            ))
    return lines


def found(issues):
    return {(issue.rule, issue.segment_id) for issue in issues}
