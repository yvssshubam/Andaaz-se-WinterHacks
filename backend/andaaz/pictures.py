"""Which picture each look cue gets, and which of the five evidence levels it ends on (measuring
doc, "The agent picks the frame" and "When her video does not show it").

Rules kept here, in code:
- A frame is chosen only from frames inside the moment she confirmed (done_at, a few seconds
  before). The done moment is never moved.
- Blurry and dark frames are dropped before anything else (frames.Shot.usable).
- At most two comparison calls for a cue, each on at most MOST_IMAGES frames. All poor: "no clear
  picture", and the cue has no done frame.
- Nothing here decides whether the dish is done. The picture is hers; the words are hers.
- Every look cue ends on one of five levels, and the card names it (CARD_WORDS).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum

from andaaz.contracts import CueSense, SegmentType
from andaaz.done_moment import DoneMoment, Verdict
from andaaz.frames import Moment, Shot, Why
from andaaz.view import Issue, Level, RecipeView

SECONDS_BEFORE_DONE = 8.0  # frames come from this long before she confirms
SECONDS_AFTER_DONE = 1.0  # her sentence may run on while the pan is still in view
MOST_IMAGES = 3  # Groq accepts 3 images in one request for its picture model
MOST_COMPARISONS = 2  # per cue (the doc)
MOST_CANDIDATES = MOST_IMAGES * MOST_COMPARISONS


class Evidence(StrEnum):
    HER_CLIP = "her_clip"
    HER_FRAMES = "her_frames"
    HER_PHOTO = "her_photo"
    LIBRARY_EXAMPLE = "library_example"
    WORDS_ONLY = "words_only"


# What the card says about the picture. Level 4 is never her pan.
CARD_WORDS = {
    Evidence.HER_CLIP: "Her pan, clip with sound",
    Evidence.HER_FRAMES: "Her pan",
    Evidence.HER_PHOTO: "Her pan, added later",
    Evidence.LIBRARY_EXAMPLE: "Example, not her pan",
    Evidence.WORDS_ONLY: "No picture",
}

# Photographed by the builder or family, or licensed (P8). Empty until those photos exist: nothing
# is ever copied from the web, so there is no example to offer yet.
LIBRARY_EXAMPLES: frozenset[str] = frozenset()


class PictureError(ValueError):
    """A picture that does not follow the rules. The message holds ids only, never her words."""


@dataclass(frozen=True)
class Choice:
    """The answer of a chooser: the position of the clearest frame (0-based), or None for "none is
    clear", with a one-line reason."""

    position: int | None
    reason: str


Chooser = Callable[[str, Sequence[Shot]], Choice]  # (her cue words, the frames) -> choice


@dataclass(frozen=True)
class CuePicture:
    """What one look cue shows. All keys are S3 keys of the kept copies (clips/)."""

    cue_segment: str  # full id
    evidence: Evidence
    start_frame: str | None = None
    visit_frames: tuple[str, ...] = ()  # the "not yet" pictures, in order
    done_frame: str | None = None
    done_time: float | None = None  # seconds in the part of the done frame
    done_part: int | None = None
    clip: str | None = None  # her clip with sound, from the confirmation
    photo: str | None = None  # her later photo (review)
    example: str | None = None  # an id in LIBRARY_EXAMPLES
    chosen_by: str | None = None  # "code" or "model"; "her" after she swaps the frame
    reason: str | None = None  # one line: why this frame
    looked_at: int = 0  # comparison calls spent on it

    @property
    def card_words(self) -> str:
        return CARD_WORDS[self.evidence]


def evidence_of(picture: CuePicture) -> Evidence:
    """The highest level her material reaches. A clip she made beats frames, frames beat a later
    photo, and with none of her own there is an example only if one was shot, else words."""
    if picture.clip:
        return Evidence.HER_CLIP
    if picture.done_frame:
        return Evidence.HER_FRAMES
    if picture.photo:
        return Evidence.HER_PHOTO
    if picture.example in LIBRARY_EXAMPLES:
        return Evidence.LIBRARY_EXAMPLE
    return Evidence.WORDS_ONLY


def window_for(done: DoneMoment) -> tuple[float, float]:
    return max(0.0, done.done_at - SECONDS_BEFORE_DONE), done.done_at + SECONDS_AFTER_DONE


