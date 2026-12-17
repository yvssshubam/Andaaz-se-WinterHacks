import pytest
from andaaz.rules import number_words as table
from andaaz.text import match_key, same_word


@pytest.mark.parametrize("first, second", [
    ("प्याज़", "प्याज"),
    ("भूनो", "भुनो"),
    ("डेढ़", "डेढ"),
    ("डे\u095d", "डेढ\u093c"),  # one code point, or letter plus nukta
    ("साढ़े", "साढे"),
    ("पाँच", "पांच"),
    ("पन्द्रह", "पंद्रह"),
    ("घण्टा", "घंटा"),
    ("चम्मच।", "चम्मच"),
    ("Chaar", "char"),
])
def test_spellings_of_one_word_match(first, second):
    assert same_word(first, second)


@pytest.mark.parametrize("first, second", [
    ("सौ", "सो"), ("और", "ओर"), ("दाल", "डाल"), ("सात", "साथ"), ("देर", "डेढ़"),
])
def test_different_words_stay_different(first, second):
    assert not same_word(first, second)


def test_doubled_consonants_are_not_read_as_a_nasal():
    assert match_key("चम्मच") == "चम्मच"


def test_number_tables_do_not_clash():
    tables = [
        table.CARDINALS, table.MULTIPLIERS, table.WHOLE_FRACTIONS, table.PARTS_OF_ONE,
        table.QUARTER_LESS, table.QUARTER_MORE, table.HALF_MORE, table.UNITS,
    ]
    for n, first in enumerate(tables):
        for second in tables[n + 1:]:
            assert not set(first) & set(second)


def test_every_number_up_to_99_has_a_word():
    assert set(table.CARDINALS.values()) == set(range(100))
