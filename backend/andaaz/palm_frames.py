"""Which frames the palm step measures, and what happens to its records (S14). Plain code, no OpenCV:
the picture work is in functions/palm/measure.py, inside the container.

| Step | Function |
| --- | --- |
| Every "katori" line, and the second she says the word | katori_moments |
| 6 to 10 frames in the 2 seconds before it (docs/palm-input.md, list 1) | KatoriMoment.times |
| 20 or more frames over the whole video, for her palm's shape (list 2) | whole_video_times |
| Of two hands in a frame, hers on the katori | pick_hand, knuckles_visible |
| One record, exactly as docs/palm-input.md says, refused if it does not fit | frame_record |
| Each clip read by palm.py, its ratio kept as utensil_links.Held | read_all |
| Held on the META item and back | held_to_saved, held_from_meta |

Only positions are measured, never a size: palm.py turns them into a range in her palms, and a range
in palms gives no grams by itself (CLAUDE.md section 5, rule 5).
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from andaaz.contracts import Line
from andaaz.frames import spread
from andaaz.palm import ClipReading, PalmRatio, Range, learn_shape, read_clip
from andaaz.palm_input import INDEX_KNUCKLE, LITTLE_KNUCKLE, Frame, frame_from_plain
from andaaz.rules import number_words as numbers
from andaaz.rules.fill_factors import BOWL, SHAPE_OF_UNIT
from andaaz.text import match_key
from andaaz.utensil_links import Held, utensil_name
from andaaz.view import RecipeView

SECONDS_BEFORE_THE_WORD = 2.0  # the measuring doc, step 1: while she holds it, before she pours
FRAMES_PER_KATORI = 8  # docs/palm-input.md: 6 to 10, and read_clip needs 3 good ones after skipping
WHOLE_VIDEO_FRAMES = 40  # docs/palm-input.md wants 20 or more with her hand; many frames show none
MOST_KATORI_LINES = 12  # keeps one run under about 140 frames; later lines are left unmeasured
EDGE_SECONDS = 1.0  # the whole-video frames keep away from the very start and end of a part

# A palm step that finds nothing new leaves these states on META (palm_status)
OK, NO_KATORI, AUDIO_ONLY, NO_RECORDING, FAILED = "ok", "no_katori", "audio_only", "no_recording", "failed"


@dataclass(frozen=True)
class KatoriMoment:
    line_number: int
    segment_id: str
    part_number: int
    said_at: float  # seconds in the part: where the utensil word starts
    times: tuple[float, ...]


def katori_moments(view: RecipeView, lines: Iterable[Line]) -> tuple[list[KatoriMoment], list[int]]:
    """Every line with one of her bowls in its amount (katori, katora, cup), in order, and the line
    numbers left out because there were too many. Only bowls: the measuring doc's grip, thumb and
    little finger on the rim, is how a bowl is held. A glass is held round its side, and a spoon is
    far smaller than her knuckles."""
    found, left_out = [], []
    for line in sorted(lines, key=lambda one: one.line_number):
        if line.replaced_by is not None or utensil_name(line) is None \
                or SHAPE_OF_UNIT.get(line.amount.unit) != BOWL:
            continue
        if len(found) >= MOST_KATORI_LINES:
            left_out.append(line.line_number)
            continue
        segment = view.segments[line.segment_id]
        said_at = _utensil_word_start(segment, line.amount.positions)
        first = max(0.0, said_at - SECONDS_BEFORE_THE_WORD)
        found.append(KatoriMoment(line.line_number, line.segment_id, segment.part_number, said_at,
                                  spread(first, said_at, FRAMES_PER_KATORI)))
    return found, left_out


def _utensil_word_start(segment, positions: Sequence[int]) -> float:
    """The start of "katori" in her amount; without one there, the first utensil word of the
    sentence; without that, the start of the sentence."""
    in_amount = segment.words_at(tuple(positions)) if positions else ()
    for words in (in_amount, segment.words):
        for word in words:
            if match_key(word.text) in numbers.UNITS:
                return word.start
    return segment.start


def whole_video_times(part_seconds: Mapping[int, float], count: int = WHOLE_VIDEO_FRAMES
                      ) -> dict[int, tuple[float, ...]]:
    """Frames spread over every part with video, by its length. A part shorter than 3 seconds gets none."""
    usable = {part: seconds for part, seconds in part_seconds.items() if seconds > 3 * EDGE_SECONDS}
    total = sum(usable.values())
    if not total:
        return {}
    return {part: spread(EDGE_SECONDS, seconds - EDGE_SECONDS, max(2, round(count * seconds / total)))
            for part, seconds in sorted(usable.items())}


def frame_name(part_number: int, seconds: float) -> str:
    """The same id the picture tools give a frame of the clips step (picture_tools.frame_id)."""
    return f"F{part_number}T{round(seconds * 1000)}"


def picture_command(ffmpeg: str, source: str, at: float) -> list[str]:
    """One frame at its original size as a PNG on stdout. Not the clips step's 480 pixel copies:
    the rim is fitted in original pixels. ffmpeg applies the phone's rotation itself, so the picture
    is upright, and the frame is never written to S3."""
    return [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-ss", f"{at:.3f}", "-i", source,
            "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"]


def frame_place(name: str) -> tuple[int, float]:
    """frame_name backwards: (part, seconds in the part). ValueError for anything else."""
    part, separator, milliseconds = name.removeprefix("F").partition("T")
    if not name.startswith("F") or not separator or not part.isdigit() or not milliseconds.isdigit():
        raise ValueError("not a frame id")
    return int(part), int(milliseconds) / 1000


# Of the hands in one frame, hers on the katori

def knuckles_visible(points: Sequence[Sequence[float]], other_hands: Iterable[Sequence[Sequence[float]]],
                     width: int, height: int) -> bool:
    """False when point 5 or 17 is outside the picture, or under her other hand. MediaPipe then makes
    the point up and does not say so. A knuckle hidden by the katori itself is not seen here (open
    issue 59): the P6 marks test it."""
    knuckles = (points[INDEX_KNUCKLE], points[LITTLE_KNUCKLE])
    if not all(0 <= x < width and 0 <= y < height for x, y in knuckles):
        return False
    return not any(_inside(knuckle, _hull(other)) for other in other_hands for knuckle in knuckles)


def pick_hand(hands: Sequence[Mapping]) -> Mapping | None:
    """docs/palm-input.md: with two hands, the one whose knuckles show. Then the one a rim was found
    beside, the one nearer its rim, and last the larger one in the picture."""
    if not hands:
        return None

    def order(hand: Mapping) -> tuple:
        points, rim = hand["points"], hand["rim"]
        palm = math.dist(points[INDEX_KNUCKLE], points[LITTLE_KNUCKLE]) or 1e-9
        knuckles = _middle(points[INDEX_KNUCKLE], points[LITTLE_KNUCKLE])
        apart = math.dist(knuckles, (rim["x"], rim["y"])) / palm if rim else math.inf
        return (not hand["knuckles_visible"], rim is None, apart, -palm)

    return min(hands, key=order)


def frame_record(name: str, width: int, height: int, seconds: float | None, sharp: bool,
                 hand: Mapping | None, focal_px: float | None = None) -> dict:
    """One frame, exactly as docs/palm-input.md says. hand: the one pick_hand chose, with its rim, or
    None. Read back through frame_from_plain, so a record that does not fit is never sent."""
    rim = hand["rim"] if hand else None
    record = {
        "name": name, "width": int(width), "height": int(height),
        "seconds": None if seconds is None else round(seconds, 3),
        "focal_px": focal_px, "sharp": bool(sharp),
        "hand": None if hand is None else {
            "points": [[round(x, 1), round(y, 1)] for x, y in hand["points"]],
            "depth_points": [[round(value, 5) for value in point] for point in hand["depth_points"]],
            "knuckles_visible": bool(hand["knuckles_visible"])},
        "rim": None if rim is None else {key: round(float(rim[key]), 1)
                                         for key in ("x", "y", "long_px", "short_px", "angle_deg")},
    }
    frame_from_plain(record)
    return record


# Reading the clips

@dataclass(frozen=True)
class Reading:
    moment: KatoriMoment
    reading: ClipReading


@dataclass(frozen=True)
class Readings:
    held: tuple[Held, ...]
    clips: tuple[Reading, ...]
    learned_shape: bool  # False: her palm never faced the phone, so nothing could be read
    frames: Mapping[str, dict] = field(default_factory=dict)  # every record, by name


def read_all(moments: Sequence[KatoriMoment], records: Mapping[str, dict]) -> Readings:
    """records: every frame measured, by name (the katori frames and the whole-video ones). Her
    palm's shape is learned from all of them; each katori is read from its own frames."""
    frames = {name: frame_from_plain(record) for name, record in records.items()}
    her = learn_shape(frames.values())
    clips, held = [], []
    for moment in moments:
        own: list[Frame] = [frames[name] for name in
                            dict.fromkeys(frame_name(moment.part_number, at) for at in moment.times)
                            if name in frames]
        reading = read_clip(own, her)
        clips.append(Reading(moment, reading))
        if reading.ratio is not None:
            held.append(Held(moment.line_number, reading.ratio))
    return Readings(tuple(held), tuple(clips), her is not None, dict(records))


