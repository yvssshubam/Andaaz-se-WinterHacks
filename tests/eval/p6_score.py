"""Scores the P6 photos: how wrong is MediaPipe really, next to the allowances in palm.py?

No photo is read here: p6_photos.py finds the hand and lets the user mark three pen dots and the
rim. What is true comes only from a ruler (the rim's width in the file name, the three distances
between the dots) and those marks, never from MediaPipe and never from a typical hand.

| Allowance | MediaPipe says | The ruler and the marks say |
| --- | --- | --- |
| POINTS_ERROR | knuckle to knuckle in the picture | dot to dot, less the part that is the same in every photo |
| SHAPE_ERROR | length over width of a flat palm | the same from the dots, less the part that is always the same |
| DEPTH_ERROR | how far the hand is turned and tipped | the only way three dots that far apart look like that |
| GRIP_ERROR | how much nearer than the rim her knuckles are | the distance of the rim less that of the dots |
| NO_GRIP_ERROR | nothing: the code says 0 | the same |

A pen dot is on the skin and MediaPipe's point is inside the joint. That difference stays, and cancels
in the app, which only compares her katoris with each other. So it is taken out here as well.
"""

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from statistics import median

from andaaz import palm
from andaaz.palm import Range, learn_shape, read_clip, width_from_known
from andaaz.palm_geometry import (
    cross,
    dot,
    lean_of,
    palm_corners,
    rim_looks,
    shape_as_seen,
)
from andaaz.palm_input import INDEX_KNUCKLE, LITTLE_KNUCKLE, WRIST, Frame, Hand
from andaaz.palm_match import KnownKatori, Matched, match

NAME = re.compile(r"(?P<katori>[a-z]+)_(?P<mm>\d{2,3})mm_(?P<pose>grip|turned|tipped|resting)"
                  r"_(?P<set>[a-z0-9]+)_(?P<number>\d+)\.(jpe?g|png)")
OPEN_HAND = re.compile(r"hand_open_(?P<set>[a-z0-9]+)_(?P<number>\d+)\.(jpe?g|png)")
POSSIBLE_MM = (40, 400)  # only to catch a slip, such as cm for mm
RULER_OFF = 0.1  # cm, each way
MARK_OFF = 0.005  # of a palm width, each way, for each mark
FEWEST_PHOTOS = 5  # before "the same in every photo" means anything
WITHIN, OVER, UNCLEAR = "within", "OVER", "not clear"


class WrongName(ValueError):
    """The file name does not follow docs/p6-checklist.md."""


@dataclass(frozen=True)
class Named:
    katori: str | None  # None: the open hand, no katori
    width_cm: float | None
    pose: str
    set_name: str


@dataclass(frozen=True)
class Ruler:
    """Between the three pen dots, in cm."""

    index_little: float
    index_wrist: float
    little_wrist: float


@dataclass(frozen=True)
class Photo:
    name: str
    named: Named
    frame: Frame  # the hand as MediaPipe found it, the rim as marked. No focal length, as in a video
    dots: tuple | None  # index, little, wrist, as marked. None when one does not show
    file_focal: float | None = None  # from the file, used for what is true only


@dataclass(frozen=True)
class Truth:
    width: float  # dot to dot in the picture, in pixels
    shape: float  # length over width, as it looks
    turned: float
    tipped: float
    to_rim: float | None  # how much nearer than the rim her knuckles are, in palm widths


@dataclass(frozen=True)
class Found:
    """One error of MediaPipe in one photo."""

    allowance: str
    photo: Photo
    error: float
    doubt: float  # how far off the truth itself may be: ruler and marks
    way: str = ""  # turned or tipped

    @property
    def state(self) -> str:
        limit = getattr(palm, self.allowance)
        if self.error - self.doubt > limit:
            return OVER
        return WITHIN if self.error + self.doubt <= limit else UNCLEAR


@dataclass(frozen=True)
class Scored:
    photos: tuple[Photo, ...]
    readings: Mapping[tuple[str, str, str], palm.ClipReading]  # by katori, pose and set
    skipped: Mapping[str, str]  # photo -> why the app would not use it
    always: float | None  # MediaPipe's palm over the dots', the part that never changes
    found: tuple[Found, ...]  # in photos the app uses
    of_all: tuple[Found, ...]  # with the skipped ones
    alone: Mapping[str, float]  # photo -> how far off the katori would be from this photo alone
    truths: Mapping[str, Truth]


