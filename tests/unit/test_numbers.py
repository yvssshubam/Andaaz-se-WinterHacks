import itertools
import json
import unicodedata
from fractions import Fraction
from pathlib import Path

import pytest
from andaaz.contracts import Fill, PackSize, ReadingStatus, UnitKind
from andaaz.numbers import _looks_like_number, amount_at, read_amounts, variable_letter
from andaaz.text import match_key
from andaaz.transcript import words_from_transcribe

FIXTURE = Path(__file__).parents[1] / "fixtures" / "transcribe_part01.json"
PARSED, SUSPECT = ReadingStatus.PARSED, ReadingStatus.SUSPECT
UNPARSED, NOT_AMOUNT = ReadingStatus.UNPARSED, ReadingStatus.NOT_AMOUNT


def read(sentence):
    return read_amounts(sentence.split())


def read_one(sentence):
    readings = read(sentence)
    assert len(readings) == 1, readings
    return readings[0]


# (her words, low, high, unit, kind, 1-based positions used)
PARSED_CASES = [
    # the pulao clip
    ("paune do katori chawal", "7/4", "7/4", "katori", "vessel", (1, 2, 3)),
    ("पौने दो कटोरी चावल डालो", "7/4", "7/4", "katori", "vessel", (1, 2, 3)),
    ("do chammach ghee", "2", "2", "spoon", "vessel", (1, 2)),
    ("ek chutki hing", "1", "1", "pinch", "pinch", (1, 2)),
    ("एक चुटकी हींग डालो", "1", "1", "pinch", "pinch", (1, 2)),
    ("do teen hari mirch", "2", "3", None, "count", (1, 2)),
    ("दो तीन हरी मिर्च डालो", "2", "3", None, "count", (1, 2)),
    ("4 लोगों के लिए", "4", "4", "people", "people", (1, 2)),
    ("तीन सीटी", "3", "3", "whistle", "event", (1, 2)),
    # digits and words give the same amount
    ("4", "4", "4", None, "not_stated", (1,)),
    ("चार", "4", "4", None, "not_stated", (1,)),
    ("४", "4", "4", None, "not_stated", (1,)),
    ("2 चम्मच", "2", "2", "spoon", "vessel", (1, 2)),
    ("दो चम्मच", "2", "2", "spoon", "vessel", (1, 2)),
    ("2-3 मिर्च", "2", "3", None, "count", (1,)),
    ("दो-तीन मिर्च", "2", "3", None, "count", (1,)),
    ("1.5 कटोरी दूध", "3/2", "3/2", "katori", "vessel", (1, 2)),
    ("1/2 कप दूध", "1/2", "1/2", "cup", "real", (1, 2)),
    ("1 1/2 cup doodh", "3/2", "3/2", "cup", "real", (1, 2, 3)),
    ("1½ cup doodh", "3/2", "3/2", "cup", "real", (1, 2)),
    ("200g paneer", "200", "200", "gram", "real", (1,)),
    # fractions
    ("dedh chammach namak", "3/2", "3/2", "spoon", "vessel", (1, 2)),
    ("डेढ़ चम्मच नमक", "3/2", "3/2", "spoon", "vessel", (1, 2)),
    ("dhai katori aata", "5/2", "5/2", "katori", "vessel", (1, 2)),
    ("ढाई कटोरी आटा", "5/2", "5/2", "katori", "vessel", (1, 2)),
    ("sawa katori doodh", "5/4", "5/4", "katori", "vessel", (1, 2)),
    ("सवा दो कटोरी दूध", "9/4", "9/4", "katori", "vessel", (1, 2, 3)),
    ("साढ़े तीन कटोरी पानी", "7/2", "7/2", "katori", "vessel", (1, 2, 3)),
    ("साढे तीन कटोरी पानी", "7/2", "7/2", "katori", "vessel", (1, 2, 3)),
    ("पौन कटोरी दही", "3/4", "3/4", "katori", "vessel", (1, 2)),
    ("paune ek katori dahi", "3/4", "3/4", "katori", "vessel", (1, 2, 3)),
    ("आधी कटोरी दही", "1/2", "1/2", "katori", "vessel", (1, 2)),
    ("paav chammach haldi", "1/4", "1/4", "spoon", "vessel", (1, 2)),
    ("teen chauthai cup doodh", "3/4", "3/4", "cup", "real", (1, 2, 3)),
    ("ek tihai cup doodh", "1/3", "1/3", "cup", "real", (1, 2, 3)),
    # real units
    ("paav kilo paneer", "1/4", "1/4", "kilo", "real", (1, 2)),
    ("aadha kilo aloo", "1/2", "1/2", "kilo", "real", (1, 2)),
    ("ek paav aloo", "1", "1", "paav", "real", (1, 2)),
    ("dedh sau gram paneer", "150", "150", "gram", "real", (1, 2, 3)),
    ("सवा सौ ग्राम मक्खन", "125", "125", "gram", "real", (1, 2, 3)),
    ("paune do sau gram maida", "175", "175", "gram", "real", (1, 2, 3, 4)),
    ("do sau pachaas gram maida", "250", "250", "gram", "real", (1, 2, 3, 4)),
    ("sau do sau gram maida", "100", "200", "gram", "real", (1, 2, 3, 4)),
    ("ek hazaar do sau ml paani", "1200", "1200", "ml", "real", (1, 2, 3, 4, 5)),
    ("ek kilo do sau gram aata", "1200", "1200", "gram", "real", (1, 2, 3, 4, 5)),
    ("35 ग्राम मक्खन", "35", "35", "gram", "real", (1, 2)),
    ("200 gram ka packet", "200", "200", "gram", "real", (1, 2)),
    # ranges
    ("do se teen chammach tel", "2", "3", "spoon", "vessel", (1, 2, 3, 4)),
    ("ek ya do chutki hing", "1", "2", "pinch", "pinch", (1, 2, 3, 4)),
    ("das pandrah kaju", "10", "15", None, "count", (1, 2)),
    ("dedh do katori paani", "3/2", "2", "katori", "vessel", (1, 2, 3)),
    ("saadhe teen chaar katori paani", "7/2", "4", "katori", "vessel", (1, 2, 3, 4)),
    ("2 3 हरी मिर्च", "2", "3", None, "count", (1, 2)),
    # counts and numbers without a unit
    ("do pyaaz", "2", "2", None, "count", (1,)),
    ("ek bada tamatar", "1", "1", None, "count", (1,)),
    ("aadha pyaaz", "1/2", "1/2", None, "count", (1,)),
    ("pyaaz teen daalo", "3", "3", None, "not_stated", (2,)),
    ("प्याज दो डालो", "2", "2", None, "not_stated", (2,)),
    # time is read, but it is not an ingredient amount
    ("das minute pakao", "10", "10", "minute", "time", (1, 2)),
    ("aadhe ghante ke liye", "1/2", "1/2", "hour", "time", (1, 2)),
    ("do baar chalao", "2", "2", "times", "event", (1, 2)),
    # one handful by grammar, and the chickpeas that end like a verb
    ("mutthi bhar dhaniya", "1", "1", "handful", "handful", (1, 2)),
    ("चने दो कटोरी", "2", "2", "katori", "vessel", (2, 3)),
    ("दाल दो कटोरी", "2", "2", "katori", "vessel", (2, 3)),
]


