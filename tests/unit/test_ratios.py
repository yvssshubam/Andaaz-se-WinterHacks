import dataclasses

import pytest
from andaaz.contracts import Line, SegmentType
from andaaz.numbers import read_amounts
from andaaz.ratios import ratio_within_vessel


def line(sentence, variable):
    (amount,) = read_amounts(sentence.split())
    return Line(1, "P1S1", SegmentType.INGREDIENT_AMOUNT, sentence, 0.0, 1.0,
                amount=amount, variable=variable)


@pytest.mark.parametrize("first, second, ratio", [
    ("2 katori chawal", "4 katori paani", (1, 2)),
    ("paune do katori chawal", "saadhe teen katori paani", (1, 2)),
    ("dedh katori chawal", "do katori paani", (3, 4)),
])
def test_same_katori_gives_an_exact_ratio(first, second, ratio):
    assert ratio_within_vessel(line(first, "K1"), line(second, "K1")) == ratio


@pytest.mark.parametrize("first, second, first_variable, second_variable", [
    ("2 katori chawal", "4 katori paani", "K1", "K2"),
    ("2 katori chawal", "4 katori paani", None, None),
    ("2 katori chawal", "do teen katori paani", "K1", "K1"),
    ("2 katori chawal", "35 katori paani", "K1", "K1"),
    ("ek chutki hing", "do chutki namak", "P", "P"),
    ("2 katori bhar ke chawal", "4 katori paani", "K1", "K1"),
])
def test_no_ratio_when_it_is_not_certain(first, second, first_variable, second_variable):
    assert ratio_within_vessel(line(first, first_variable), line(second, second_variable)) is None


def test_no_ratio_from_an_amount_she_corrected():
    old = dataclasses.replace(line("2 katori chawal", "K1"), replaced_by=2)
    assert ratio_within_vessel(old, line("4 katori paani", "K1")) is None


def test_no_ratio_without_an_amount():
    no_amount = Line(1, "P1S1", SegmentType.INGREDIENT_AMOUNT, "thoda paani", 0.0, 1.0,
                     variable="K1")
    assert ratio_within_vessel(no_amount, line("2 katori chawal", "K1")) is None