def read_name(name: str) -> Named:
    hand = OPEN_HAND.fullmatch(name.lower())
    if hand:
        return Named(None, None, "open", hand["set"])
    found = NAME.fullmatch(name.lower())
    if not found:
        raise WrongName(f"{name}: not like badi_126mm_grip_a_1.jpg or hand_open_a_1.jpg")
    if not POSSIBLE_MM[0] <= int(found["mm"]) <= POSSIBLE_MM[1]:
        raise WrongName(f"{name}: {found['mm']} mm is not a katori's rim. The name needs mm, not cm")
    return Named(found["katori"], int(found["mm"]) / 10, found["pose"], found["set"])


def check_names(names: Sequence[str]) -> None:
    """One katori has one width. All problems at once, so the user fixes them in one go."""
    problems, widths = [], {}
    for name in names:
        try:
            named = read_name(name)
        except WrongName as problem:
            problems.append(str(problem))
            continue
        if named.katori and widths.setdefault(named.katori, named.width_cm) != named.width_cm:
            problems.append(f"{name}: {named.katori} has another width in another file name")
    if problems:
        raise WrongName("\n".join(problems))


# What is true

def truth_of(photo: Photo, ruler: Ruler) -> Truth:
    return _truth(photo, ruler, _focal(photo), photo.dots, photo.named.width_cm)


def doubts_of(photo: Photo, ruler: Ruler) -> Truth:
    """How far each of them may be off: every measurement wrong in turn, met as the root of squares."""
    focal, dots, rim_cm = _focal(photo), photo.dots, photo.named.width_cm
    usual, both = _truth(photo, ruler, focal, dots, rim_cm), (-RULER_OFF, RULER_OFF)
    pairs = [[_truth(photo, replace(ruler, **{side: getattr(ruler, side) + off}), focal, dots, rim_cm)
              for off in both] for side in ("index_little", "index_wrist", "little_wrist")]
    size = MARK_OFF * math.dist(*dots[:2])
    for at in range(3):
        for x, y in ((size, 0), (0, size)):
            moved = [(*dots[:at], (dots[at][0] + sign * x, dots[at][1] + sign * y), *dots[at + 1:])
                     for sign in (-1, 1)]
            pairs.append([_truth(photo, ruler, focal, one, rim_cm) for one in moved])
    ends = palm._focals(replace(photo.frame, focal_px=photo.file_focal))
    pairs.append([_truth(photo, ruler, one, dots, rim_cm) for one in ends])
    if rim_cm:
        pairs.append([_truth(photo, ruler, focal, dots, rim_cm + off) for off in both])

    def doubt(what: str) -> float:
        return math.hypot(*(max(abs(getattr(one, what) - getattr(usual, what)) for one in pair)
                            for pair in pairs))

    return Truth(doubt("width"), doubt("shape"), doubt("turned"), doubt("tipped"),
                 None if usual.to_rim is None else doubt("to_rim"))


def _truth(photo: Photo, ruler: Ruler, focal: float, dots, rim_cm: float | None) -> Truth:
    frame = photo.frame
    places = _where(frame, dots, ruler, focal)
    lean, to_rim = lean_of(_as_hand(places)), None
    if frame.rim and rim_cm:
        nearer = math.hypot(*_middle(places[0], places[1]))
        to_rim = (rim_cm / rim_looks(frame, frame.rim, focal) - nearer) / ruler.index_little
    points = list(frame.hand.points)
    points[INDEX_KNUCKLE], points[LITTLE_KNUCKLE], points[WRIST] = dots
    marked = replace(frame.hand, points=tuple(points))
    return Truth(math.dist(dots[0], dots[1]), shape_as_seen(palm_corners(frame, marked, focal)).length,
                 lean.turned, lean.tipped, to_rim)


