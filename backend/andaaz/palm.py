"""Palm ratio: how many of her own palms wide is the katori she holds? (measuring doc, "Measuring
the katori against her own hand" and "Turned hands: detect and correct")

| Step | Function |
| --- | --- |
| Her palm's face-on shape, from every frame of the video that shows her hand | learn_shape |
| One clip of one katori: bad frames skipped, turned hands corrected, a range in palms | read_clip |
| Another katori of hers in cm, from a katori of hers whose width is known | width_from_known |

Everything that comes out is a range or a problem, never one number. There is no typical palm or
katori here: width_from_known needs a known katori of hers, so without one there is no size. Her
palm is never stored in cm either: what is learned is "her 12 cm katori is 1.4 to 1.6 of her palms".

Every allowance below is PROVISIONAL (open issue 15): chosen by Claude, tested on made-up hands
only, to be checked on the P6 photos. Change one only with the user's approval.
"""

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from statistics import mean, median

from andaaz.palm_geometry import (
    Lean,
    PalmShape,
    lean_of,
    palm_corners,
    palm_view,
    rim_looks,
    shape_as_seen,
)
from andaaz.palm_input import (
    INDEX_KNUCKLE,
    LITTLE_KNUCKLE,
    LITTLE_TIP,
    THUMB_TIP,
    WRIST,
    Frame,
    Rim,
)

# Which frames count
MOST_TURNED = 60  # degrees, from the design doc: past this a few pixels double the result
MOST_TIPPED = 25  # tipped further forward or back is skipped, never corrected
ANGLES_DISAGREE = 25  # degrees between the palm's shape and the 3D points
FLAT = 12  # the 3D points must say this before a frame can teach her palm's shape
FACE_ON_FRAMES = (3, 6)  # fewest that can teach it, and the shape is the average of the flattest 6
FEWEST_KEPT = 3
JUMP = 0.3  # of a palm width, from both its neighbours
CLOSE_IN_TIME = 0.5  # seconds: further apart, a difference is no jump
NEAR_THE_RIM = 2.0  # palm widths from her knuckles to the middle of the rim, at most
MOST_SPREAD = 0.15  # the usual distance of a kept frame from the middle value

# Allowances, each way. Within one clip they are added up, as if all went wrong together
POINTS_ERROR = 0.03  # knuckle points and rim edge, different from one clip to the next
SHAPE_ERROR = 0.02  # the same points again, in her palm's shape: it passes straight into the ratio
DEPTH_ERROR = 10  # degrees, in the 3D points
GRIP_ERROR = 0.3  # palm widths: how much nearer than the rim her knuckles are, when the grip shows
NO_GRIP_ERROR = 1.0  # the same when it does not show: a whole palm nearer or further
BACK_OF_HAND = 0.1  # palm widths: in the usual grip the fingertips are this much further away
WIDEST_RATIO = 0.2  # each way: a ratio less sure than this is none at all
WIDEST_WIDTH = 0.25  # the same for a width in cm, which rests on two clips and a known katori

# A phone's focal length as a share of the picture's longer side, when the file does not say it:
# the main camera, with the cropping of video. Not the 0.5x lens and not a zoom.
FOCAL_SHARES = (0.65, 1.05)
FOCAL_ERROR = 0.03  # when the file does say it


@dataclass(frozen=True)
class Range:
    low: float
    high: float

    def __post_init__(self):
        if not 0 < self.low < self.high < math.inf:
            raise ValueError("always a range, never one number")

    def holds(self, value: float) -> bool:
        return self.low <= value <= self.high


@dataclass(frozen=True)
class PalmRatio:
    """What one clip says about the katori she held, and all that is kept of it."""

    palms: Range  # the rim's width in her palm widths
    shape_doubt: float  # the part of that range, each way, that comes from her palm's shape
    usual_grip: bool  # in every frame used. Without it: which katori, but never its width

    @property
    def middle(self) -> float:
        """For comparing two readings only, never shown or stored as a size."""
        return math.sqrt(self.palms.low * self.palms.high)

    @property
    def error(self) -> float:
        return math.log(self.palms.high / self.palms.low) / 2


@dataclass(frozen=True)
class HerShape:
    # For the shortest and the longest focal length the phone may have. Near the edge of a picture
    # that changes the shape, so the same one must be used when a clip is read
    shapes: tuple[PalmShape, PalmShape]
    doubt: float  # a share, each way: the best frames were not quite face-on, and points shake


@dataclass(frozen=True)
class ClipReading:
    ratio: PalmRatio | None = None
    problem: str | None = None  # why there is no range
    used: tuple[str, ...] = ()  # frame names
    skipped: Mapping[str, str] = field(default_factory=dict)  # frame name -> why

    @property
    def palms(self) -> Range | None:
        return self.ratio.palms if self.ratio else None

    @property
    def usual_grip(self) -> bool:
        return bool(self.ratio and self.ratio.usual_grip)


