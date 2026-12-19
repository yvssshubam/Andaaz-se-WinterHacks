""" "Did you say this?": a yes keeps the amount, a no must lead to the real one."""

import dataclasses

import pytest
from andaaz.amount_answers import NOT_THIS, SAID_IT, amount_in
from andaaz.card import card_amount
from andaaz.checker import CheckSettings, check_recipe
from andaaz.grams import GramRange, GramsEngine, NoGrams, Why
from andaaz.lines import AMOUNT_UNCLEAR, amount_for_card, amount_to_scale, build_lines
from andaaz.sensitive import CHANGE_IT
from andaaz.servings import scaled
from andaaz.state import work_out
from andaaz.view import Priority, RecipeView
from checker_helpers import labelled_recipe, part_of

YES_NO_BUTTONS = [("हाँ, यही कहा था", "Haan, yahi kaha tha"),
                  ("नहीं, कुछ और कहा था", "Nahi, kuchh aur kaha tha")]
WATER = ("कुकर गरम करो", "35 कटोरी पानी डालो")


def add_with(sentence, ingredient, amount):
    return (sentence, {"type": "ingredient_amount", "vessel_event": "add", "items": [
        {"ingredient_words": ingredient, "amount_words": amount, "prep_words": []}]})


def unsure(*sentences_and_labels):
    return [part_of(*sentences_and_labels, confidence=0.2)]


HING_PINCH = unsure(add_with("एक चुटकी हींग डालो", [3], [1, 2]))
HING_SPOON = unsure(add_with("दो चम्मच हींग डालो", [3], [1, 2]))
RICE_CORRECTED = unsure(
    add_with("चावल दो कटोरी डालो", [1], [2, 3]),
    ("सॉरी तीन कटोरी", {"type": "correction", "linked_segment": "S1", "items": [
        {"ingredient_words": [], "amount_words": [2, 3], "prep_words": []}]}))


def about_the_amount(parts, **settings):
    """The questions about an amount, with the failures of the same run as a guard."""
    chosen = CheckSettings(**settings)
    report = check_recipe(parts, build_lines(parts, chosen), settings=chosen)
    assert report.failures == ()
    return [q for q in report.questions
            if q.rule in {"misheard_amount", "low_confidence_amount", "sensitive_amount"}]


def line_at(parts, segment_id, **settings):
    return next(line for line in build_lines(parts, CheckSettings(**settings))
                if line.segment_id == segment_id)


# Every "did you say this?" question: (parts, key, the line it is about)
ASKED = {
    "misheard": (labelled_recipe(*WATER), "P1S2/1", "P1S2"),
    "unsure_correction": (RICE_CORRECTED, "P1S2/2", "P1S2"),
    "unsure_pinch": (HING_PINCH, "P1S1/1", "P1S1"),
    "unsure_spoon": (HING_SPOON, "P1S1/1", "P1S1"),
}


@pytest.mark.parametrize("parts, key, segment_id", ASKED.values(), ids=ASKED)
def test_did_you_say_this_has_the_two_approved_buttons(parts, key, segment_id):
    (question,) = about_the_amount(parts)
    assert question.answer_to == key
    assert question.choices == (SAID_IT, NOT_THIS)
    assert [(b.hindi, b.hinglish) for b in question.buttons] == YES_NO_BUTTONS
    assert question.blocking


@pytest.mark.parametrize("parts, key, segment_id", ASKED.values(), ids=ASKED)
def test_a_no_asks_for_the_real_amount_with_her_clip(parts, key, segment_id):
    """Never a line with no amount and no open question."""
    (question,) = about_the_amount(parts, amount_answers={key: NOT_THIS})
    assert "कितनी मात्रा थी?" in question.message
    assert (question.choices, question.buttons) == ((), ())  # she types
    assert question.suggested_words is None  # the guess she said no to is not offered again
    assert (question.answer_to, question.segment_id, question.blocking) == (key, segment_id, True)
    assert question.clip_start is not None and question.clip_end > question.clip_start
    line = line_at(parts, segment_id, amount_answers={key: NOT_THIS})
    assert amount_for_card(line) == AMOUNT_UNCLEAR
    assert amount_to_scale(line) is None
    assert line.amount_text  # as recorded, untouched