def _where(frame: Frame, dots, ruler: Ruler, focal: float) -> tuple:
    """Where the three dots are, in cm from the phone, seen along the line to the hand. Three
    distances and three directions leave at most four ways, mostly two that mirror each other: leaning
    to the phone or away from it. They lean about equally far, so the one like MediaPipe's is taken."""
    rays = [_unit(((x - frame.width / 2) / focal, (y - frame.height / 2) / focal, 1.0)) for x, y in dots]
    ahead = _unit(tuple(sum(ray[axis] for ray in rays) for axis in range(3)))
    right = _unit(tuple(value - ahead[0] * part
                        for value, part in zip((1.0, 0.0, 0.0), ahead, strict=True)))
    down = cross(ahead, right)
    rays = [(dot(ray, right), dot(ray, down), dot(ray, ahead)) for ray in rays]
    ways = [tuple(tuple(far * part for part in ray) for far, ray in zip(distances, rays, strict=True))
            for distances in _distances(rays, ruler)]
    says = lean_of(frame.hand)

    def unlike(places) -> float:
        its = lean_of(_as_hand(places))
        return math.hypot(its.knuckles - says.knuckles, its.along - says.along)

    return min(ways, key=unlike)


def _distances(rays, ruler: Ruler) -> list[tuple[float, float, float]]:
    """From the phone to each dot. The first distance is tried in small steps, the other two follow
    from the ruler, and the third side of the triangle says which steps are right."""
    cos_little, cos_wrist, cos_far = dot(rays[0], rays[1]), dot(rays[0], rays[2]), dot(rays[1], rays[2])
    furthest = min(ruler.index_little / math.sqrt(1 - cos_little**2),
                   ruler.index_wrist / math.sqrt(1 - cos_wrist**2))

    def at(step: float, sides) -> tuple[float, tuple[float, float, float]]:
        first = furthest * (1 - 0.7 * step**2)
        little, wrist = (first * cos + side * math.sqrt(max(0.0, length**2 - first**2 * (1 - cos**2)))
                         for cos, side, length in ((cos_little, sides[0], ruler.index_little),
                                                   (cos_wrist, sides[1], ruler.index_wrist)))
        wrong = little**2 + wrist**2 - 2 * little * wrist * cos_far - ruler.little_wrist**2
        return wrong, (first, little, wrist)

    found, nearest = [], (math.inf, (0.0, 0.0, 0.0))
    steps = [step / 300 for step in range(301)]
    for sides in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        tried = [at(step, sides) for step in steps]
        nearest = min(nearest, *((abs(wrong), way) for wrong, way in tried if min(way) > 0))
        for low, high, a, b in zip(steps[:-1], steps[1:], tried[:-1], tried[1:], strict=True):
            if a[0] * b[0] > 0:
                continue
            for _ in range(40):
                half = (low + high) / 2
                low, high = (half, high) if at(half, sides)[0] * a[0] > 0 else (low, half)
            way = at((low + high) / 2, sides)[1]
            if min(way) > 0:
                found.append(way)
    return found or [nearest[1]]  # a flat hand a hair too big for the ruler: the nearest way


# What MediaPipe gets wrong

def score(photos: Sequence[Photo], ruler: Ruler) -> Scored:
    her = learn_shape([photo.frame for photo in photos])
    sets: dict[tuple[str, str, str], list[Frame]] = {}
    for photo in photos:
        if photo.named.katori:
            key = (photo.named.katori, photo.named.pose, photo.named.set_name)
            sets.setdefault(key, []).append(photo.frame)
    readings = {key: read_clip(frames, her) for key, frames in sets.items()}
    skipped = {photo.name: why for photo in photos if photo.named.katori and her
               for why in [palm._why_not(photo.frame, her.shapes[0])] if why}
    usable = [photo for photo in photos if photo.dots and photo.frame.hand]
    truths = {photo.name: truth_of(photo, ruler) for photo in usable}
    flat = {photo.name for photo in usable if _leans(photo) <= palm.FLAT}
    always = _always([_palm_px(photo) / truths[photo.name].width for photo in usable])
    always_shape = _always([_shape(photo) / truths[photo.name].shape for photo in usable
                            if photo.name in flat])
    everything = [one for photo in usable for one in
                  _errors(photo, truths[photo.name], doubts_of(photo, ruler), always,
                          always_shape if photo.name in flat else None)]
    alone = {photo.name: off for photo in usable if her and always
             for off in [_off_alone(photo, her, ruler.index_little * always)] if off is not None}
    return Scored(tuple(photos), readings, skipped, always,
                  tuple(one for one in everything if one.photo.name not in skipped), tuple(everything),
                  alone, truths)


