"""Texture targets: her words, the optional family, and "aise"."""

import subprocess
import sys
from pathlib import Path

import pytest
from andaaz.checker import CheckSettings, check_part, check_recipe
from andaaz.texture import AISE_CHOICES, texture_for_card
from andaaz.view import RecipeView
from checker_helpers import labelled_recipe

BACKEND = Path(__file__).parents[2] / "backend"


def card(sentence, **shown):
    return texture_for_card(RecipeView(labelled_recipe(sentence)), "P1S1", **shown)


@pytest.mark.parametrize("sentence, expected", [
    ("आटा मुलायम लगना चाहिए", "मुलायम (soft)"),
    ("गाढ़ा होना चाहिए", "गाढ़ा (thick or thin)"),
    ("चमकदार दिखना चाहिए", "चमकदार"),  # no family: only her word
])
def test_the_card_shows_her_word_first(sentence, expected):
    assert card(sentence) == expected
    assert check_part(labelled_recipe(sentence)[0]).failures == ()


def test_aise_is_a_question_with_choices():
    (question,) = check_recipe(labelled_recipe("ऐसा हो जाना चाहिए")).questions
    assert (question.rule, question.blocking) == ("aise_needs_an_answer", False)
    assert question.choices == AISE_CHOICES
    assert question.suggested_words is None


def test_a_nearby_texture_word_only_pre_fills():
    (question,) = check_recipe(labelled_recipe("आटा मुलायम लगना चाहिए", "ऐसा हो जाना चाहिए")).questions
    assert question.suggested_words == "मुलायम"


def test_aise_with_a_texture_word_is_not_asked():
    assert check_recipe(labelled_recipe("ऐसा मुलायम होना चाहिए")).questions == ()


def test_her_answer_settles_aise():
    settings = CheckSettings(texture_answers={"P1S1": "soft"})
    assert check_recipe(labelled_recipe("ऐसा हो जाना चाहिए"), settings=settings).questions == ()


def test_aise_is_never_a_bare_like_this():
    aise = "ऐसा हो जाना चाहिए"
    assert card(aise) is None  # not published
    assert card(aise, answer="skip") is None
    assert card(aise, answer="soft") == "soft"
    assert card(aise, has_her_clip=True) == "like this (her clip)"


@pytest.mark.parametrize("module", [
    "state", "timeline", "vessels", "done_moment", "checker", "checker.vessels", "lines", "grams",
    "sensitive", "corrections", "view",
])
def test_each_module_can_be_imported_first(module):
    """Importing andaaz.state before andaaz.checker used to crash (found in S08)."""
    result = subprocess.run([sys.executable, "-c", f"import andaaz.{module}"], cwd=BACKEND,
                            capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr
