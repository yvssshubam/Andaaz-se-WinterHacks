"""Made-up hands holding made-up katoris, filmed by a made-up phone. Draws what S14 will send.

It shares nothing with the code that measures (no import from andaaz, its own vectors and camera),
so a mistake in one cannot hide in the other. Everything is built in centimetres in a kitchen where
z is up, then photographed point by point.
"""

import math
import random
from dataclasses import dataclass

FINGERS = {5: (6, 7, 8), 9: (10, 11, 12), 13: (14, 15, 16), 17: (18, 19, 20)}


@dataclass(frozen=True)
class HandMade:
    palm: float = 8.0  # cm across the knuckles
    length: float = 1.1  # wrist to knuckles, in palm widths
    slant: float = 0.15  # the index knuckle sits further from the wrist
    arch: float = 0.12  # the middle knuckles stand higher
    point_bias: tuple = ((0.0, 0.0), (0.0, 0.0), (0.0, 0.0))  # index, little, wrist: in palm widths


@dataclass(frozen=True)
class Phone:
    distance: float = 50.0  # cm to the middle of the rim
    above: float = 45.0  # degrees above the counter
    around: float = 0.0
    sideways: float = 0.0  # rolled in the hand
    aim: tuple = (0.0, 0.0)  # where the katori is in the picture, from -1 to 1
    width: int = 1080
    height: int = 1920
    focal_share: float = 0.75


@dataclass(frozen=True)
class Held:
    turned: float = 0.0  # degrees, seen from the phone
    tipped: float = 0.0
    heading: float = 0.0
    above_rim: float = 0.45  # her knuckles over the rim, in palm widths
    beside: tuple = (0.2, 0.1)
    thumb_at: float = 200.0  # on the rim
    opposite: float = 175.0  # little finger, from the thumb
    tips_past_rim: float = 0.0  # palm widths, further from the phone: the picture hides this
    palm_up: bool = False  # the inside of her hand faces the phone


@dataclass(frozen=True)
class Mistakes:
    """How wrong the hand model and the rim finder are."""

    point: float = 0.0  # palm widths, per frame
    rim: float = 0.0  # share of the rim width, per frame
    rim_bias: float = 0.0  # share, the same in every frame of the clip
    depth_turn: tuple = (0.0, 0.0, 0.0)  # degrees about three axes, the same in the whole clip
    depth_wobble: float = 0.0  # degrees, per frame


def film(hand: HandMade, rim_width: float, phone: Phone, poses, mistakes=Mistakes(), seed=0,
         gap=0.25, name="f", says_focal=False) -> list[dict]:
    chance = random.Random(seed)
    return [photo(hand, rim_width, phone, pose, mistakes, chance, f"{name}{number}",
                  number * gap, says_focal) for number, pose in enumerate(poses)]


def photo(hand, rim_width, phone, held, mistakes, chance, name, seconds, says_focal=False) -> dict:
    eye, right, down, ahead = _camera(phone)
    focal = phone.focal_share * max(phone.width, phone.height)

    def picture(point):
        away = _minus(point, eye)
        depth = _in(away, ahead)
        return (phone.width / 2 + focal * _in(away, right) / depth,
                phone.height / 2 + focal * _in(away, down) / depth)

    empty_hand = rim_width is None
    rim_width = rim_width or hand.palm
    lean = math.radians(chance.uniform(-4, 4))  # nobody holds it quite level
    rim = [(rim_width / 2 * math.cos(a), rim_width / 2 * math.sin(a) * math.cos(lean),
            rim_width / 2 * math.sin(a) * math.sin(lean))
           for a in (math.radians(d / 2) for d in range(0, 720, 2))]
    joints = _joints(hand, rim, held, eye, right, down)
    flat = [picture(joint) for joint in joints]
    size = math.dist(flat[5], flat[17]) / max(0.2, math.cos(math.radians(held.turned)))
    for index, bias in zip((5, 17, 0), hand.point_bias, strict=True):
        flat[index] = (flat[index][0] + bias[0] * size, flat[index][1] + bias[1] * size)
    flat = [(x + _off(chance, mistakes.point) * size, y + _off(chance, mistakes.point) * size)
            for x, y in flat]
    return {
        "name": name, "width": phone.width, "height": phone.height, "sharp": True,
        "seconds": seconds, "focal_px": focal if says_focal else None,
        "hand": {"points": [list(p) for p in flat],
                 "depth_points": _model_depth(joints, eye, right, mistakes, chance),
                 "knuckles_visible": True},
        "rim": None if empty_hand else _oval([picture(p) for p in rim], mistakes, chance),
    }


