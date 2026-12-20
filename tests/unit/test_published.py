"""S16: the published card. Her words kept, grams and scaling only where allowed, nothing invented."""

import copy

import pytest
from andaaz import frames
from andaaz.checker.card import check_card
from andaaz.draft import build_draft
from andaaz.published import Media, build_card
from andaaz.saved_parts import PartTimes, SavedRecipe
from andaaz.translate import translate_draft
from checker_helpers import part_of
from test_done_moment import CUE, MASALA, add, unlabelled

CLIP = "clips/r/her/part-01-sensitive-0000000.mp4"
STATED = unlabelled("एक कटोरी मतलब 200 एमएल")


def made(*rows, media=None, seconds=90.0, **how):
    part = part_of(*rows)
    draft = build_draft(SavedRecipe([part], [PartTimes(1, 0.0, seconds)]), **how)
    draft, _ = translate_draft(draft, None)
    card = build_card(draft, "r" * 32, "2026-12-20T00:00:00+00:00", media or Media())
    return draft, card


def measure(words):
    """ "do katori chawal daalo": the amount is words 1 and 2, the ingredient word 3."""
    return add(words, items=[{"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []}])


def line_of(card, ingredient):
    return next(row for row in card["lines"].values() if row["ingredient"]["her_words"] == ingredient)


def test_the_card_has_english_first_her_words_beside_it_and_passes_its_check():
    draft, card = made(MASALA, CUE, add("ab paani daalo", 2))
    assert check_card(draft, card) == []
    assert all(step["text"] and step["her_words"] for step in card["steps"])
    assert [n for step in card["steps"] for n in step["line_numbers"]] == sorted(
        int(number) for number in card["lines"])
    assert card["phases"][0]["step_numbers"]


def test_without_a_base_number_only_1x_and_2x_are_offered():
    _, card = made(MASALA, measure("do katori chawal daalo"))
    assert [option["factor"] for option in card["servings"]["options"]] == ["1", "2"]
    rice = next(row for row in card["lines"].values() if row["amount"]["her_words"])
    assert rice["scaled"]["2"]["english"] == "4 katori"
    assert rice["scaled"]["2"]["her_words"] == rice["amount"]["her_words"]  # her words stay


def test_with_her_base_number_the_card_scales_by_people():
    _, card = made(MASALA, measure("do katori chawal daalo"), tapped_servings=4)
    offered = {option["servings"]: option["factor"] for option in card["servings"]["options"]}
    assert offered[4] == "1" and offered[8] == "2" and offered[6] == "3/2" and max(offered) == 12
    rice = next(row for row in card["lines"].values() if row["amount"]["her_words"])
    assert rice["scaled"]["3/2"]["english"] == "3 katori"


def test_a_sensitive_pinch_has_her_clip_no_grams_and_is_never_half_a_pinch():
    media = Media(clips=({"segment_id": "P1S2", "purpose": "sensitive", "key": CLIP},))
    draft, card = made(MASALA, measure("ek chutki hing daalo"), media=media, tapped_servings=4)
    hing = line_of(card, "hing")
    assert hing["her_clip"] == CLIP and hing["sensitive"]["note"]
    assert hing["amount"]["grams"] is None
    half = hing["scaled"]["1/2"] if "1/2" in hing["scaled"] else hing["scaled"]["1/4"]
    assert half["less_than_one"] and half["english"] is None and half["note"]
    assert not any("." in (one["english"] or "") for one in hing["scaled"].values())
    assert check_card(draft, card) == []


def test_a_cue_carries_its_watch_clip_and_its_evidence_words():
    kept = "clips/r/her/part-01-visit-0000000.mp4"
    media = Media(clips=({"segment_id": "P1S3", "purpose": "visit", "key": kept},))
    draft, card = made(MASALA, CUE, unlabelled("haan tel chhod diya"), media=media)
    cue = next(cue for step in card["steps"] for cue in step["cues"])
    assert cue["her_words"] and cue["watch_clip"] == kept
    assert check_card(draft, card) == []


def test_a_loop_goes_to_the_phase_that_shows_its_moment_whatever_its_old_number():
    loop = {"phase": 7, "part_number": 1, "start": 18.0, "end": 24.0, "key": "clips/r/loop.mp4"}
    _, card = made(MASALA, add("ab paani daalo", 2), media=Media(loops=(loop,)))
    assert [phase["loop"] for phase in card["phases"] if phase["loop"]] == ["clips/r/loop.mp4"]


@pytest.mark.parametrize("plant, rule", [
    (lambda card: next(iter(card["lines"].values()))["amount"].update(her_words="teen katori"),
     "card_amount_is_hers"),
    (lambda card: next(iter(card["lines"].values()))["amount"].update(grams={"low": 100, "high": 200}),
     "card_grams_only_where_allowed"),
    (lambda card: next(iter(card["lines"].values())).update(her_words="something else"),
     "card_keeps_her_words"),
    (lambda card: card["lines"].clear(), "card_drops_nothing"),
    (lambda card: card["steps"][0].update(her_words=["new words"]), "card_keeps_her_words"),
    (lambda card: card["phases"][0].update(loop="raw/r/part-01.webm"), "card_media_is_served"),
])
def test_the_card_check_catches_a_planted_error(plant, rule):
    draft, card = made(MASALA, measure("do katori chawal daalo"))
    broken = copy.deepcopy(card)
    plant(broken)
    assert rule in {issue.rule for issue in check_card(draft, broken)}


@pytest.mark.parametrize("sentence", ["35 katori paani daalo"])
def test_an_amount_that_may_be_misheard_keeps_her_clip_and_shows_no_number(sentence):
    row = measure(sentence)
    part = part_of(MASALA, row)
    moment = next(m for m in frames.moments_in(part, 90.0) if m.segment_id == "P1S2" and m.clip)
    assert moment.why is frames.Why.UNCLEAR_AMOUNT
    media = Media(clips=({"segment_id": "P1S2", "purpose": "unclear_amount", "key": CLIP},))
    draft, card = made(MASALA, row, media=media, tapped_servings=2)
    water = next(line for line in card["lines"].values() if line["segment_id"] == "P1S2")
    assert water["her_clip"] == CLIP and "35" not in water["amount"]["her_words"]
    assert all(one["english"] is None and one["grams"] is None for one in water["scaled"].values())
    assert check_card(draft, card) == []


def test_a_scaled_gram_range_too_wide_once_rounded_is_not_shown():
    """SUI: 172 to 188 g at 1/4 is 43 to 47 g, printed "about 40 to 50 g" (1.25 > 1.22): no grams then."""
    from fractions import Fraction

    from andaaz.card import shown_fits_the_card
    from andaaz.grams import GramRange
    from andaaz.numbers import read_amounts
    from andaaz.published import _scaled

    (heard,) = read_amounts(["ek", "katori"])
    grams = GramRange(Fraction(172), Fraction(188), "her katori")
    assert _scaled(heard, "ek katori", Fraction(1, 4), grams, False)["grams"] is None
    assert _scaled(heard, "ek katori", Fraction(1, 4), grams, False)["english"] == "1/4 katori"
    assert _scaled(heard, "ek katori", Fraction(2), grams, False)["grams"]["low"] == 340
    assert not shown_fits_the_card(40, 50) and shown_fits_the_card(170, 190) and not shown_fits_the_card(0, 5)