@pytest.mark.parametrize("sentence, low, high, unit, kind, positions", PARSED_CASES)
def test_amounts_are_read_exactly(sentence, low, high, unit, kind, positions):
    reading = read_one(sentence)
    assert reading.status is PARSED, reading
    assert (reading.low, reading.high) == (Fraction(low), Fraction(high))
    assert (reading.unit, reading.unit_kind) == (unit, UnitKind(kind))
    assert reading.positions == positions


NO_AMOUNT_HERE = [
    "thodi der pakao", "थोड़ी देर पकाओ", "थोडी देर पकाओ", "अब थोड़ी देर पकाओ", "kuch der rakho",
    "itni der", "der tak pakao", "der se daalna", "der baad", "थोड़ी देर कटोरी ढक के रखो",
    "thoda namak daalo", "namak chakh ke daalna", "दोनों मिलाओ", "दूसरा पैन लो",
    "चम्मच से चलाओ", "katori mein daalo", "जीरा साथ में डालो",
]


@pytest.mark.parametrize("sentence", NO_AMOUNT_HERE)
def test_lines_without_a_number_are_not_flagged(sentence):
    assert read(sentence) == []


NOT_AMOUNT_CASES = [
    ("daal do", "do_means_give"), ("डाल दो", "do_means_give"), ("घी गरम होने दो", "do_means_give"),
    ("namak daal do", "do_means_give"), ("तड़का दो", "do_means_give"),
    ("कटोरी भर दो", "do_means_give"), ("डाल दो कटोरी में", "do_means_give"),
    ("ek saath daalo", "idiom"), ("एक साथ मिलाओ", "idiom"), ("ek baar chalao", "idiom"),
    ("ek ek karke daalo", "one_by_one"), ("ek kadhai lo", "cookware"),
    ("एक बड़ी कढ़ाई लो", "cookware"), ("ek katori mein dahi lo", "container"),
    ("एक चम्मच से चलाओ", "tool"), ("do hisse karo", "division"), ("aadha paka chawal", "half_cooked"),
]


