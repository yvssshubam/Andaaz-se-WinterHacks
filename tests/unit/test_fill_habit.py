""" "Level or heaped?" and "Same as your 200 g katori?" (user's decisions, 2026-12-19)."""

import pytest
from andaaz.checker import CheckSettings, check_recipe
from andaaz.contracts import Fill
from andaaz.fill_habit import FillHabit, fill_habit
from andaaz.grams import GramRange, GramsEngine
from andaaz.lines import build_lines
from andaaz.state import work_out
from andaaz.view import FillPick, RecipeView
from checker_helpers import labelled_recipe

LEVEL, HEAPED = Fill.LEVEL, Fill.HEAPED
STATED = "एक कटोरी मतलब 200 एमएल"
RICE = (STATED, "कुकर में दो कटोरी चावल डालो")
GRAMS_OF_RICE = ("एक कटोरी चावल मतलब 200 ग्राम", "कुकर में दो कटोरी चावल डालो")


def picks(*fills, unit="katori"):
    """One final pick per earlier recipe, oldest first."""
    return tuple(FillPick(f"old{n}", unit, fill) for n, fill in enumerate(fills))


def questions(sentences, rule="fill_not_said", **settings):
    report = check_recipe(labelled_recipe(*sentences), settings=CheckSettings(**settings))
    return [q for q in report.questions if q.rule == rule]


def shown(sentences, **settings):
    parts = labelled_recipe(*sentences)
    chosen = CheckSettings(**settings)
    view = RecipeView(parts, chosen)
    engine = GramsEngine(view, work_out(view), check_recipe(parts, settings=chosen).questions)
    result = engine.for_line([line for line in build_lines(parts) if line.amount][-1])
    assert isinstance(result, GramRange), result
    return result.shown


def test_no_fill_word_asks_once_without_blocking_and_keeps_the_full_range():
    sentences = (*RICE, "एक कटोरी आटा डालो")
    (question,) = questions(sentences)
    assert (question.segment_id, question.blocking, question.choices) == \
        ("P1S2", False, ("level", "heaped"))
    assert question.suggested_words is None  # no earlier pick: nothing is guessed
    assert shown(RICE) == (200, 930)


@pytest.mark.parametrize("answer, grams", [(LEVEL, (200, 470)), (HEAPED, (240, 930))])
def test_her_answer_is_used_and_not_asked_again(answer, grams):
    assert questions(RICE, fill_answers={"katori": answer}) == []
    assert shown(RICE, fill_answers={"katori": answer}) == grams


@pytest.mark.parametrize("add", [
    "दो समतल कटोरी चावल डालो", "दो कटोरी भर के चावल डालो", "दो कटोरी पानी डालो",
    "एक चुटकी चावल डालो", "200 ग्राम चावल डालो",
])
def test_fill_words_liquids_and_other_units_are_not_asked(add):
    assert questions(("कुकर गरम करो", add)) == []


def test_her_fill_word_wins_over_her_habit():
    level = (STATED, "कुकर में दो समतल कटोरी चावल डालो")
    assert shown(level, fill_answers={"katori": HEAPED}) == shown(level)
    water = (STATED, "कुकर में दो कटोरी पानी डालो")
    assert shown(water, fill_answers={"katori": HEAPED}) == shown(water)


@pytest.mark.parametrize("earlier, expected", [
    ((), FillHabit()),
    ((LEVEL,), FillHabit(last_pick=LEVEL)),
    ((LEVEL, LEVEL), FillHabit(last_pick=LEVEL)),
    ((LEVEL,) * 3, FillHabit(LEVEL, automatic=True)),
    ((HEAPED,) * 4, FillHabit(HEAPED, automatic=True)),
    ((LEVEL, LEVEL, LEVEL, HEAPED), FillHabit(last_pick=HEAPED)),
    ((HEAPED, *(LEVEL,) * 5), FillHabit(last_pick=LEVEL)),  # ever different: always a question
])
def test_automatic_after_three_matching_recipes(earlier, expected):
    assert fill_habit(CheckSettings(fill_picks=picks(*earlier)), "katori") == expected


def test_one_or_two_earlier_picks_only_pre_fill():
    (question,) = questions(RICE, fill_picks=picks(HEAPED, HEAPED))
    assert question.suggested_words == "heaped"
    assert shown(RICE, fill_picks=picks(HEAPED, HEAPED)) == (200, 930)
    assert questions(RICE, fill_picks=picks(*[HEAPED] * 3)) == []
    assert shown(RICE, fill_picks=picks(*[HEAPED] * 3)) == (240, 930)


def test_only_her_final_pick_in_each_recipe_counts():
    tapped = (FillPick("old0", "katori", HEAPED), FillPick("old0", "katori", LEVEL),
              *picks(LEVEL, LEVEL, LEVEL)[1:])
    assert fill_habit(CheckSettings(fill_picks=tapped), "katori").automatic
    same_recipe = tuple(FillPick("old0", "katori", LEVEL) for _ in range(3))
    assert not fill_habit(CheckSettings(fill_picks=same_recipe), "katori").automatic


def test_her_katori_says_nothing_about_her_spoon():
    settings = CheckSettings(fill_picks=picks(*[LEVEL] * 3))
    assert fill_habit(settings, "spoon") == FillHabit()


def test_today_wins_over_an_automatic_habit():
    settings = CheckSettings(fill_picks=picks(*[LEVEL] * 3), fill_answers={"katori": HEAPED})
    assert fill_habit(settings, "katori") == FillHabit(HEAPED)


def test_a_pick_is_level_or_heaped():
    with pytest.raises(ValueError):
        FillPick("old0", "katori", Fill.HALF)


# "Ek katori chawal matlab 200 gram", then "2 katori chawal"

def test_grams_of_one_katori_stay_wide_until_she_confirms():
    (question,) = questions(GRAMS_OF_RICE, "same_fill_as_her_size")
    assert (question.segment_id, question.blocking, question.message, question.suggested_words) == \
        ("P1S2", False,
         '"दो कटोरी": आपकी इसी कटोरी में, उतना ही भरकर जितने में 200 ग्राम आता है?', "haan")
    assert questions(GRAMS_OF_RICE) == []  # one question, not two
    assert shown(GRAMS_OF_RICE) == (140, 1040)


def test_after_her_yes_the_same_fill_is_used():
    assert shown(GRAMS_OF_RICE, same_fill_answers={"P1S2": True}) == (280, 520)
    assert questions(GRAMS_OF_RICE, "same_fill_as_her_size", same_fill_answers={"P1S2": True}) == []


def test_after_her_no_the_range_stays_wide():
    assert shown(GRAMS_OF_RICE, same_fill_answers={"P1S2": False}) == (140, 1040)
    assert questions(GRAMS_OF_RICE, "same_fill_as_her_size",
                     same_fill_answers={"P1S2": False}) == []


def test_her_fill_habit_does_not_confirm_the_gram_size():
    assert shown(GRAMS_OF_RICE, fill_picks=picks(*[LEVEL] * 3)) == (140, 1040)