def candidates_for(done: DoneMoment, shots: Sequence[Shot]) -> list[Shot]:
    """Usable frames of the confirmed moment, nearest the confirmation first, at most six."""
    first, last = window_for(done)
    inside = [shot for shot in shots if first <= shot.time <= last and shot.usable]
    inside.sort(key=lambda shot: abs(shot.time - done.done_at))
    return inside[:MOST_CANDIDATES]


def choose_by_code(_cue_words: str, shots: Sequence[Shot]) -> Choice:
    """Without a model: the sharpest of the frames nearest the confirmation. Nobody looked at it,
    and the reason says so. She can swap it on review."""
    if not shots:
        return Choice(None, "no usable frame")
    best = max(range(len(shots)), key=lambda at: shots[at].sharpness)
    return Choice(best, "sharpest frame at the moment she confirmed; not looked at by a model")


def pick_done_frame(done: DoneMoment, cue_words: str, shots: Sequence[Shot],
                    chooser: Chooser | None = None) -> tuple[Shot | None, Choice, int]:
    """(the frame, why, comparison calls used). With a model chooser, frames go in groups of three,
    nearest the confirmation first; the first group with a clear winner decides, and a second call
    is made only when the first found none. A chooser that fails counts as "none is clear"."""
    if done.how == "end_of_video":
        return None, Choice(None, "not shown being completed"), 0
    found = candidates_for(done, shots)
    if chooser is None:
        choice = choose_by_code(cue_words, found)
        return (found[choice.position] if choice.position is not None else None), choice, 0
    calls = 0
    for first in range(0, len(found), MOST_IMAGES):
        group = found[first:first + MOST_IMAGES]
        if calls >= MOST_COMPARISONS:
            break
        calls += 1
        try:
            choice = chooser(cue_words, group)
        except Exception:  # noqa: BLE001 - a failed look is "no clear picture", never a failed recipe
            choice = Choice(None, "the model could not be asked")
        if choice.position is not None and 0 <= choice.position < len(group):
            return group[choice.position], choice, calls
    return None, Choice(None, "no clear picture"), calls


def nearest(shots: Sequence[Shot], time: float, within: float = 3.0) -> Shot | None:
    usable = [shot for shot in shots if shot.usable and abs(shot.time - time) <= within]
    return min(usable, key=lambda shot: abs(shot.time - time)) if usable else None


def strip_of(view: RecipeView, done: DoneMoment, shots_by_part: dict[int, list[Shot]]
             ) -> tuple[Shot | None, list[Shot]]:
    """The start frame (when she says the cue) and one frame for each "not yet" visit."""
    cue = view.segments[done.cue_segment]
    start = nearest(shots_by_part.get(cue.part_number, ()), cue.start)
    visits = []
    for visit in done.visits:
        if visit.verdict != Verdict.NOT_YET:
            continue
        segment = view.segments[visit.segment_id]
        shot = nearest(shots_by_part.get(segment.part_number, ()), segment.end, 2.0)
        if shot is not None:
            visits.append(shot)
    return start, visits


def is_look_cue(view: RecipeView, full_id: str) -> bool:
    label = view.trusted.get(full_id)
    return bool(label and label.type is SegmentType.DONE_WHEN_CUE and label.cue_sense is CueSense.LOOK)


@dataclass
class Shelf:
    """What the clips step cut, for the picking step: frames by part, her clips by moment."""

    shots: dict[int, list[Shot]] = field(default_factory=dict)
    clips: dict[str, str] = field(default_factory=dict)  # "P1S12" or "P1END" -> clip key (done, end)
    aise_clips: dict[str, str] = field(default_factory=dict)  # full id -> clip key
    amount_clips: dict[str, str] = field(default_factory=dict)  # full id -> her clip at a sensitive or unclear amount
    moments: list[Moment] = field(default_factory=list)


