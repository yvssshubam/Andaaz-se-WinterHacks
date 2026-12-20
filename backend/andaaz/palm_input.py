"""What the palm-ratio maths (palm.py) takes: raw points of one frame, as S14 finds them.
Written down for S14 in docs/palm-input.md, with an example that a test reads.

Only positions come in. A width, a ratio or an angle is worked out here, so S14 never sends one.
The hand model's own 3D points are made for a typical hand. Only their directions are used, never
their lengths, so nothing here can turn into a size of a typical hand.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass

POINTS = 21  # MediaPipe Hand Landmarker
WRIST, THUMB_TIP, INDEX_KNUCKLE, LITTLE_KNUCKLE, LITTLE_TIP = 0, 4, 5, 17, 20


class NotAFrame(ValueError):
    """The record does not follow docs/palm-input.md."""


@dataclass(frozen=True)
class Hand:
    points: tuple[tuple[float, float], ...]  # original pixels
    depth_points: tuple[tuple[float, float, float], ...]  # its own unit, z grows away from the phone
    knuckles_visible: bool


@dataclass(frozen=True)
class Rim:
    """The oval through the outside edge of the rim, in original pixels."""

    x: float
    y: float
    long_px: float  # the whole axis, edge to edge
    short_px: float
    angle_deg: float  # from the picture's x axis to the long axis, towards y (down)


@dataclass(frozen=True)
class Frame:
    name: str
    width: int
    height: int
    sharp: bool
    hand: Hand | None = None
    rim: Rim | None = None
    seconds: float | None = None  # in its part. None for a single photo
    focal_px: float | None = None  # only when the file itself says it


def frame_from_plain(row: Mapping) -> Frame:
    """One frame record of S14. Anything missing, unknown or impossible is refused."""
    _only(row, {"name", "width", "height", "sharp", "hand", "rim", "seconds", "focal_px"}, "frame")
    width, height = row["width"], row["height"]
    for side in (width, height):
        if isinstance(side, bool) or not isinstance(side, int) or side <= 0:
            raise NotAFrame("width and height are whole pixels")
    seconds, focal = row["seconds"], row["focal_px"]
    if seconds is not None and _number(seconds) < 0:
        raise NotAFrame("seconds cannot be before the start")
    if focal is not None and _number(focal) <= 0:
        raise NotAFrame("a focal length is more than 0, or null")
    return Frame(str(row["name"]), width, height, _flag(row["sharp"]), _hand(row["hand"]),
                 _rim(row["rim"]), seconds, focal)


def _hand(row: Mapping | None) -> Hand | None:
    if row is None:
        return None
    _only(row, {"points", "depth_points", "knuckles_visible"}, "hand")
    return Hand(_points(row["points"], 2), _points(row["depth_points"], 3),
                _flag(row["knuckles_visible"]))


def _rim(row: Mapping | None) -> Rim | None:
    if row is None:
        return None
    _only(row, {"x", "y", "long_px", "short_px", "angle_deg"}, "rim")
    rim = Rim(**{key: _number(value) for key, value in row.items()})
    if not 0 < rim.short_px <= rim.long_px:
        raise NotAFrame("the short axis is more than 0 and not longer than the long one")
    return rim


def _points(rows, how_many_numbers: int) -> tuple:
    points = tuple(tuple(_number(value) for value in row) for row in rows)
    if len(points) != POINTS or any(len(point) != how_many_numbers for point in points):
        raise NotAFrame(f"a hand has {POINTS} points of {how_many_numbers} numbers")
    return points


def _only(row: Mapping, keys: set[str], what: str) -> None:
    if set(row) != keys:
        raise NotAFrame(f"{what}: missing {sorted(keys - set(row))}, unknown {sorted(set(row) - keys)}")


def _number(value) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise NotAFrame("a number is missing or not finite")
    return float(value)


def _flag(value) -> bool:
    if not isinstance(value, bool):
        raise NotAFrame("a flag is true or false")
    return value
