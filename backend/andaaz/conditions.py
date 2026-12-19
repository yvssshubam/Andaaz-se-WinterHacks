"""A condition that a pause cut off from the add it belongs to (live run 1, 2026-12-19).

"अगर दाल बहुत गाढ़ी लगे / तो 1/2 ग्लास गरम पानी और डाल दीजिए" is two segments, and the second one
alone reads as water that always goes in. The line keeps her condition beside it, in her own
words. A condition inside one segment is read by the labeller (its "optional" flag).
"""

from itertools import pairwise

from andaaz.contracts import SegmentType, VesselEvent
from andaaz.rules import labeller_words as words
from andaaz.text import match_key
from andaaz.view import RecipeView

# "Agar" is not always said. These end a condition too: "gaadha lage / to", "pasand ho / to".
# Not "hai": "pyaaz pak gaya hai / to tamatar daalo" tells the time, and is no condition.
ENDS_A_CONDITION = words.CONDITION_VERBS - frozenset(map(match_key, ("है", "हैं", "hai", "hain")))


def condition_before(view: RecipeView, full_id: str) -> str | None:
    """Her condition from the segment just before this add, or None."""
    label = view.trusted.get(full_id)
    if label is None or label.vessel_event is not VesselEvent.ADD or \
            label.type is SegmentType.CORRECTION or \
            view.keys(full_id)[0] not in words.TOH:
        return None
    segment = view.segments[full_id]
    before = next((other for other in view.segments.values()
                   if other.part_number == segment.part_number
                   and other.number == segment.number - 1), None)
    if before is None or not _is_condition(view.keys(before.full_id)):
        return None
    return before.text


def _is_condition(keys: list[str]) -> bool:
    if set(keys) & (words.JAB | words.TOH):  # "jab ghee garam ho jaaye" is a time
        return False
    judged = any(key in words.TASTE_JUDGEMENTS and after in words.SEEMS
                 for key, after in pairwise(keys))
    return bool(set(keys) & words.IF) or judged or keys[-1] in ENDS_A_CONDITION