def pick_pictures(view: RecipeView, done_moments: Sequence[DoneMoment], shelf: Shelf,
                  chooser: Chooser | None = None, keep: Callable[[str], str] = lambda key: key
                  ) -> list[CuePicture]:
    """One CuePicture per look cue. keep copies a frame or clip to a kept place and returns its new
    key: frames/ is cleared after 7 days, so what the card shows is copied first."""
    pictures = []
    for done in done_moments:
        if not is_look_cue(view, done.cue_segment):
            continue
        words = view.segments[done.cue_segment].text
        found, choice, calls = pick_done_frame(done, words, _all_shots(shelf), chooser)
        if found is not None and not _in_part(shelf, found, view, done):
            found = None  # never from another part's clock
        start, visits = strip_of(view, done, shelf.shots)
        clip = shelf.clips.get(done.done_segment) if done.how == "confirmation" and done.done_segment else None
        picture = CuePicture(
            done.cue_segment, Evidence.WORDS_ONLY,
            start_frame=keep(start.key) if start and found else None,
            visit_frames=tuple(keep(shot.key) for shot in visits) if found else (),
            done_frame=keep(found.key) if found else None,
            done_time=found.time if found else None,
            done_part=_part_of_done(view, done) if found else None,
            clip=keep(clip) if clip else None,
            chosen_by=("model" if chooser else "code") if found else None,
            reason=choice.reason, looked_at=calls)
        pictures.append(_with_evidence(picture))
    return pictures


def _all_shots(shelf: Shelf) -> list[Shot]:
    return [shot for shots in shelf.shots.values() for shot in shots]


def _part_of_done(view: RecipeView, done: DoneMoment) -> int:
    return view.segments[done.done_segment or done.cue_segment].part_number


def _in_part(shelf: Shelf, shot: Shot, view: RecipeView, done: DoneMoment) -> bool:
    return shot in shelf.shots.get(_part_of_done(view, done), ())


def _with_evidence(picture: CuePicture) -> CuePicture:
    return replace(picture, evidence=evidence_of(picture))


def aise_pictures(view: RecipeView, shelf: Shelf, chooser: Chooser | None = None,
                  keep: Callable[[str], str] = lambda key: key) -> dict[str, CuePicture]:
    """The frame and her clip from the moment she says "aise". All poor: no clear picture, and the
    clip is not kept either, so the question stays (the checker reads her_clips)."""
    found = {}
    for moment in shelf.moments:
        clip = shelf.aise_clips.get(moment.segment_id)
        if moment.why is not Why.AISE or clip is None:
            continue
        part = view.segments[moment.segment_id].part_number
        usable = [shot for shot in shelf.shots.get(part, ())
                  if shot.usable and moment.frame_times[0] - 0.01 <= shot.time <= moment.frame_times[-1] + 0.01]
        words = view.segments[moment.segment_id].text
        choice = choose_by_code(words, usable) if chooser is None else _ask(chooser, words, usable[:MOST_IMAGES])
        if choice.position is None:
            continue
        frame = usable[choice.position]
        found[moment.segment_id] = _with_evidence(CuePicture(
            moment.segment_id, Evidence.WORDS_ONLY, done_frame=keep(frame.key), done_time=frame.time,
            done_part=part, clip=keep(clip), chosen_by="model" if chooser else "code",
            reason=choice.reason, looked_at=1 if chooser else 0))
    return found


def _ask(chooser: Chooser, words: str, group: Sequence[Shot]) -> Choice:
    try:
        choice = chooser(words, group)
    except Exception:  # noqa: BLE001
        return Choice(None, "the model could not be asked")
    return choice if choice.position is not None and 0 <= choice.position < len(group) else Choice(None, choice.reason)


# ---- the checker rule ----

def check_pictures(view: RecipeView, done_moments: Sequence[DoneMoment],
                   pictures: Sequence[CuePicture]) -> list[Issue]:
    """Every look cue ends on one of the five levels, and each level is backed by what it names.
    A cue with no record ends on "words only", which is honest and allowed. A failure here stops the
    pictures from being saved."""
    issues: list[Issue] = []
    by_cue = {picture.cue_segment: picture for picture in pictures}
    cues = {done.cue_segment: done for done in done_moments if is_look_cue(view, done.cue_segment)}
    for extra in set(by_cue) - set(cues) - {segment for segment in by_cue if segment in view.segments
                                              and _is_aise(view, segment)}:
        issues.append(_failed("picture_for_a_real_cue", extra, "this picture belongs to no look cue"))
    for cue, picture in by_cue.items():
        if picture.evidence is not evidence_of(picture):
            issues.append(_failed("picture_level_fits", cue, "the level is not what the pictures back"))
        if picture.example is not None and picture.example not in LIBRARY_EXAMPLES:
            issues.append(_failed("picture_example_exists", cue, "no such example"))
        done = cues.get(cue)
        if picture.done_frame and done is not None:
            issues += _frame_in_her_moment(picture, done, view)
        if picture.done_frame and not picture.reason:
            issues.append(_failed("picture_has_a_reason", cue, "a chosen frame keeps its one-line reason"))
        if picture.looked_at > MOST_COMPARISONS:
            issues.append(_failed("picture_two_looks_at_most", cue, "more than two comparison calls"))
    return issues