def learn_shape(frames: Iterable[Frame]) -> HerShape | None:
    """Her palm's width over its length, face-on, from the whole video. The 3D points pick the
    flattest frames. Not simply the largest width over length: shaky points and a tipped hand make
    that too large. None when no frames are flat: then nothing turned can be corrected."""
    flat = []
    for frame in frames:
        if frame.sharp and frame.hand and frame.hand.knuckles_visible and _palm_in_picture(frame):
            lean = lean_of(frame.hand)
            shapes = [shape_as_seen(palm_corners(frame, frame.hand, focal)) for focal in _focals(frame)]
            if all(shapes) and max(lean.turned, lean.tipped) <= FLAT:
                flat.append((math.hypot(lean.turned, lean.tipped), shapes))
    if len(flat) < FACE_ON_FRAMES[0]:
        return None
    flattest = sorted(flat, key=lambda row: row[0])[:FACE_ON_FRAMES[1]]
    tilt = math.radians(mean(tilt for tilt, _ in flattest) + DEPTH_ERROR)
    short, long = (PalmShape(mean(shapes[which].length for _, shapes in flattest),
                             mean(shapes[which].slant for _, shapes in flattest)) for which in (0, 1))
    return HerShape((short, long), 1 / math.cos(tilt) - 1 + SHAPE_ERROR)


def read_clip(frames: Sequence[Frame], her: HerShape | None) -> ClipReading:
    """One clip of one katori. her: her palm's shape, learned from the whole video."""
    if her is None:
        return ClipReading(problem="hand_never_face_on")
    jumped = _jumped(frames, her.shapes[0])
    skipped, kept = {}, []
    for frame in frames:
        why = jumped.get(frame.name) or _why_not(frame, her.shapes[0])
        if why:
            skipped[frame.name] = why
        else:
            kept.append(frame)
    if len(kept) < FEWEST_KEPT:
        most = Counter(skipped.values()).most_common(1)
        return ClipReading(problem=most[0][0] if most else "too_few_frames", skipped=skipped)
    used = tuple(frame.name for frame in kept)
    ranges = [_range(kept, her, which) for which in (0, 1)]
    problem = next((found for found in ranges if isinstance(found, str)), None)
    if problem:
        return ClipReading(problem=problem, used=used, skipped=skipped)
    palms = Range(min(r.low for r in ranges), max(r.high for r in ranges))
    if _too_wide(palms, WIDEST_RATIO):
        return ClipReading(problem="not_sure_enough", used=used, skipped=skipped)
    grip = all(_grip_shows(frame, lean_of(frame.hand)) for frame in kept)
    return ClipReading(PalmRatio(palms, her.doubt, grip), used=used, skipped=skipped)


def width_from_known(known_cm: Range, known: ClipReading, other: ClipReading) -> Range | None:
    """The width in cm of the other katori. known: the clip of a katori of hers that is known_cm wide,
    held in the same hand. None when that is not sure enough, or when either was not held in the usual
    grip: her hand may then be on the near or the far side of the rim, the same way in every frame.
    What is not known about the known katori is kept in full."""
    if not (known.usual_grip and other.usual_grip):
        return None
    error = math.exp(error_between(known.ratio, other.ratio))
    times = other.ratio.middle / known.ratio.middle
    width = Range(known_cm.low * times / error, known_cm.high * times * error)
    return None if _too_wide(width, WIDEST_WIDTH) else width


def error_between(one: PalmRatio, other: PalmRatio) -> float:
    """How far two readings of one katori may be apart, as a logarithm. Two clips and her palm's shape go
    wrong separately, so their errors meet as the root of their squares. Without the usual grip her
    hand is on the near or the far side of the rim in every frame: that error is kept in full."""
    if not (one.usual_grip and other.usual_grip):
        return one.error + other.error
    return math.hypot(*(part for ratio in (one, other)
                        for part in (ratio.error - ratio.shape_doubt, ratio.shape_doubt)))


def _too_wide(found: Range, most: float) -> bool:
    return found.high / found.low > (1 + most) / (1 - most)


def _range(kept: Sequence[Frame], her: HerShape, which: int) -> Range | str:
    """For the shortest (0) or the longest (1) focal length this phone may have."""
    ratios, doubts = [], []
    for frame in kept:
        focal, hand = _focals(frame)[which], frame.hand
        lean = lean_of(hand)
        palm = palm_view(palm_corners(frame, hand, focal), her.shapes[which], lean).looks
        nearer, unsure = (lean.to_rim, GRIP_ERROR) if _grip_shows(frame, lean) else (0.0, NO_GRIP_ERROR)
        # Her hand is above the rim, so nearer to the phone, and looks bigger than it is
        ratios.append(rim_looks(frame, frame.rim, focal) / palm * (1 + nearer * palm))
        doubts.append(unsure * palm)
    middle = median(ratios)
    spread = median(abs(ratio / middle - 1) for ratio in ratios)
    if spread > MOST_SPREAD:
        return "frames_disagree"
    error = POINTS_ERROR + her.doubt + median(doubts) + spread
    return Range(middle * (1 - error), middle * (1 + error)) if error < 1 else "not_sure_enough"


