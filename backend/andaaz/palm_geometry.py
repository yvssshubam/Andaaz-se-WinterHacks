"""The geometry under palm.py: how wide the rim and the palm look from where the phone was.

"Looks" is always width over distance, so a close and a far phone are compared fairly, and
things near the edge of a wide picture are not stretched. No real size appears in this file.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from andaaz.palm_input import (
    INDEX_KNUCKLE,
    LITTLE_KNUCKLE,
    LITTLE_TIP,
    THUMB_TIP,
    WRIST,
    Frame,
    Hand,
    Rim,
)

Vector = tuple[float, float, float]
Flat = tuple[float, float]
Corners = tuple[Flat, Flat, Flat]  # index knuckle, little-finger knuckle, wrist


@dataclass(frozen=True)
class PalmShape:
    """Her palm seen face-on, in palm widths, so it holds at every distance."""

    length: float  # wrist to the middle between the two knuckles
    slant: float  # how far the knuckle line leans along the palm, as a sine


@dataclass(frozen=True)
class PalmView:
    looks: float  # palm width over distance, as if she held it face-on
    turned: float  # degrees, like a door on its hinge
    tipped: float  # degrees, forward or back


@dataclass(frozen=True)
class Lean:
    """What the model's 3D points say. Directions only, as shares of a whole length."""

    turned: float  # degrees
    tipped: float
    knuckles: float  # how much further away the index knuckle is than the little one
    along: float  # how much further away the knuckles are than the wrist
    to_rim: float  # how much further away the fingertips on the rim are than the knuckles, in palms


def rim_looks(frame: Frame, rim: Rim, focal: float) -> float:
    """Rim width over its distance. Exact for a round rim at any angle: the oval is the edge of a
    cone from the phone to the rim, and only one tilt of a circle fits in that cone."""
    half_long, half_short = rim.long_px / 2 / focal, rim.short_px / 2 / focal
    x, y = (rim.x - frame.width / 2) / focal, (rim.y - frame.height / 2) / focal
    cos, sin = math.cos(math.radians(rim.angle_deg)), math.sin(math.radians(rim.angle_deg))
    across = (cos, sin, -(cos * x + sin * y))
    down = (-sin, cos, sin * x - cos * y)
    cone = [[across[i] * across[j] / half_long**2 + down[i] * down[j] / half_short**2
             - (i == j == 2) for j in range(3)] for i in range(3)]
    inside, *outside = sorted(eigenvalues(cone))
    wide, narrow = sorted((-inside / value for value in outside), reverse=True)  # squared half widths
    cos_tilt = min(1.0, math.sqrt(narrow * (1 + wide) / (wide * (1 + narrow))))
    sin_tilt, narrow = math.sqrt(1 - cos_tilt**2), math.sqrt(narrow)
    # The two ends of the rim along its tilt, on a plane one unit away
    near = (narrow * cos_tilt - sin_tilt) / (cos_tilt + narrow * sin_tilt)
    far = -(narrow * cos_tilt + sin_tilt) / (cos_tilt - narrow * sin_tilt)
    middle = (near + far) / 2
    return (near - far) / math.hypot(1, middle)


def palm_corners(frame: Frame, hand: Hand, focal: float) -> Corners:
    """Index knuckle, little-finger knuckle and wrist, as if the phone pointed straight at them."""
    rays = [((x - frame.width / 2) / focal, (y - frame.height / 2) / focal, 1.0)
            for x, y in (hand.points[i] for i in (INDEX_KNUCKLE, LITTLE_KNUCKLE, WRIST))]
    ahead = _unit(tuple(sum(_unit(ray)[axis] for ray in rays) for axis in range(3)))
    right = _unit(tuple(value - ahead[0] * part for value, part in zip((1.0, 0.0, 0.0), ahead,
                                                                       strict=True)))
    down = cross(ahead, right)
    return tuple((dot(ray, right) / dot(ray, ahead), dot(ray, down) / dot(ray, ahead))
                 for ray in rays)


def shape_as_seen(corners: Corners) -> PalmShape | None:
    """Her palm's shape, true only when the hand is face-on."""
    knuckles, length = _sides(corners)
    wide, long = math.hypot(*knuckles), math.hypot(*length)
    if wide == 0 or long == 0:
        return None
    return PalmShape(long / wide, (knuckles[0] * length[0] + knuckles[1] * length[1]) / (wide * long))