@pytest.mark.parametrize("parts, key, segment_id", ASKED.values(), ids=ASKED)
def test_the_amount_she_types_is_on_the_line_and_settles_it(parts, key, segment_id):
    answers = {key: " डेढ़ चम्मच "}
    assert about_the_amount(parts, amount_answers=answers) == []
    heard = line_at(parts, segment_id)
    line = line_at(parts, segment_id, amount_answers=answers)
    assert amount_for_card(line) == "डेढ़ चम्मच"
    assert dataclasses.replace(line, amount_answer=None) == heard  # both versions are kept
    twice = scaled(amount_to_scale(line), amount_for_card(line), 2)
    assert (twice.low, twice.unit) == (3, "spoon")


def test_yes_to_the_likely_amount_puts_it_on_the_card():
    parts = labelled_recipe(*WATER)
    assert about_the_amount(parts, amount_answers={"P1S2/1": SAID_IT}) == []
    line = line_at(parts, "P1S2", amount_answers={"P1S2/1": SAID_IT})
    assert (line.amount_text, amount_for_card(line)) == ("35 कटोरी", "साढ़े तीन कटोरी")


def test_yes_to_the_heard_amount_keeps_it():
    assert about_the_amount(RICE_CORRECTED, amount_answers={"P1S2/2": SAID_IT}) == []
    line = line_at(RICE_CORRECTED, "P1S2", amount_answers={"P1S2/2": SAID_IT})
    assert (line.amount_answer, amount_for_card(line)) == (None, "तीन कटोरी")


def test_yes_to_a_pinch_still_asks_which_pinch():
    """Hearing it right does not say how big the pinch is."""
    (question,) = about_the_amount(HING_PINCH, amount_answers={"P1S1/1": SAID_IT})
    assert question.message == 'छोटी बात, पर ज़रूरी। "एक चुटकी हींग": छोटी चुटकी या पूरी चुटकी?'
    assert question.blocking and question.priority == Priority.SAFETY
    assert about_the_amount(HING_PINCH, amount_answers={"P1S1/1": SAID_IT},
                            sensitive_answers={"हींग": "poori chutki"}) == []


def test_a_typed_pinch_still_asks_which_pinch():
    (question,) = about_the_amount(HING_SPOON, amount_answers={"P1S1/1": "एक चुटकी"})
    assert question.message == 'छोटी बात, पर ज़रूरी। "एक चुटकी हींग": छोटी चुटकी या पूरी चुटकी?'


def test_yes_to_a_spoon_of_hing_settles_it():
    assert about_the_amount(HING_SPOON, amount_answers={"P1S1/1": SAID_IT}) == []


@pytest.mark.parametrize("kitchen, change_it", [
    (("कुकर में दाल डालो", "दो चम्मच हींग डालो"), "P1S2/1"),
    (("कुकर में दाल डालो", "हींग डालो"), "P1S2/1"),
])
def test_change_it_and_a_missing_amount_let_her_say_how_much(kitchen, change_it):
    parts = labelled_recipe(*kitchen)
    (question,) = about_the_amount(parts, sensitive_answers={"हींग": CHANGE_IT})
    assert question.message == "छोटी बात, पर ज़रूरी। हींग: कितनी मात्रा?"
    assert (question.choices, question.answer_to) == ((), change_it)
    typed = {change_it: "आधा चम्मच"}
    assert about_the_amount(parts, sensitive_answers={"हींग": CHANGE_IT}, amount_answers=typed) == []
    assert amount_for_card(line_at(parts, "P1S2", amount_answers=typed)) == "आधा चम्मच"


@pytest.mark.parametrize("answer", ["", "  ", "skip"])
def test_no_answer_and_a_skip_leave_the_first_question_open(answer):
    (question,) = about_the_amount(labelled_recipe(*WATER), amount_answers={"P1S2/1": answer})
    assert question.choices == (SAID_IT, NOT_THIS)


