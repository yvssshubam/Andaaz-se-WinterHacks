"""Cook's tips: the questions a viewer would ask under the video (measuring doc, "Review prompts").

Two fixed kinds, found by code. The agent may only choose among them; it cannot make up a kind:
- a "tak" cue with no time in it ("sunehra hone tak"): how long does it usually take?
- "swaad anusaar", and no amount for it anywhere: how much do you usually add?

Her answer is shown as her own tip, beside what the recording showed. It is never turned into a time
or an amount.
"""

from collections.abc import Collection, Iterable

from andaaz.contracts import ReadingStatus, SegmentType, UnitKind, VesselEvent
from andaaz.rules import labeller_words as words
from andaaz.text import match_key
from andaaz.view import Issue, Level, RecipeView

HOW_LONG, HOW_MUCH = "tip_how_long", "tip_how_much"
SAYS_WHEN = frozenset({UnitKind.TIME, UnitKind.EVENT})  # "das minute tak", "teen seeti tak"
TO_TASTE = words.TASTE_NOUNS | {match_key("taste")}


def candidates(view: RecipeView, asked_about: Collection[str] = ()) -> Iterable[Issue]:
    """In recipe order. asked_about: lines that already have a question, so she is not asked twice."""
    with_amounts = {view.ingredient(full_id, item.ingredient_words)
                    for full_id, _, label in view.labelled() for item in label.items if item.amount_words}
    seen = {name for name in with_amounts if name}
    for full_id, segment, label in view.labelled():
        if full_id in asked_about:
            continue
        keys = set(view.keys(full_id))
        if label.type is SegmentType.DONE_WHEN_CUE and keys & words.TAK and not _says_when(view, full_id):
            yield view.issue("tip_how_long", Level.QUESTION, full_id, "a cue with no time",
                             words={"her_words": segment.text})
        if not keys & TO_TASTE or label.vessel_event is not VesselEvent.ADD:
            continue
        for item in label.items:
            name = view.ingredient(full_id, item.ingredient_words)
            if name and name not in seen:
                seen.add(name)
                her_word = view.said(full_id, item.ingredient_words)
                yield view.issue("tip_how_much", Level.QUESTION, full_id, "to taste, no amount",
                                 words={"thing": her_word}, about=her_word)


def _says_when(view: RecipeView, full_id: str) -> bool:
    return any(reading.status is ReadingStatus.PARSED and reading.unit_kind in SAYS_WHEN
               for reading in view.readings(full_id))