def palm_view(corners: Corners, shape: PalmShape, lean: Lean) -> PalmView | None:
    """The turned-hand correction, with the knuckle that is nearer to the phone put back in line:
    up close it looks bigger, and on a turned hand that is worth several percent."""
    view = _corrected(corners, shape)
    if view is None:
        return None
    nearer = (1 + view.looks * lean.knuckles / 2, 1 - view.looks * lean.knuckles / 2,
              1 - view.looks * lean.along * shape.length)
    return _corrected(tuple((x * by, y * by) for (x, y), by in zip(corners, nearer, strict=True)), shape)


def _corrected(corners: Corners, shape: PalmShape) -> PalmView | None:
    """Turning or tipping only makes a side of the palm look shorter, so her face-on shape tells how
    much was lost. For a hand that is only turned this is the design's sum: cosine = (width / length
    seen) / (width / length face-on), true width = width / cosine."""
    knuckles, length = _sides(corners)
    level = math.sqrt(1 - shape.slant**2)
    along = (length[0] / shape.length, length[1] / shape.length)
    across = tuple((k - shape.slant * a) / level for k, a in zip(knuckles, along, strict=True))
    across_seen, along_seen = _square(across), _square(along)
    both = across[0] * along[0] + across[1] * along[1]
    largest = (across_seen + along_seen) / 2 + math.hypot((across_seen - along_seen) / 2, both)
    if largest <= 0:
        return None
    return PalmView(math.sqrt(largest), _angle(across_seen / largest), _angle(along_seen / largest))


def lean_of(hand: Hand) -> Lean:
    """The 3D points come in a made-up size, so each length is divided by the palm width they give."""
    points = hand.depth_points
    index, little, wrist = (points[i] for i in (INDEX_KNUCKLE, LITTLE_KNUCKLE, WRIST))
    middle = tuple((a + b) / 2 for a, b in zip(index, little, strict=True))
    along = _unit(_minus(middle, wrist))
    knuckles = _unit(_minus(index, little))
    level = dot(knuckles, along)
    across = _unit(tuple(k - level * a for k, a in zip(knuckles, along, strict=True)))
    palm = math.dist(index, little)
    tips = (points[THUMB_TIP][2] + points[LITTLE_TIP][2]) / 2
    return Lean(_angle(1 - across[2]**2), _angle(1 - along[2]**2), knuckles[2], along[2],
                (tips - middle[2]) / palm if palm else 0.0)


def _sides(corners: Corners) -> tuple[Flat, Flat]:
    index, little, wrist = corners
    return ((index[0] - little[0], index[1] - little[1]),
            ((index[0] + little[0]) / 2 - wrist[0], (index[1] + little[1]) / 2 - wrist[1]))


def _angle(cosine_squared: float) -> float:
    return math.degrees(math.acos(math.sqrt(min(1.0, max(0.0, cosine_squared)))))


def eigenvalues(matrix: Sequence[Sequence[float]]) -> list[float]:
    """Of a symmetric 3 by 3 matrix, by Jacobi rotations."""
    m = [list(row) for row in matrix]
    for _ in range(12):
        for p, q in ((0, 1), (0, 2), (1, 2)):
            if abs(m[p][q]) < 1e-300:
                continue
            angle = 0.5 * math.atan2(2 * m[p][q], m[q][q] - m[p][p])
            cos, sin = math.cos(angle), math.sin(angle)
            for k in range(3):
                m[k][p], m[k][q] = cos * m[k][p] - sin * m[k][q], sin * m[k][p] + cos * m[k][q]
            for k in range(3):
                m[p][k], m[q][k] = cos * m[p][k] - sin * m[q][k], sin * m[p][k] + cos * m[q][k]
    return [m[i][i] for i in range(3)]


def _minus(a: Sequence[float], b: Sequence[float]) -> tuple:
    return tuple(x - y for x, y in zip(a, b, strict=True))


def _square(flat: Flat) -> float:
    return flat[0]**2 + flat[1]**2


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def cross(a: Vector, b: Vector) -> Vector:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(vector: Vector) -> Vector:
    size = math.hypot(*vector)
    return tuple(value / size for value in vector) if size else (0.0, 0.0, 0.0)