def _errors(photo: Photo, true: Truth, doubt: Truth, always, always_shape) -> list[Found]:
    lean, found = lean_of(photo.frame.hand), []
    if always:
        found.append(Found("POINTS_ERROR", photo, abs(_palm_px(photo) / true.width / always - 1),
                           doubt.width / true.width))
    if always_shape:
        found.append(Found("SHAPE_ERROR", photo, abs(_shape(photo) / true.shape / always_shape - 1),
                           doubt.shape / true.shape))
    for what in ("turned", "tipped"):
        found.append(Found("DEPTH_ERROR", photo, abs(getattr(lean, what) - getattr(true, what)),
                           getattr(doubt, what), what))
    if true.to_rim is not None:
        grip = palm._grip_shows(photo.frame, lean)
        found.append(Found("GRIP_ERROR", photo, abs(lean.to_rim - true.to_rim), doubt.to_rim) if grip
                     else Found("NO_GRIP_ERROR", photo, abs(true.to_rim), doubt.to_rim))
    return found


def _off_alone(photo: Photo, her: palm.HerShape, palm_cm: float) -> float | None:
    if not photo.frame.rim or not photo.named.width_cm:
        return None
    ranges = [palm._range([photo.frame], her, which) for which in (0, 1)]
    if any(isinstance(one, str) for one in ranges):
        return None
    says = math.sqrt(math.prod((one.low + one.high) / 2 for one in ranges))
    return says * palm_cm / photo.named.width_cm - 1


def _always(shares: list[float]) -> float | None:
    return median(shares) if len(shares) >= FEWEST_PHOTOS else None


def _leans(photo: Photo) -> float:
    lean = lean_of(photo.frame.hand)
    return max(lean.turned, lean.tipped)


def _palm_px(photo: Photo) -> float:
    return math.dist(photo.frame.hand.points[INDEX_KNUCKLE], photo.frame.hand.points[LITTLE_KNUCKLE])


def _shape(photo: Photo) -> float:
    return shape_as_seen(palm_corners(photo.frame, photo.frame.hand, _focal(photo))).length


def _focal(photo: Photo) -> float:
    return photo.file_focal or math.sqrt(math.prod(palm._focals(photo.frame)))


# The report

NOT_TESTED = (
    "WHAT THESE PHOTOS DO NOT TEST",
    "- Finding the rim by itself: you marked it. That half of POINTS_ERROR is for S14, on your marks.",
    "- Noticing a hidden knuckle or a blurred frame by itself: your marks said so (S14).",
    "- FOCAL_ERROR: her videos do not say their focal length, so the app does not use it.",
    "- Video: its frames are smaller and less sharp than photos. Expect it to do somewhat worse.",
)
CHECKED = ("POINTS_ERROR", "SHAPE_ERROR", "DEPTH_ERROR", "GRIP_ERROR", "NO_GRIP_ERROR")


def report(scored: Scored) -> str:
    parts = (["P6: MediaPipe's real error next to the allowances in palm.py",
              f"{len(scored.photos)} photos. What is true: the ruler, the file names and the marks."],
             _allowance_lines(scored), _photo_lines(scored), _size_lines(scored), _which_lines(scored),
             _tipped_lines(scored), NOT_TESTED)
    return "\n\n".join("\n".join(lines) for lines in parts) + "\n"