def readings_to_saved(readings: Readings, left_out: Sequence[int]) -> dict:
    """The stage file: every record and why each clip gave a range or not. With it the maths can be
    run again without MediaPipe."""
    return {
        "learned_shape": readings.learned_shape,
        "left_out_lines": list(left_out),
        "clips": [{"line_number": row.moment.line_number, "segment_id": row.moment.segment_id,
                   "part_number": row.moment.part_number, "said_at": row.moment.said_at,
                   "times": list(row.moment.times), "problem": row.reading.problem,
                   "used": list(row.reading.used), "skipped": dict(row.reading.skipped),
                   "ratio": _ratio_to_saved(row.reading.ratio) if row.reading.ratio else None}
                  for row in readings.clips],
        "frames": list(readings.frames.values()),
    }


# Held on META

def held_to_saved(held: Iterable[Held]) -> list[dict]:
    """Strings, not floats: DynamoDB takes no float, and a string comes back exactly."""
    return [{"line_number": one.line_number, **_ratio_to_saved(one.ratio)} for one in held]


def _ratio_to_saved(ratio: PalmRatio) -> dict:
    return {"low": repr(ratio.palms.low), "high": repr(ratio.palms.high),
            "shape_doubt": repr(ratio.shape_doubt), "usual_grip": ratio.usual_grip}