def _why_not(frame: Frame, shape: PalmShape) -> str | None:
    if not frame.sharp:
        return "blurry"
    if frame.hand is None or not frame.hand.knuckles_visible:
        return "knuckles_hidden"
    if frame.rim is None:
        return "rim_hidden"
    if not _palm_in_picture(frame) or not _rim_in_picture(frame):
        return "outside_the_picture"
    lean, focal = lean_of(frame.hand), _focals(frame)[0]
    view = palm_view(palm_corners(frame, frame.hand, focal), shape, lean)
    if view is None:
        return "knuckles_hidden"
    if math.dist(_knuckles(frame), (frame.rim.x, frame.rim.y)) > NEAR_THE_RIM * view.looks * focal:
        return "hand_not_on_it"
    if max(view.turned, lean.turned) > MOST_TURNED:
        return "turned_too_far"
    if max(view.tipped, lean.tipped) > MOST_TIPPED:
        return "tipped"
    if abs(view.turned - lean.turned) > ANGLES_DISAGREE:
        return "angles_disagree"
    return None


def _jumped(frames: Sequence[Frame], shape: PalmShape) -> dict[str, str]:
    """Knuckle points that leap between two close frames. Her hand holds the katori, so they are
    compared as seen from the rim: moving the katori is no jump."""
    places, palms = {}, []
    for frame in frames:
        if frame.seconds is not None and frame.hand and frame.rim:
            focal = _focals(frame)[0]
            view = palm_view(palm_corners(frame, frame.hand, focal), shape, lean_of(frame.hand))
            if view:
                palms.append(view.looks * focal)
                places[frame.name] = (frame.seconds, *(
                    (frame.hand.points[i][0] - frame.rim.x, frame.hand.points[i][1] - frame.rim.y)
                    for i in (INDEX_KNUCKLE, LITTLE_KNUCKLE)))
    # The usual palm, not this frame's: a point that leaps makes its own palm look big
    most = JUMP * median(palms) if palms else 0
    jumped, order = {}, sorted(places, key=lambda name: places[name][0])
    for at, name in enumerate(order):
        seconds, *knuckles = places[name]
        near = [places[other] for other in order[max(0, at - 1):at + 2] if other != name
                and abs(places[other][0] - seconds) <= CLOSE_IN_TIME]
        if near and all(max(map(math.dist, knuckles, other[1:])) > most for other in near):
            jumped[name] = "points_jumped"
    return jumped


def _grip_shows(frame: Frame, lean: Lean) -> bool:
    """The usual grip: thumb tip and little fingertip on opposite edges of the rim, and her hand over
    it. With the katori resting in her palm the tips can line up with the rim in the picture and be
    well below it, so the back of her hand must face the phone: fingers only bend to the inside."""
    if lean.to_rim < BACK_OF_HAND:
        return False
    thumb, little = (_on_rim(frame.hand.points[tip], frame.rim) for tip in (THUMB_TIP, LITTLE_TIP))
    apart = abs(thumb[1] - little[1]) % 360
    return all(0.8 <= out <= 1.25 for out, _ in (thumb, little)) and 130 <= apart <= 230


def _on_rim(point: tuple[float, float], rim: Rim) -> tuple[float, float]:
    """How far out from the middle (1 is on the rim), and where around it, in degrees."""
    cos, sin = math.cos(math.radians(rim.angle_deg)), math.sin(math.radians(rim.angle_deg))
    x, y = point[0] - rim.x, point[1] - rim.y
    along, across = (cos * x + sin * y) / (rim.long_px / 2), (cos * y - sin * x) / (rim.short_px / 2)
    return math.hypot(along, across), math.degrees(math.atan2(across, along))


def _palm_in_picture(frame: Frame) -> bool:
    """The hand model also gives points for the part of a hand it cannot see."""
    return all(_inside(frame, *frame.hand.points[i]) for i in (WRIST, INDEX_KNUCKLE, LITTLE_KNUCKLE))


def _rim_in_picture(frame: Frame) -> bool:
    rim, turn = frame.rim, math.radians(frame.rim.angle_deg)
    x, y = rim.long_px / 2 * math.cos(turn), rim.long_px / 2 * math.sin(turn)
    return _inside(frame, rim.x + x, rim.y + y) and _inside(frame, rim.x - x, rim.y - y)


def _inside(frame: Frame, x: float, y: float) -> bool:
    return 0 <= x <= frame.width and 0 <= y <= frame.height


def _knuckles(frame: Frame) -> tuple[float, float]:
    index, little = (frame.hand.points[i] for i in (INDEX_KNUCKLE, LITTLE_KNUCKLE))
    return (index[0] + little[0]) / 2, (index[1] + little[1]) / 2


def _focals(frame: Frame) -> tuple[float, float]:
    if frame.focal_px is not None:
        return frame.focal_px * (1 - FOCAL_ERROR), frame.focal_px * (1 + FOCAL_ERROR)
    longer = max(frame.width, frame.height)
    return FOCAL_SHARES[0] * longer, FOCAL_SHARES[1] * longer