def _allowance_lines(scored: Scored) -> list[str]:
    head = (f"{'ALLOWANCE':15}{'allowed':>10}{'usual':>9}{'worst':>9}{'photos':>8}{'OVER':>6}"
            f"{'not clear':>11}{'sets OVER':>11}   worst photo")
    lines, over = [head], []
    for name in CHECKED:
        its = [one for one in scored.found if one.allowance == name]
        show = _shower(name)
        start = f"{name:15}{show(getattr(palm, name)):>10}"
        if not its:
            lines.append(f"{start}   NOT CHECKED: no photo could show it")
            continue
        worst, sets = max(its, key=lambda one: one.error), _sets_over(its)
        states = [one.state for one in its]
        lines.append(f"{start}{show(median(one.error for one in its)):>9}{show(worst.error):>9}"
                     f"{len(its):>8}{states.count(OVER):>6}{states.count(UNCLEAR):>11}"
                     f"{sets:>11}   {worst.photo.name}")
        if OVER in states:
            over.append(f"{name} in {states.count(OVER)} of {len(its)} checks, and in {sets} whole sets")
    resting = [photo for photo in scored.photos if photo.named.pose == "resting"]
    fooled = sum(bool(photo.frame.hand and photo.frame.rim
                      and palm._grip_shows(photo.frame, lean_of(photo.frame.hand))) for photo in resting)
    lines.append(f"{'BACK_OF_HAND':15}{palm.BACK_OF_HAND:>10}   " + (
        f"resting in the palm, but taken for the usual grip: {fooled} of {len(resting)}" if resting
        else "NOT CHECKED: no photo with the katori resting in the palm"))
    low, high = palm.FOCAL_SHARES
    shares = [photo.file_focal / max(photo.frame.width, photo.frame.height)
              for photo in scored.photos if photo.file_focal]
    lines.append(f"{'FOCAL_SHARES':15}{f'{low}-{high}':>10}   " + (
        f"this phone: {min(shares):.2f} to {max(shares):.2f}" if shares
        else "NOT CHECKED: the photos do not say their focal length"))
    over += [f"BACK_OF_HAND in {fooled} photos"] * bool(fooled)
    over += ["FOCAL_SHARES by this phone"] * any(not low <= share <= high for share in shares)
    lines += ["", *(f"EXCEEDED: {one}" for one in over)]
    if not over:
        lines.append("No checked allowance was exceeded for certain. Read \"not clear\" and NOT CHECKED too.")
    return [*lines, "usual: the middle photo. not clear: the ruler and the marks cannot say.",
            "sets OVER: the middle photo of the set is over. palm.py relies on the middle of a set, so this",
            "is what breaks an allowance. One photo over is what the middle value is there for."]


def _sets_over(its: Sequence[Found]) -> int:
    sets: dict[tuple, list[Found]] = {}
    for one in its:
        named = one.photo.named
        sets.setdefault((named.katori, named.pose, named.set_name, one.way), []).append(one)
    return sum(median(one.error - one.doubt for one in group) > getattr(palm, group[0].allowance)
               for group in sets.values())


def _photo_lines(scored: Scored) -> list[str]:
    lines = ["EACH PHOTO (! over, ? not clear, in brackets: the app skips this photo)",
             f"{'':30}{'points':>9}{'shape':>9}{'turned':>10}{'tipped':>10}{'height':>9}{'katori':>8}"]
    for photo in scored.photos:
        its = [one for one in scored.of_all if one.photo.name == photo.name]
        why = scored.skipped.get(photo.name)
        turned, tipped = [one for one in its if one.allowance == "DEPTH_ERROR"] or (None, None)
        cells = [_cell(one, bool(why)) for one in (
            _first(its, "POINTS_ERROR"), _first(its, "SHAPE_ERROR"), turned, tipped,
            _first(its, "GRIP_ERROR") or _first(its, "NO_GRIP_ERROR"))]
        off = scored.alone.get(photo.name)
        says = "no hand found" if not photo.frame.hand else f"skipped: {why}" if why else "used"
        lines.append(f"{photo.name:30}{cells[0]:>9}{cells[1]:>9}{cells[2]:>10}{cells[3]:>10}{cells[4]:>9}"
                     f"{'-' if off is None else f'{off:+.0%}':>8}   {says}")
    return [*lines, "height: of her knuckles over the rim, in palms",
            "katori: how far off its width would be from this photo alone (a set does better)"]


def _first(its: Sequence[Found], allowance: str) -> Found | None:
    return next((one for one in its if one.allowance == allowance), None)


def _cell(one: Found | None, skipped: bool) -> str:
    if one is None:
        return "-"
    text = _shower(one.allowance)(one.error) + {OVER: "!", UNCLEAR: "?", WITHIN: ""}[one.state]
    return f"({text})" if skipped else text


