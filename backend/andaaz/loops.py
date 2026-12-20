"""One muted loop of 4 to 8 seconds for each cooking phase (measuring doc, "Why the review does not
disturb the loops and pictures"). The times come from her labelled moments and never change when she
answers a question: a loop is cut once. When unsure, keep more: a loop is a little longer, never
shorter, than the 4 seconds it needs to show anything.

The loop is a stretch of ONE part, because times restart in every part. It is the last seconds
before her confirmation when the phase has a confirmed done moment in that part (that is what the
pan looks like when the cue is met), and otherwise the first seconds of the phase.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from andaaz.contracts import Phase, PhaseKind, Step
from andaaz.done_moment import DoneMoment
from andaaz.frames import LOOP_MAX_SECONDS, LOOP_MIN_SECONDS
from andaaz.view import RecipeView


@dataclass(frozen=True)
class LoopPlan:
    phase_number: int
    part_number: int
    start: float  # seconds in the part
    end: float
    ends_at_done: bool


def loop_plan(phase: Phase, steps: Sequence[Step], view: RecipeView, done_moments: Sequence[DoneMoment],
              part_seconds: dict[int, float]) -> LoopPlan | None:
    """None for the ingredients phase (nothing moves) and for a phase with no usable time."""
    if phase.kind is not PhaseKind.COOKING:
        return None
    mine = [step for step in steps if step.phase == phase.phase_number]
    segments = [view.segments[full_id] for step in mine for full_id in step.segment_ids
                if full_id in view.segments]
    if not segments:
        return None
    part = segments[0].part_number
    in_part = [segment for segment in segments if segment.part_number == part]
    total = part_seconds.get(part, 0.0)
    cues = {full_id for step in mine for full_id in step.cue_segments}
    for done in done_moments:
        if done.cue_segment in cues and done.how != "end_of_video" and done.done_segment \
                and view.segments[done.done_segment].part_number == part:
            return _window(phase.phase_number, part, done.done_at - LOOP_MAX_SECONDS, done.done_at,
                           total, True, floor=min(segment.start for segment in in_part))
    first = min(segment.start for segment in in_part)
    last = max(segment.end for segment in in_part)
    length = min(LOOP_MAX_SECONDS, max(LOOP_MIN_SECONDS, last - first))
    return _window(phase.phase_number, part, first, first + length, total, False, floor=0.0)


def _window(phase_number: int, part: int, start: float, end: float, total: float,
            ends_at_done: bool, floor: float) -> LoopPlan | None:
    if total > 0:
        end = min(end, total)
    start = max(start, floor, 0.0)
    if end - start < LOOP_MIN_SECONDS:  # keep more, never less
        start = max(0.0, end - LOOP_MIN_SECONDS)
    if end - start < LOOP_MIN_SECONDS - 1e-6:
        return None  # the recording is shorter than a loop
    return LoopPlan(phase_number, part, round(start, 2), round(min(end, start + LOOP_MAX_SECONDS), 2),
                    ends_at_done)


def loop_key(recipe_id: str, phase_number: int) -> str:
    return f"clips/{recipe_id}/loops/phase-{phase_number:02d}.mp4"


def picture_key(recipe_id: str, frame_key: str) -> str:
    """Where a frame is kept: frames/ is cleared after 7 days, so the picture the card shows is copied."""
    return f"clips/{recipe_id}/pictures/{frame_key.rsplit('/', 1)[1].replace('.jpg', '')}-" \
           f"{frame_key.split('/')[2]}.jpg"