@pytest.mark.parametrize("sentence, reason", NOT_AMOUNT_CASES)
def test_number_words_that_are_not_amounts(sentence, reason):
    reading = read_one(sentence)
    assert (reading.status, reading.reason) == (NOT_AMOUNT, reason)


UNPARSED_CASES = [
    ("daal do katori", "do_give_or_two"),  # two katori of daal, or pour a katori
    ("डाल दो चम्मच घी", "do_give_or_two"),
    ("गरम होने दो तीन मिनट", "do_give_or_two"),
    ("नमक दो", "do_give_or_two"),
    ("पौने कटोरी चावल", "number_missing_after_paune"),
    ("साढ़े कटोरी पानी", "number_missing_after_saadhe"),
    ("teen do katori", "numbers_do_not_combine"),
    ("ek paanch katori", "numbers_do_not_combine"),
    ("do teen chaar mirch", "numbers_do_not_combine"),
    ("do do chammach", "numbers_do_not_combine"),
    ("ek aur chammach namak", "one_more"),
    ("एक और प्याज डालो", "one_more"),
    ("do paav", "paav_weight_or_bread"),
    ("do paav makkhan laga ke", "paav_weight_or_bread"),
    ("do chammach se zyada nahi", "part_or_limit"),
    ("एक कटोरी से थोड़ा ज़्यादा", "part_or_limit"),
    ("200 gram ke packet", "number_of_packets_missing"),
    ("1:30 पर निकालो", "unreadable_number"),
]


@pytest.mark.parametrize("sentence, reason", UNPARSED_CASES)
def test_ambiguous_lines_are_left_unparsed(sentence, reason):
    reading = read_one(sentence)
    assert (reading.status, reading.reason) == (UNPARSED, reason)
    assert reading.low is None and reading.high is None


@pytest.mark.parametrize("sentence, suggested, words", [
    ("35 कटोरी पानी", "7/2", "साढ़े तीन"),
    ("३५ कटोरी पानी", "7/2", "साढ़े तीन"),
    ("35 चम्मच तेल", "7/2", "साढ़े तीन"),
    ("35 बड़े चम्मच तेल", "7/2", "साढ़े तीन"),
    ("45 cup paani", "9/2", "साढ़े चार"),
    ("पैंतीस कटोरी पानी", "7/2", "साढ़े तीन"),
    ("15 कटोरी पानी", "3/2", "डेढ़"),
    ("25 कटोरी पानी", "5/2", "ढाई"),
    ("35 कटोरी में पानी", "7/2", "साढ़े तीन"),
])
def test_two_digits_ending_in_5_before_a_household_unit_are_misheard(sentence, suggested, words):
    reading = read_one(sentence)
    assert (reading.status, reading.reason) == (SUSPECT, "likely_misheard_half")
    assert reading.low is None and reading.high is None
    assert (reading.suggested, reading.suggested_words) == (Fraction(suggested), words)


@pytest.mark.parametrize("sentence, value", [
    ("35 ग्राम", 35), ("35 मिनट", 35), ("25 काजू", 25), ("5 कटोरी", 5), ("10 कटोरी", 10),
    ("3.5 कटोरी", Fraction(7, 2)),
])
def test_other_numbers_with_a_5_are_not_flagged(sentence, value):
    assert read_one(sentence).low == value


def test_a_range_with_a_misheard_number_gets_no_suggestion():
    reading = read_one("30 35 कटोरी पानी")
    assert (reading.status, reading.suggested) == (SUSPECT, None)


@pytest.mark.parametrize("sentence", ["der katori chawal", "देर कटोरी चावल", "नमक देर चम्मच"])
def test_der_before_a_household_unit_is_a_misheard_dedh(sentence):
    reading = read_one(sentence)
    assert (reading.status, reading.suggested) == (SUSPECT, Fraction(3, 2))
    assert reading.low is None


@pytest.mark.parametrize("sentence, value, fill", [
    ("do chammach bhar ke besan", "2", Fill.HEAPED),
    ("दो चम्मच भरके बेसन", "2", Fill.HEAPED),
    ("aadha chammach bhar ke haldi", "1/2", Fill.HEAPED),
    ("do level chammach besan", "2", Fill.LEVEL),
    ("ek chammach samtal besan", "1", Fill.LEVEL),
    ("do aadhi bhari katori dahi", "2", Fill.HALF),
    ("ek katori aadhi bhar ke dahi", "1", Fill.HALF),
    ("aadhi katori dahi", "1/2", Fill.UNKNOWN),  # the half is in the value, so it counts once
    ("ek katori bhar dahi", "1", Fill.UNKNOWN),
    ("do bhari hui katori dahi", "2", Fill.UNKNOWN),
    ("do chammach besan", "2", Fill.UNKNOWN),
])
def test_fill_words(sentence, value, fill):
    reading = read_one(sentence)
    assert (reading.low, reading.fill) == (Fraction(value), fill)