def _shower(allowance: str):
    if allowance in {"POINTS_ERROR", "SHAPE_ERROR"}:
        return "{:.1%}".format
    return "{:.0f} deg".format if allowance == "DEPTH_ERROR" else "{:.2f}".format


def _size_lines(scored: Scored) -> list[str]:
    """Each katori sized from each other one, as the app would."""
    lines = ["SIZE FROM ANOTHER KATORI (the range must hold the ruler's width)"]
    widths = {photo.named.katori: photo.named.width_cm for photo in scored.photos if photo.named.katori}
    missed = given = 0
    for key, reading in scored.readings.items():
        true, sized = widths[key[0]], []
        for known, its in scored.readings.items():
            if known[0] == key[0] or known[1] != "grip" or not its.ratio or not reading.ratio:
                continue
            by_ruler = Range(widths[known[0]] - RULER_OFF, widths[known[0]] + RULER_OFF)
            width = width_from_known(by_ruler, its, reading)
            if width:
                given, missed = given + 1, missed + (not width.holds(true))
                sized.append(f"{width.low:.1f}-{width.high:.1f} from {known[0]} {known[2]}"
                             + ("" if width.holds(true) else " MISSED"))
        why_not = f"no range: {reading.problem}" if reading.problem else \
            "no width: not the usual grip, not sure enough, or no other katori"
        lines.append(f"{' '.join(key):26}{true:5.1f} cm   {'; '.join(sized) or why_not}")
    return [*lines, f"Ranges given: {given}. MISSED: {missed} (must be 0)"]


def _which_lines(scored: Scored) -> list[str]:
    """Each set against all the others, as if she had said which katori those were."""
    lines, counts = ["WHICH KATORI IS IT (each set against the other sets in the usual grip)"], {}
    names = sorted({key[0] for key in scored.readings})
    for key, reading in scored.readings.items():
        says = "no reading"
        if reading.ratio:
            found = match([reading.ratio], [KnownKatori(name, tuple(
                its.ratio for other, its in scored.readings.items()
                if other[0] == name and other != key and other[1] == "grip" and its.ratio))
                for name in names])
            says = found.result.value
            if found.result is Matched.SURE:
                says = "right" if found.vessel_id == key[0] else "WRONG"
        counts[says] = counts.get(says, 0) + 1
        lines.append(f"{' '.join(key):26}{says}")
    others = ", ".join(f"{says} {count}" for says, count in counts.items() if says != "WRONG")
    return [*lines, f"{others}. WRONG: {counts.get('WRONG', 0)} (must be 0)"]


def _tipped_lines(scored: Scored) -> list[str]:
    """For the decision about hands tipped over MOST_TIPPED degrees, which the app skips today."""
    lines = [f"TIPPED HANDS (skipped over {palm.MOST_TIPPED} degrees, to be decided after P6)"]
    tipped = [photo for photo in scored.photos if scored.skipped.get(photo.name) == "tipped"]
    for photo in tipped:
        true, off = scored.truths.get(photo.name), scored.alone.get(photo.name)
        lines.append(f"{photo.name:30}MediaPipe {lean_of(photo.frame.hand).tipped:.0f} deg, "
                     + (f"really {true.tipped:.0f} deg" if true else "real angle not marked")
                     + (f", the katori would have been {off:+.0%} off" if off is not None else ""))
    with_katori = sum(bool(photo.named.katori) for photo in scored.photos)
    return [*lines, f"Skipped as tipped: {len(tipped)} of {with_katori} photos"]


def _as_hand(places) -> Hand:
    """Three real places as a hand, for lean_of. The other points say nothing."""
    points = [_middle(places[0], places[1])] * 21
    points[INDEX_KNUCKLE], points[LITTLE_KNUCKLE], points[WRIST] = places
    return Hand(((0.0, 0.0),) * 21, tuple(points), True)


def _middle(a, b) -> tuple:
    return tuple((x + y) / 2 for x, y in zip(a, b, strict=True))


def _unit(vector) -> tuple:
    size = math.hypot(*vector)
    return tuple(value / size for value in vector)
