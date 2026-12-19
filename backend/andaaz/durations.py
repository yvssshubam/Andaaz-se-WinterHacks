"""How long something took "in her recording" (rule 11), or nothing at all.

A time is kept only when the recording ran on without a break: inside one part, or between pieces
the app itself cut from one long upload, which share one clock. Never across parts she recorded on
their own, never past a part that is missing, and never in an edited recording.
"""

from collections.abc import Iterable

from andaaz.done_moment import EXPLAINED_AFTER_S, DoneMoment
from andaaz.saved_parts import PartTimes
from andaaz.view import RecipeView


def in_her_recording(view: RecipeView, moments: Iterable[DoneMoment], times: Iterable[PartTimes],
                     missing_parts: Iterable[int] = (), edited: bool = False) -> dict[str, float]:
    """Seconds by the full id of the cue. A cue with no honest time is not in it."""
    if edited:
        return {}
    by_part = {part.part_number: part for part in times}
    missing = set(missing_parts)
    found = {}
    for moment in moments:
        seconds = moment.duration
        if seconds is None:
            seconds = _across_pieces(view, moment, by_part, missing)
        if seconds is not None:
            found[moment.cue_segment] = round(seconds, 2)
    return found


def _across_pieces(view, moment: DoneMoment, by_part: dict[int, PartTimes], missing: set[int]
                   ) -> float | None:
    if moment.done_segment is None or not moment.shown:
        return None
    first = by_part.get(view.segments[moment.start_segment].part_number)
    last = by_part.get(view.segments[moment.done_segment].part_number)
    if first is None or last is None or first == last or \
            not (first.piece_of_whole and last.piece_of_whole):
        return None
    if missing & set(range(first.part_number, last.part_number + 1)):
        return None
    seconds = (last.offset_seconds + moment.done_at) - (first.offset_seconds + moment.start)
    if seconds <= 0 or (moment.how == "confirmation" and seconds <= EXPLAINED_AFTER_S):
        return None  # she explained the cue after it was done
    return seconds