@pytest.mark.parametrize("sentence, size", [
    ("do chhote chammach namak", "small"), ("दो बड़े चम्मच तेल", "big"),
    ("ek chai ka chammach haldi", "tea"), ("do chammach tel", None),
])
def test_spoon_sizes_are_kept_apart(sentence, size):
    reading = read_one(sentence)
    assert (reading.unit, reading.unit_size) == ("spoon", size)


def test_a_packet_keeps_its_printed_weight():
    reading = read_one("ek 200 gram ka packet paneer")
    assert (reading.low, reading.unit) == (1, "packet")
    assert reading.pack_size == PackSize(Fraction(200), "gram")
    assert read_one("ek packet maggi").pack_size is None


@pytest.mark.parametrize("sentence", [
    "do chammach\u2026 sorry, dedh chammach",
    "दो चम्मच सॉरी नहीं नहीं डेढ़ चम्मच",
    "do chammach nahi dedh chammach",
])
def test_a_correction_keeps_both_amounts(sentence):
    first, second = read(sentence)
    assert (first.low, second.low) == (2, Fraction(3, 2))


def test_amounts_side_by_side_stay_separate():
    salt, chilli = read("डेढ़ चम्मच दो तीन हरी मिर्च")
    assert (salt.low, salt.unit, salt.positions) == (Fraction(3, 2), "spoon", (1, 2))
    assert (chilli.low, chilli.high, chilli.unit_kind) == (2, 3, UnitKind.COUNT)


@pytest.mark.parametrize("sentence, expected", [
    ("गरम होने दो दो मिनट", [None, 2]),
    ("डाल दो दो तीन हरी मिर्च", [None, 2]),
    ("डाल दो एक चुटकी हींग", [None, 1]),
])
def test_the_verb_do_does_not_hide_the_number_after_it(sentence, expected):
    assert [reading.low for reading in read(sentence)] == expected


def test_pointing_at_words_returns_the_number_read_by_code():
    words = ["dedh", "chammach", "namak", "do", "teen", "mirch"]
    assert amount_at(words, (1, 2)).low == Fraction(3, 2)
    assert amount_at(words, (5,)).high == 3
    assert amount_at(words, (3,)) is None
    assert amount_at(words, (2, 4)).reason == "several_numbers_here"


def test_variable_letters():
    assert [variable_letter(u) for u in ("katori", "spoon", "pinch", "handful", "gram")] == [
        "K", "C", "P", "H", None,
    ]


def plain(text):
    """Transcribe writes some letters as one code point, this file as two."""
    return unicodedata.normalize("NFC", text)


def fixture_words():
    result = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return [word.text for word in words_from_transcribe(result)]


def test_fixture_amounts():
    words = fixture_words()
    found = [
        (plain(" ".join(words[p - 1] for p in r.positions)), r.status.value, r.low, r.high)
        for r in read_amounts(words)
        if r.status is not NOT_AMOUNT
    ]
    assert found == [
        ("4 लोगों", "parsed", 4, 4),
        ("2 चम्मच", "parsed", 2, 2),
        ("एक चुटकी", "parsed", 1, 1),
        ("पौने दो कटोरी", "parsed", Fraction(7, 4), Fraction(7, 4)),
        ("35 कटोरी", "suspect", None, None),
        ("दो चम्मच", "parsed", 2, 2),
        (plain("डेढ़ चम्मच"), "parsed", Fraction(3, 2), Fraction(3, 2)),
        ("दो तीन", "parsed", 2, 3),
        ("तीन सीटी", "parsed", 3, 3),
    ]


def test_fixture_never_stores_35():
    for reading in read_amounts(fixture_words()):
        assert 35 not in (reading.low, reading.high)


ALL_SENTENCES = [case[0] for case in PARSED_CASES + NOT_AMOUNT_CASES + UNPARSED_CASES]


def assert_every_number_word_is_used_once(words):
    used = [p for reading in read_amounts(words) for p in reading.positions]
    assert len(used) == len(set(used))
    number_words = {n for n, w in enumerate(words, start=1) if _looks_like_number(match_key(w))}
    assert number_words <= set(used), words


@pytest.mark.parametrize("sentence", [*ALL_SENTENCES, " ".join(fixture_words())])
def test_every_number_word_ends_up_in_one_reading(sentence):
    assert_every_number_word_is_used_once(sentence.split())


def test_no_number_word_is_lost_in_any_order_of_tricky_words():
    tricky = "दो एक पौने साढ़े सवा आधा सौ 35 1/2 चौथाई कटोरी ग्राम पैकेट में से और भर के डाल प्याज देर भरी"
    for words in itertools.product(tricky.split(), repeat=3):
        assert_every_number_word_is_used_once(words)
