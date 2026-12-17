import json
import unicodedata
from pathlib import Path

import pytest
from andaaz.contracts import ReadingStatus, Word
from andaaz.numbers import read_amounts
from andaaz.segmenter import segment_words
from andaaz.transcript import low_confidence_words, words_from_transcribe

FIXTURE = Path(__file__).parents[1] / "fixtures" / "transcribe_part01.json"


def plain(text):
    """Transcribe writes some letters as one code point, this file as two."""
    return unicodedata.normalize("NFC", text)


def fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def fixture_segments():
    return segment_words(words_from_transcribe(fixture()))


def timed(*words_and_gaps):
    """timed("do", 0.3, "chammach"): words of 0.2 s, with the given pauses between."""
    words, clock = [], 0.0
    for item in words_and_gaps:
        if isinstance(item, str):
            words.append(Word(item, clock, clock + 0.2, 0.9))
            clock += 0.2
        else:
            clock += item
    return words


def texts(words, **options):
    return [segment.text for segment in segment_words(words, **options)]


def test_fixture_segments():
    assert [plain(segment.text) for segment in fixture_segments()] == [
        "आज हम मटर पुलाव बनाएंगे",
        "4 लोगों के लिए",
        "चावल रातभर भिगोए थे",
        "कुकर में 2 चम्मच घी डालो",
        "घी गरम होने दो",
        "अब इसमें प्याज डालो",
        "और सुनहरा होने तक भुनो",
        "तब तक टमाटर काट लेते हैं",
        "अरे जीरा तो पहले डालना था",
        "चलो अब डाल देते हैं",
        "अब एक चुटकी हींग डालो",
        "फिर पौने दो कटोरी चावल डालो",
        "और 35 कटोरी पानी",
        "नमक दो चम्मच",
        plain("सॉरी नहीं नहीं डेढ़ चम्मच"),
        "दो तीन हरी मिर्च डालो",
        plain("अब थोड़ी देर पकाओ"),
        "तीन सीटी आने दो",
        "बाद में ऊपर से धनिया डालेंगे",
        "हाँ अब हो गया",
        "तो हमने डाला",
        "घी",
        "प्याज",
        "जीरा",
        "हींग",
        "चावल और मटर",
    ]


def test_do_teen_goes_with_the_chillies_not_the_salt():
    segment = next(s for s in fixture_segments() if "मिर्च" in s.text)
    assert segment.text == "दो तीन हरी मिर्च डालो"
    (amount,) = read_amounts([word.text for word in segment.words])
    assert (amount.low, amount.high) == (2, 3)


def test_35_katori_in_the_fixture_becomes_a_question():
    segment = next(s for s in fixture_segments() if "35" in s.text)
    (amount,) = read_amounts([word.text for word in segment.words])
    assert amount.status is ReadingStatus.SUSPECT
    assert amount.suggested_words == "साढ़े तीन"
    assert amount.low is None


def test_thodi_der_in_the_fixture_is_not_flagged():
    segment = next(s for s in fixture_segments() if "देर" in s.text)
    assert read_amounts([word.text for word in segment.words]) == []


def test_punctuation_makes_no_difference():
    result = fixture()
    without = fixture()
    without["results"]["items"] = [
        item for item in result["results"]["items"] if item["type"] == "pronunciation"
    ]
    assert segment_words(words_from_transcribe(without)) == segment_words(
        words_from_transcribe(result)
    )


def test_no_word_is_lost_or_repeated():
    words = words_from_transcribe(fixture())
    segments = segment_words(words)
    assert tuple(word for segment in segments for word in segment.words) == words
    assert [s.segment_id for s in segments] == [f"S{n}" for n in range(1, len(segments) + 1)]
    for segment in segments:
        assert segment.words == words[segment.first_word - 1 : segment.last_word]


def test_cuts_at_pauses():
    words = timed("घी", "डालो", 0.4, "जीरा", "डालो")
    assert texts(words) == ["घी डालो", "जीरा डालो"]
    assert texts(words, pause_s=0.5) == ["घी डालो जीरा डालो"]
    assert segment_words([]) == []


def test_a_short_hesitation_does_not_break_an_amount():
    assert texts(timed("पौने", 0.3, "दो", 0.3, "कटोरी", "चावल")) == ["पौने दो कटोरी चावल"]


def test_a_long_gap_does_break_an_amount():
    assert texts(timed("चार", 2.0, "चम्मच", "से", "चलाओ")) == ["चार", "चम्मच से चलाओ"]


def test_the_verb_do_does_not_hold_a_pause():
    assert texts(timed("घी", "गरम", "होने", "दो", 0.3, "जीरा", "डालो")) == [
        "घी गरम होने दो", "जीरा डालो",
    ]


def test_one_amount_of_two_units_is_not_cut():
    assert texts(timed("ek", "kilo", "do", "sau", "gram", "aata")) == ["ek kilo do sau gram aata"]


@pytest.mark.parametrize("sentence, expected", [
    ("namak do chammach sorry dedh chammach", ["namak do chammach", "sorry dedh chammach"]),
    ("namak do chammach nahi nahi dedh chammach",
     ["namak do chammach", "nahi nahi dedh chammach"]),
    ("sorry jeera daalna bhool gayi", ["sorry jeera daalna bhool gayi"]),
])
def test_a_correction_starts_its_own_segment(sentence, expected):
    assert texts(timed(*sentence.split())) == expected


def test_low_confidence_words_in_the_fixture():
    words = words_from_transcribe(fixture())
    assert [(n, plain(word.text), word.confidence) for n, word in low_confidence_words(words)] == [
        (5, "बनाएंगे", 0.107), (11, "रातभर", 0.384), (32, "भुनो", 0.346), (56, "पौने", 0.296),
        (57, "दो", 0.348), (62, "35", 0.268), (71, plain("डेढ़"), 0.01), (74, "तीन", 0.401),
        (79, plain("थोड़ी"), 0.058), (83, "सीटी", 0.324), (100, "प्याज", 0.324),
    ]