def held_from_meta(meta: Mapping) -> tuple[Held, ...]:
    """Her utensils measured against her hand in this attempt. Readings of an earlier attempt are
    never used: its line numbers may belong to other lines now."""
    if meta.get("palm_attempt") is None or int(meta["palm_attempt"]) != int(meta.get("finish_attempt", 0)):
        return ()
    return tuple(Held(int(row["line_number"]),
                      PalmRatio(Range(float(row["low"]), float(row["high"])), float(row["shape_doubt"]),
                                bool(row["usual_grip"])))
                 for row in meta.get("palm_held", ()))


# Geometry for knuckles_visible

def _middle(one, other) -> tuple[float, float]:
    return (one[0] + other[0]) / 2, (one[1] + other[1]) / 2


def _hull(points: Sequence[Sequence[float]]) -> list[tuple[float, float]]:
    """Convex hull, counter-clockwise (monotone chain)."""
    ordered = sorted({(float(x), float(y)) for x, y in points})
    if len(ordered) < 3:
        return ordered

    def turn(o, a, b) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for point in ordered:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    for point in reversed(ordered):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def _inside(point: Sequence[float], hull: Sequence[tuple[float, float]]) -> bool:
    if len(hull) < 3:
        return False
    x, y = point
    for (x1, y1), (x2, y2) in zip(hull, (*hull[1:], hull[0]), strict=True):
        if (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1) < 0:
            return False
    return True
