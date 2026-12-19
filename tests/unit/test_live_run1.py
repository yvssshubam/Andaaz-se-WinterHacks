"""Live run 1 (2026-12-19): a six minute upload, checked against the script it was read from.

The saved Transcribe result is run through today's segmenter, rule labeller, checker and line
builder, so a fix shows up here at once. No AWS. The script, the expected values and what went
wrong are in tests/fixtures/live_run1/live_run1_script.md.

Rows that fail today are strict xfails: once a row is fixed, its test fails until the mark is
removed. Moments are found by time, not by segment number, so cutting segments differently does
not break them.

Transcribe itself wrote "सवा" as 12 and "पाव" as 1. The right number is not in the transcript,
so those rows may only come true through a question: no value is stored until she answers.
"""

from fractions import Fraction

import pytest
from andaaz.amount_answers import amount_in
from andaaz.checker import CheckSettings, check_recipe, label_and_check
from andaaz.contracts import CueSense, ReadingStatus
from andaaz.labeller_rules import label_segments
from andaaz.lines import amount_to_scale, build_lines, lines_for_card
from andaaz.segmenter import segment_words
from andaaz.text import match_key
from andaaz.transcript import words_from_transcribe
from checker_helpers import TESTS, read_json

FOLDER = "fixtures/live_run1"
# The recording's files are kept out of git, so a fresh clone does not have them
MISSING = [name for name in ("part-01.transcribe.json", "part-01.segments.json",
                             "part-01.labels.json", "part-01.checked.json")
           if not (TESTS / FOLDER / name).is_file()]
if MISSING:
    pytest.skip(f"tests/{FOLDER}/ is not in git and this copy has no {', '.join(MISSING)}",
                allow_module_level=True)

QUARTER = Fraction(1, 4)


def not_yet(reason):
    return pytest.mark.xfail(raises=AssertionError, strict=True, reason=f"live run 1: {reason}")


def match_phrase(text):
    """Transcribe writes some letters as one code point, this file as two."""
    return [match_key(word) for word in text.split()]


class Run:
    """The recipe as it stands, with her answers so far."""

    def __init__(self, answers=None):
        settings = CheckSettings(amount_answers=answers or {})
        words = words_from_transcribe(read_json(f"{FOLDER}/part-01.transcribe.json"))
        segments = tuple(segment_words(words))
        self.checked = label_and_check(segments, lambda _: label_segments(segments), settings)
        self.card = lines_for_card(build_lines([self.checked.part], settings))

    def lines(self, start, end, ingredient=None):
        """Lines the card may show that begin between these seconds."""
        return [line for line in self.card if start <= line.start < end
                and (ingredient is None or line.ingredient == ingredient)]

    def amounts(self, start, end, ingredient=None):
        """(low, high, unit) of every amount stored as a value in that stretch."""
        found = [amount_to_scale(line) for line in self.lines(start, end, ingredient)]
        return [(a.low, a.high, a.unit) for a in found
                if a is not None and a.status is ReadingStatus.PARSED]

    def amount_questions(self, start, end):
        return [q for q in self.checked.questions
                if q.answer_to and q.clip_end is not None and start <= q.clip_end <= end]


@pytest.fixture(scope="module")
def run():
    return Run()


def test_the_saved_stage_files_belong_to_this_run():
    segments = read_json(f"{FOLDER}/part-01.segments.json")
    labels = read_json(f"{FOLDER}/part-01.labels.json")
    checked = read_json(f"{FOLDER}/part-01.checked.json")
    assert (segments["word_count"], len(segments["segments"])) == (997, 156)
    assert (len(labels["labels"]), len(labels["unplaced"])) == (53, 103)
    assert (len(checked["labels"]), len(checked["not_understood"])) == (53, 103)


# The expected-values table: amounts Transcribe wrote down correctly


@pytest.mark.parametrize("start, end, ingredient, expected", [
    pytest.param(14, 17, "चावल", (Fraction(7, 4), Fraction(7, 4), "katori"), id="paune_do_katori_chawal"),
    pytest.param(44, 50, "पानी", (Fraction(7, 2), Fraction(7, 2), "katori"), id="saadhe_teen_katori_paani",
                 marks=not_yet("three amounts under two verbs in one segment are left unplaced "
                               "(several_actions)")),
    pytest.param(157, 161, "हरी मिर्च", (2, 3, None), id="do_teen_hari_mirch"),
    pytest.param(147, 152, "लहसुन", (4, 5, None), id="chaar_paanch_kaliyan_lehsun",
                 marks=not_yet("'zyada mat daaliye' sits in the same segment, so the garlic is "
                               "left unplaced (negation)")),
    pytest.param(189, 191, "चना", (1, 1, "handful"), id="ek_mutthi_chana"),
])
def test_expected_amount(run, start, end, ingredient, expected):
    assert run.amounts(start, end, ingredient) == [expected]


def test_the_correction_to_three_katori_wins(run):
    assert run.amounts(72, 80) == [(3, 3, "katori")]


# The expected-values table: amounts Transcribe wrote down wrong