def _is_aise(view: RecipeView, segment: str) -> bool:
    label = view.trusted.get(segment)
    return bool(label and label.type is SegmentType.TEXTURE_TARGET)


def _frame_in_her_moment(picture: CuePicture, done: DoneMoment, view: RecipeView) -> list[Issue]:
    cue = picture.cue_segment
    if done.how == "end_of_video":
        return [_failed("picture_inside_her_moment", cue, "she never confirmed it, so no done frame")]
    if picture.done_part != _part_of_done(view, done) or picture.done_time is None:
        return [_failed("picture_inside_her_moment", cue, "the frame is from another part")]
    first, last = window_for(done)
    if not first - 0.01 <= picture.done_time <= last + 0.01:
        return [_failed("picture_inside_her_moment", cue, "the frame is outside the confirmed moment")]
    return []


def _failed(rule: str, segment: str, message: str) -> Issue:
    return Issue(rule, Level.FAILED, message, segment)


# ---- saved by the clips step, read by the picking step ----

def part_to_saved(part_number: int, seconds: float, shots: Sequence[Shot], moments: Sequence[Moment],
                  clips: dict[str, str], aise_clips: dict[str, str],
                  amount_clips: dict[str, str] | None = None) -> dict:
    return {
        "part_number": part_number, "seconds": seconds,
        "shots": [{"time": s.time, "key": s.key, "brightness": s.brightness, "sharpness": s.sharpness}
                  for s in shots],
        "moments": [{"segment_id": m.segment_id, "why": m.why.value, "verdict": m.verdict,
                     "start": m.start, "end": m.end, "frame_times": list(m.frame_times),
                     "clip": list(m.clip) if m.clip else None} for m in moments],
        "clips": clips, "aise_clips": aise_clips, "amount_clips": amount_clips or {},
    }


def shelf_from_saved(saved_parts: Sequence[dict]) -> Shelf:
    shelf = Shelf()
    for saved in saved_parts:
        shelf.shots[saved["part_number"]] = [Shot(**row) for row in saved["shots"]]
        shelf.clips.update(saved["clips"])
        shelf.aise_clips.update(saved["aise_clips"])
        shelf.amount_clips.update(saved.get("amount_clips") or {})
        shelf.moments += [Moment(row["segment_id"], Why(row["why"]), row["verdict"], row["start"],
                                 row["end"], tuple(row["frame_times"]),
                                 tuple(row["clip"]) if row["clip"] else None)
                          for row in saved["moments"]]
    return shelf


def picture_to_saved(picture: CuePicture) -> dict:
    return {name: (value.value if isinstance(value, Evidence) else
                   list(value) if isinstance(value, tuple) else value)
            for name, value in picture.__dict__.items()}


def picture_from_saved(row: dict) -> CuePicture:
    return CuePicture(**{**row, "evidence": Evidence(row["evidence"]),
                         "visit_frames": tuple(row.get("visit_frames", ()))})


# ---- what the published recipe carries ----

def for_publishing(view: RecipeView, done_moments: Sequence[DoneMoment], saved: dict | None) -> dict:
    """Every look cue with its evidence level and the words the card shows for it (CARD_WORDS), from
    the PICTURES item the pictures step saved. A picture that fails the checker is dropped, and its
    cue shows "No picture": nothing unchecked is published. A cue with no record is "No picture"."""
    saved = saved or {}
    rows = [picture_from_saved(row) for row in saved.get("cues", [])]
    problems = check_pictures(view, done_moments, rows)
    bad = {issue.segment_id for issue in problems}
    by_cue = {row.cue_segment: row for row in rows if row.cue_segment not in bad}
    cues = []
    for done in done_moments:
        if not is_look_cue(view, done.cue_segment):
            continue
        picture = by_cue.get(done.cue_segment, CuePicture(done.cue_segment, Evidence.WORDS_ONLY))
        cues.append({**picture_to_saved(picture), "card_words": picture.card_words,
                     "her_words": view.segments[done.cue_segment].text})
    aise = {full_id: {**row, "card_words": picture_from_saved(row).card_words}
            for full_id, row in (saved.get("aise") or {}).items() if full_id in view.segments}
    return {"cues": cues, "aise": aise, "dropped": sorted(issue.rule for issue in problems)}
