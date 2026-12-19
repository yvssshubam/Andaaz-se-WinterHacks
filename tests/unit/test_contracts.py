import json
from fractions import Fraction

import pytest
from andaaz.contracts import (
    AmountReading,
    Line,
    ReadingStatus,
    Segment,
    SegmentType,
    SizeState,
    UnitKind,
    UtensilSize,
    Word,
    from_plain,
    to_plain,
)
from andaaz.numbers import read_amounts


def line(**changes):
    (amount,) = read_amounts(["paune", "do", "katori"])
    fields = {
        "line_number": 2, "segment_id": "P1S4", "type": SegmentType.INGREDIENT_AMOUNT,
        "her_words": "paune do katori chawal", "start": 1.5, "end": 2.5, "amount": amount,
    }
    return Line(**{**fields, **changes})


def test_a_line_survives_json_with_its_exact_amount():
    saved = json.loads(json.dumps(to_plain(line())))
    assert saved["amount"]["low"] == "7/4"
    assert from_plain(Line, saved) == line()


def test_a_segment_survives_json():
    segment = Segment(1, 3, 10, (Word("घी", 1.0, 1.2, 0.9), Word("डालो", 1.2, 1.5, 0.8)))
    assert from_plain(Segment, json.loads(json.dumps(to_plain(segment)))) == segment


def test_unknown_fields_and_values_are_refused():
    with pytest.raises(ValueError, match="no field"):
        from_plain(Word, {"text": "घी", "start": 1, "end": 2, "confidence": 1, "guess": "oil"})
    with pytest.raises(ValueError):
        from_plain(SegmentType, "recipe")
    with pytest.raises(ValueError):
        from_plain(Word, {"text": None, "start": 1, "end": 2, "confidence": 1})


def test_segment_positions_are_one_based():
    segment = Segment(2, 5, 10, (Word("halka", 0, 1, 1), Word("mehroon", 1, 2, 1)))
    assert (segment.segment_id, segment.full_id, segment.last_word) == ("S5", "P2S5", 11)
    assert [word.text for word in segment.words_at((1,))] == ["halka"]
    for missing in (0, 3):
        with pytest.raises(ValueError, match="no word"):
            segment.words_at((missing,))


@pytest.mark.parametrize("status", [
    ReadingStatus.SUSPECT, ReadingStatus.UNPARSED, ReadingStatus.NOT_AMOUNT,
])
def test_an_unsure_reading_can_never_hold_a_value(status):
    with pytest.raises(ValueError, match="cannot hold a value"):
        AmountReading(status=status, positions=(1,), low=Fraction(35), high=Fraction(35),
                      reason="misheard")


def test_a_parsed_reading_needs_a_proper_range():
    with pytest.raises(ValueError):
        AmountReading(ReadingStatus.PARSED, (1,), Fraction(3), Fraction(2),
                      unit_kind=UnitKind.COUNT)


@pytest.mark.parametrize("source", ["her_words", "her_answer"])
def test_what_she_states_is_stored_30_percent_each_way(source):
    size = UtensilSize.said(Fraction(200), "ml", source)
    assert (size.state, size.low, size.high) == (SizeState.SAID_BY_COOK, 140, 260)


def test_time_and_people_are_not_ingredient_amounts():
    kinds = {
        sentence: read_amounts(sentence.split())[0].is_ingredient_amount
        for sentence in ("do katori", "do pyaaz", "das minute", "4 log", "teen seeti", "35 katori")
    }
    assert kinds == {"do katori": True, "do pyaaz": True, "das minute": False, "4 log": False,
                     "teen seeti": False, "35 katori": False}


def test_a_utensil_size_starts_unknown():
    assert UtensilSize().state is SizeState.UNKNOWN


@pytest.mark.parametrize("fields", [
    {"state": SizeState.UNKNOWN, "low": Fraction(100), "high": Fraction(180)},
    {"state": SizeState.SHAPE_KNOWN_WIDTH_UNKNOWN},
    {"state": SizeState.SAID_BY_COOK, "low": Fraction(190), "high": Fraction(210),
     "measure": "gram", "source": "her_words"},
    {"state": SizeState.APPROXIMATE, "low": Fraction(150), "high": Fraction(150),
     "measure": "ml", "source": "ar_capture"},
    {"state": SizeState.APPROXIMATE, "low": Fraction(140), "high": Fraction(160), "measure": "ml"},
    # A measured size may not slip in as one exact number by being marked "said"
    {"state": SizeState.SAID_BY_COOK, "low": Fraction(150), "high": Fraction(150),
     "measure": "ml", "source": "ar_capture"},
    {"state": SizeState.SAID_BY_COOK, "low": Fraction(150), "high": Fraction(150),
     "measure": "ml", "source": "palm_ratio"},
    # What she states is never exact, nor a narrow range, also as an "approximate" answer
    {"state": SizeState.SAID_BY_COOK, "low": Fraction(200), "high": Fraction(200),
     "measure": "ml", "source": "her_words"},
    {"state": SizeState.SAID_BY_COOK, "low": Fraction(200), "high": Fraction(200),
     "measure": "ml", "source": "her_answer"},
    {"state": SizeState.APPROXIMATE, "low": Fraction(195), "high": Fraction(205),
     "measure": "ml", "source": "her_answer"},
])
def test_dishonest_sizes_are_refused(fields):
    with pytest.raises(ValueError):
        UtensilSize(**fields)