@pytest.mark.parametrize("start, end, ingredient, her_real_words, expected", [
    pytest.param(138, 141, "जीरा", "सवा चम्मच", (Fraction(5, 4), Fraction(5, 4), "spoon"),
                 id="sawa_chammach_jeera"),
    pytest.param(221, 224, "प्याज", "पाव कटोरी", (QUARTER, QUARTER, "katori"),
                 id="paav_katori_pyaaz_not_250_g",
                 marks=not_yet("Transcribe wrote 1 and she is asked, but the onion has no line to "
                               "hold her answer (prep_with_an_amount)")),
])
def test_a_misheard_amount_comes_right_only_through_her_answer(
    run, start, end, ingredient, her_real_words, expected
):
    assert amount_in(her_real_words) is not None
    assert run.amounts(start, end, ingredient) == []
    questions = run.amount_questions(start, end)
    assert len(questions) == 1 and questions[0].blocking
    answered = Run({questions[0].answer_to: her_real_words})
    assert answered.amounts(start, end, ingredient) == [expected]


@pytest.mark.parametrize("start, end", [
    pytest.param(138, 141, id="sawa_heard_as_12"),
    pytest.param(221, 224, id="paav_katori_heard_as_1"),
    pytest.param(262, 265, id="paav_chammach_heard_as_1"),
])
def test_a_wrongly_heard_number_is_never_stored_and_is_always_asked(run, start, end):
    """The two "paav" lines are not placed yet. This must still hold once the labeller reads them."""
    assert run.amounts(start, end) == []
    (question,) = run.amount_questions(start, end)
    assert question.blocking


def test_the_oil_heard_as_one_1_chammach_is_asked_about(run):
    """ "Ek bada chammach tel" was written "एक 1 चम्मच तेल". It used to vanish without a word."""
    (question,) = run.amount_questions(217, 220)
    assert question.rule == "unclear_amount"
    assert run.amounts(217, 219) == []


def test_every_question_about_an_amount_fits_in_the_first_six(run):
    """S11 asks at most six, in this order, so the ones a wrong amount hangs on come first."""
    ordered = check_recipe([run.checked.part]).questions_by_priority
    about_amounts = [q for q in ordered if q.rule in {
        "misheard_amount", "unclear_amount", "sensitive_amount", "low_confidence_amount"}]
    assert len(about_amounts) == 6 and list(ordered[:6]) == about_amounts
    assert ordered[0].segment_id is not None and "जीरा" in ordered[0].message


@pytest.mark.parametrize("start, end, ingredient, condition", [
    pytest.param(115, 118, "गरम पानी", "अगर दाल बहुत गाढ़ी लगे", id="water_for_thick_dal"),
    pytest.param(122, 125, "नमक", "थोड़ा कम लग रहा है", id="a_pinch_more_salt"),
    pytest.param(274, 277, "ठंडा पानी", "अगर रायता बहुत गाढ़ा लगे", id="water_for_thick_raita"),
])
def test_an_add_she_makes_only_sometimes_keeps_her_condition(run, start, end, ingredient, condition):
    (line,) = run.lines(start, end, ingredient)
    assert match_phrase(line.only_if) == match_phrase(condition)


def test_no_ingredient_is_made_of_words_that_name_none(run):
    names = [match_phrase(line.ingredient) for line in run.lines(0, 400) if line.ingredient]
    for wrong in ("हल्के हाथ", "बूँद तेल", "फेट", "उसका पानी हल्का", "तोड़"):
        assert match_phrase(wrong) not in names


# The expected-values table: amounts that are not a plain number


@not_yet("'neembu jitni' is taken as part of the ingredient's name, with no amount")
def test_tamarind_is_the_ingredient_and_the_lemon_is_its_size(run):
    (line,) = run.lines(206, 209)
    assert (line.ingredient, line.amount_text) == ("इमली", "नींबू जितनी")


def test_salt_is_to_taste_then_a_small_spoon_then_a_pinch_more(run):
    """Every addition of salt to the dal stays its own line. A running total is not built yet."""
    lines = run.lines(84, 125, "नमक")
    assert [line.cue_sense for line in lines] == [CueSense.TASTE, CueSense.NONE, CueSense.NONE]
    assert [line.amount_text for line in lines] == [None, "एक छोटा चम्मच", "एक चुटकी"]
    assert run.amounts(84, 125, "नमक") == [(1, 1, "spoon"), (1, 1, "pinch")]


@not_yet("'utna hi ... jitni' is refused as an amount shown by hand (amount_by_gesture)")
def test_jaggery_points_back_to_the_tamarind(run):
    """Her words stay the amount, and the label links to the line the tamarind was measured in."""
    part = run.checked.part
    starts = {segment.segment_id: segment.start for segment in part.segments}
    linked = [label.linked_segment for label in part.labels
              if 231 <= starts[label.segment_id] < 234]
    assert len(linked) == 1 and linked[0] is not None
    assert 206 <= starts[linked[0]] < 209
    assert [line.ingredient for line in run.lines(231, 234)] == ["गुड़"]


def test_servings_are_four(run):
    """Read from her words by the whole-recipe check, though the labeller left the line unplaced.
    The live run could not show this: nothing calls that check until S10."""
    servings = check_recipe([run.checked.part]).recipe_info.servings
    assert (servings.low, servings.high, servings.unit) == (4, 4, "people")
