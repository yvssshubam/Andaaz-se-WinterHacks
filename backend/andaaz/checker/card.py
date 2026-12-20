"""The published card, checked against the draft it was made from, just before it is saved.

The file is public and is all the learner sees, so it is proved on its own: her words are exact,
amounts are hers, grams stand only where the card may show them (CLAUDE.md section 5, rules 6 and 7),
and every picture and clip is a kept, served file.
"""

from andaaz.card import fits_the_card, shown_fits_the_card
from andaaz.checker.view import Issue, Level
from andaaz.contracts import UnitKind
from andaaz.draft import Draft
from andaaz.lines import amount_for_card, lines_for_card
from andaaz.pictures import CARD_WORDS, Evidence

SERVED = ("clips/", "utensils/")  # CloudFront serves these (and out/). raw/ and frames/ are private
NEVER_IN_GRAMS = frozenset({UnitKind.PINCH, UnitKind.HANDFUL, UnitKind.DROP, UnitKind.COUNT})


def check_card(draft: Draft, card: dict) -> list[Issue]:
    view = draft.view
    hers = {line.line_number: line for line in lines_for_card(draft.lines) if line.ingredient}
    issues: list[Issue] = []

    def failed(rule: str, segment: str | None, message: str) -> None:
        issues.append(Issue(rule, Level.FAILED, message, segment))

    for key, row in card["lines"].items():
        line = hers.get(int(key))
        if line is None:
            failed("card_line_is_hers", row.get("segment_id"), "a line the card may not show")
            continue
        if row["her_words"] != view.segments[line.segment_id].text or \
                row["ingredient"]["her_words"] != line.ingredient:
            failed("card_keeps_her_words", line.segment_id, "her words were changed")
        if row["amount"]["her_words"] != amount_for_card(line):
            failed("card_amount_is_hers", line.segment_id, "an amount that is not the one to show")
        grams = draft.grams.get(line.line_number)
        allowed = grams is not None and fits_the_card(grams) and \
            (line.amount is None or line.amount.unit_kind not in NEVER_IN_GRAMS)
        shown = [row["amount"]["grams"], *(one["grams"] for one in row["scaled"].values())]
        if any(one is not None and (not allowed or not one["low"] < one["high"]
                                    or not shown_fits_the_card(one["low"], one["high"])) for one in shown):
            failed("card_grams_only_where_allowed", line.segment_id, "grams the card may not show")

    for number, line in hers.items():
        in_a_step = any(number in step.line_numbers for step in draft.plan.steps)
        if in_a_step and str(number) not in card["lines"]:
            failed("card_drops_nothing", line.segment_id, "a line of a step is not on the card")

    for step in card["steps"]:
        if step["her_words"] != [view.segments[full_id].text for full_id in step["segment_ids"]]:
            failed("card_keeps_her_words", step["segment_ids"][0], "her sentences were changed")
        if not step["text"]:
            failed("card_step_has_english", step["segment_ids"][0], "a step with no text")
        if any(str(number) not in card["lines"] for number in step["line_numbers"]):
            failed("card_line_is_hers", step["segment_ids"][0], "a step names a line that is not there")
        for cue in step["cues"]:
            if cue["evidence"] is not None and cue["card_words"] != CARD_WORDS[Evidence(cue["evidence"])]:
                failed("card_says_the_evidence", cue["segment_id"], "the picture's level is worded wrongly")

    for key in _media(card):
        if not key.startswith(SERVED):
            failed("card_media_is_served", None, "a file the learner cannot open")
    return issues


def _media(card: dict):
    yield from (phase["loop"] for phase in card["phases"] if phase["loop"])
    for row in card["lines"].values():
        if row["her_clip"]:
            yield row["her_clip"]
        if row["utensil"] and row["utensil"]["photo"]:
            yield row["utensil"]["photo"]
    for step in card["steps"]:
        for cue in step["cues"]:
            yield from (cue[name] for name in ("start_frame", "done_frame", "watch_clip") if cue[name])
            yield from cue["visit_frames"]