@pytest.mark.parametrize("answer", ["हाँ", "nahi", "Yes", "poori chutki", "level"])
def test_a_yes_or_another_button_is_never_an_amount(answer):
    (question,) = about_the_amount(labelled_recipe(*WATER), amount_answers={"P1S2/1": answer})
    assert question.choices == ()  # still asked how much
    assert amount_for_card(line_at(labelled_recipe(*WATER), "P1S2",
                                   amount_answers={"P1S2/1": answer})) == AMOUNT_UNCLEAR


def test_a_yes_with_nothing_to_say_yes_to_settles_nothing():
    parts = labelled_recipe("कुकर गरम करो", "साढ़े चम्मच हल्दी डालो")
    report = check_recipe(parts, settings=CheckSettings(amount_answers={"P1S2/1": SAID_IT}))
    assert "unclear_amount" in {q.rule for q in report.questions}


def test_an_unclear_amount_is_settled_by_her_words():
    parts = labelled_recipe("कुकर गरम करो", "साढ़े चम्मच हल्दी डालो")
    chosen = CheckSettings(amount_answers={"P1S2/1": "साढ़े तीन चम्मच"})
    report = check_recipe(parts, build_lines(parts, chosen), settings=chosen)
    assert "unclear_amount" not in {q.rule for q in report.questions}
    assert amount_for_card(build_lines(parts, chosen)[1]) == "साढ़े तीन चम्मच"


@pytest.mark.parametrize("typed, value", [
    ("डेढ़ चम्मच", 1.5), ("3 chammach", 3), ("थोड़ा सा", None), ("35 कटोरी", None),
    ("एक चम्मच और दो कटोरी", None), (None, None),
])
def test_only_one_clear_typed_amount_is_worked_out(typed, value):
    found = amount_in(typed)
    assert (found.low if found else None) == value


def test_words_without_a_number_stay_her_words():
    typed = {"P1S2/1": "थोड़ा सा"}
    assert about_the_amount(labelled_recipe(*WATER), amount_answers=typed) == []
    line = line_at(labelled_recipe(*WATER), "P1S2", amount_answers=typed)
    assert (amount_for_card(line), amount_to_scale(line)) == ("थोड़ा सा", None)


# Grams and the card never use an amount she said no to

@pytest.mark.parametrize("answer, card_words", [
    (NOT_THIS, AMOUNT_UNCLEAR), ("एक कटोरी", "एक कटोरी")])
def test_the_denied_amount_gives_no_grams_and_no_fill_question(answer, card_words):
    parts = labelled_recipe("एक कटोरी मतलब 200 एमएल", "कुकर गरम करो", "दो समतल कटोरी चावल डालो")

    def worked_out(**settings):
        view = RecipeView(parts, CheckSettings(**settings))
        report = check_recipe(parts, settings=view.settings)
        engine = GramsEngine(view, work_out(view), ())  # even with no open question
        line = next(line for line in build_lines(parts) if line.segment_id == "P1S3")
        return report, engine.for_line(line), card_amount(engine, line, engine.for_line(line))

    assert isinstance(worked_out()[1], GramRange)
    report, grams, card = worked_out(amount_answers={"P1S3/1": answer})
    assert grams == NoGrams(Why.HER_ANSWER)
    assert (card.words, card.grams, card.hint) == (card_words, None, None)
    assert "fill_not_said" not in {q.rule for q in report.questions}


def test_two_amounts_in_one_line_are_answered_apart():
    parts = unsure(("एक चुटकी हींग और एक चुटकी केसर डालो", {
        "type": "ingredient_amount", "vessel_event": "add", "items": [
            {"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []},
            {"ingredient_words": [7], "amount_words": [5, 6], "prep_words": []}]}))
    assert [q.answer_to for q in about_the_amount(parts)] == ["P1S1/1", "P1S1/5"]
    hing, kesar = build_lines(parts, CheckSettings(amount_answers={"P1S1/5": "दो धागे"}))
    assert (amount_for_card(hing), amount_for_card(kesar)) == ("एक चुटकी", "दो धागे")