def _joints(hand, rim, held, eye, right, down):
    """21 points. The palm is posed as seen along the line from the phone to her knuckles."""
    middle = (held.beside[0] * hand.palm, held.beside[1] * hand.palm, held.above_rim * hand.palm)
    look = _one(_minus(middle, eye))
    side = _one(_minus(right, _times(look, _in(right, look))))
    under = _turn(side, look, 90)
    across = _turn(side, look, held.heading)
    along = _turn(under, look, held.heading)
    along = _turn(along, across, held.tipped)
    across = _turn(across, along, held.turned)
    back = _cross(across, along)
    if (_in(back, look) > 0) != held.palm_up:
        back = _times(back, -1)
    lean = math.asin(hand.slant)
    half = _times(_plus(_times(across, math.cos(lean)), _times(along, math.sin(lean))), hand.palm / 2)
    points = [None] * 21
    points[0] = _minus(middle, _times(along, hand.length * hand.palm))
    points[5], points[17] = _plus(middle, half), _minus(middle, half)
    for knuckle, share in ((9, 1 / 3), (13, 2 / 3)):
        line = _plus(points[5], _times(_minus(points[17], points[5]), share))
        points[knuckle] = _plus(line, _times(back, hand.arch * hand.palm))
    thumb = rim[round(held.thumb_at) % 360]
    little = rim[round(held.thumb_at + held.opposite) % 360]
    thumb, little = (_plus(p, _times(_one(_minus(p, eye)), held.tips_past_rim * hand.palm))
                     for p in (thumb, little))
    tips = {20: little, 8: _plus(points[5], _times(along, 0.8 * hand.palm)),
            12: _plus(points[9], _times(along, 0.9 * hand.palm)),
            16: _plus(points[13], _times(along, 0.8 * hand.palm))}
    for knuckle, (first, second, tip) in FINGERS.items():
        for index, share in ((first, 0.45), (second, 0.75), (tip, 1.0)):
            points[index] = _plus(points[knuckle], _times(_minus(tips[tip], points[knuckle]), share))
    for index, share in ((1, 0.3), (2, 0.6), (3, 0.8), (4, 1.0)):
        points[index] = _plus(points[0], _times(_minus(thumb, points[0]), share))
    return points


def _model_depth(joints, eye, right, mistakes, chance):
    """The hand model's 3D points: turned by its mistakes, and in a size of its own."""
    middle = _times(_plus(_plus(joints[0], joints[5]), joints[17]), 1 / 3)
    look = _one(_minus(middle, eye))
    side = _one(_minus(right, _times(look, _in(right, look))))
    under = _turn(side, look, 90)
    if _in(under, (0, 0, 1)) > 0 and _in(look, (0, 0, 1)) > 0:
        under = _times(under, -1)
    own_size = chance.uniform(0.005, 0.02)
    turns = [angle + _off(chance, mistakes.depth_wobble) for angle in mistakes.depth_turn]
    made = []
    for joint in joints:
        away = _minus(joint, middle)
        point = (_in(away, side), _in(away, under), _in(away, look))
        for axis, angle in zip(((1, 0, 0), (0, 1, 0), (0, 0, 1)), turns, strict=True):
            point = _turn(point, axis, angle)
        made.append([own_size * value for value in point])
    return made


def _oval(edge, mistakes, chance):
    """The long axis is the two edge points furthest apart, the short one is measured across it."""
    half = len(edge) // 2
    start, end = max(((p, q) for i, p in enumerate(edge[:half])
                      for q in edge[i + half - 20:i + half + 20]), key=lambda two: math.dist(*two))
    long = math.dist(start, end)
    way = ((end[0] - start[0]) / long, (end[1] - start[1]) / long)
    heights = [(x - start[0]) * -way[1] + (y - start[1]) * way[0] for x, y in edge]
    wrong = 1 + mistakes.rim_bias
    long, short = long * wrong, (max(heights) - min(heights)) * wrong
    long *= 1 + _off(chance, mistakes.rim)
    short = min(long, short * (1 + _off(chance, 2 * mistakes.rim)))
    return {"x": (start[0] + end[0]) / 2 + _off(chance, mistakes.rim) * long,
            "y": (start[1] + end[1]) / 2 + _off(chance, mistakes.rim) * long,
            "long_px": long, "short_px": short, "angle_deg": math.degrees(math.atan2(way[1], way[0]))}


def _camera(phone: Phone):
    above, around = math.radians(phone.above), math.radians(phone.around)
    eye = (phone.distance * math.cos(above) * math.cos(around),
           phone.distance * math.cos(above) * math.sin(around), phone.distance * math.sin(above))
    to_rim = _one(_times(eye, -1))
    right = (-math.sin(around), math.cos(around), 0.0)
    down = _cross(to_rim, right)
    if down[2] > 0:
        right, down = _times(right, -1), _times(down, -1)
    # Pointing a little beside the katori puts it away from the middle of the picture
    share = phone.focal_share * max(phone.width, phone.height)
    side_angle = math.atan(phone.aim[0] * phone.width / 2 / share)
    up_angle = math.atan(phone.aim[1] * phone.height / 2 / share)
    ahead = _one(_minus(_minus(to_rim, _times(right, math.tan(side_angle))),
                        _times(down, math.tan(up_angle))))
    right = _one(_minus(right, _times(ahead, _in(right, ahead))))
    down = _cross(ahead, right)
    return eye, _turn(right, ahead, phone.sideways), _turn(down, ahead, phone.sideways), ahead


def _off(chance: random.Random, most: float) -> float:
    """A mistake of up to three times its usual size, as often one way as the other."""
    return max(-3 * most, min(3 * most, chance.gauss(0, most)))


def _turn(vector, axis, degrees):
    axis, angle = _one(axis), math.radians(degrees)
    return tuple(v * math.cos(angle) + c * math.sin(angle) + a * _in(axis, vector) * (1 - math.cos(angle))
                 for v, c, a in zip(vector, _cross(axis, vector), axis, strict=True))


def _plus(a, b):
    return tuple(x + y for x, y in zip(a, b, strict=True))


def _minus(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def _times(a, share):
    return tuple(x * share for x in a)


def _in(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _one(a):
    size = math.sqrt(_in(a, a))
    return tuple(x / size for x in a)
