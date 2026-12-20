"""Drawn pictures of a hand holding a katori, with the truth beside them, for the rim finder. The hand's
21 points are given with the picture, so MediaPipe is not needed: this tests the OpenCV part only.
Made up, not a real hand or katori; the real test is the P6 photos.
"""

import math
from dataclasses import dataclass

import cv2
import numpy as np

SKIN = (200, 145, 115)
BACKGROUNDS = {"cloth": (95, 112, 122), "wood": (186, 136, 96)}  # wood is close to skin in colour


@dataclass(frozen=True)
class Scene:
    rgb: np.ndarray
    points: list[list[float]]
    rim: dict | None  # the outside edge of the rim: x, y, long_px, short_px, angle_deg


def draw(long_px=420.0, short_px=300.0, angle_deg=0.0, palm=150.0, background="cloth", clutter=True,
         katori=True, hidden=None, seed=0, size=(900, 1300)) -> Scene:
    """hidden: (start, end) in degrees of the rim covered by a cloth, as well as by her hand."""
    width, height = size
    rng = np.random.default_rng(seed)
    centre = np.array([width / 2, height * 0.55])
    picture = _background(rng, width, height, BACKGROUNDS[background])
    if clutter:
        _clutter(picture, rng, width, height)
    if katori:
        _katori(picture, centre, long_px, short_px, angle_deg)
        if hidden:
            _cloth(picture, centre, long_px, *hidden)
    points = _hand(centre, long_px, short_px, palm)
    _draw_hand(picture, points, palm)
    picture = (picture.astype(np.int16) + rng.normal(0, 3, picture.shape).round().astype(np.int16)).clip(0, 255)
    picture = picture.astype(np.uint8)
    rim = {"x": centre[0], "y": centre[1], "long_px": long_px, "short_px": short_px,
           "angle_deg": angle_deg} if katori else None
    return Scene(picture, points.tolist(), rim)


def blurred(scene: Scene, palms: float) -> Scene:
    """The same picture shaken by `palms` of her palm width, as when she moves the katori."""
    palm = math.dist(scene.points[5], scene.points[17])
    length = max(3, round(palms * palm))
    kernel = np.zeros((length, length), np.float32)
    kernel[length // 2, :] = 1 / length
    return Scene(cv2.filter2D(scene.rgb, -1, kernel), scene.points, scene.rim)


def _background(rng, width, height, colour) -> np.ndarray:
    picture = np.empty((height, width, 3), np.float32)
    picture[:] = colour
    slow = cv2.resize(rng.normal(0, 1, (12, 9)).astype(np.float32), (width, height), interpolation=cv2.INTER_CUBIC)
    picture += slow[:, :, None] * 10
    stripes = np.sin(np.arange(height)[:, None] / 7.0 + rng.normal(0, 0.3, (height, 1))) * 4
    picture += stripes[:, :, None]
    return picture.clip(0, 255).astype(np.uint8)


def _clutter(picture, rng, width, height) -> None:
    for _ in range(4):  # spoon handles and the edge of the counter
        start = (int(rng.integers(0, width)), int(rng.integers(0, height // 5)))
        end = (int(rng.integers(0, width)), int(rng.integers(0, height // 5)))
        cv2.line(picture, start, end, (40, 40, 40), 6, cv2.LINE_AA)
    cv2.circle(picture, (80, height - 120), 45, (230, 230, 230), 5, cv2.LINE_AA)  # a lid knob
    cv2.ellipse(picture, (width - 60, height - 40), (260, 150), 0, 0, 360, (225, 225, 230), 8, cv2.LINE_AA)  # a plate


def _cloth(picture, centre, long_px, start, end) -> None:
    """A folded cloth over the rim from start to end degrees: straight sides, so it is no oval."""
    corners = [centre]
    for degrees in np.linspace(start, end, max(2, int((end - start) // 80) + 2)):
        turn = math.radians(degrees)
        corners.append(centre + 1.5 * long_px * np.array([math.cos(turn), math.sin(turn)]))
    cv2.fillPoly(picture, [np.round(corners).astype(np.int32)], (60, 90, 160), cv2.LINE_AA)


def _katori(picture, centre, long_px, short_px, angle_deg) -> None:
    """The bowl's outside below the rim, its inside, and the bright lip whose outside edge is the rim."""
    middle = (float(centre[0]), float(centre[1]))
    axes = (long_px / 2, short_px / 2)
    drop = (1 - short_px / long_px) * 0.35 * long_px
    turn = math.radians(angle_deg)
    bottom = tuple(int(v) for v in np.round(centre + np.array([-math.sin(turn), math.cos(turn)]) * drop))
    cv2.ellipse(picture, bottom, (round(axes[0] * 0.8), round(axes[1] * 0.8)), angle_deg, 0, 360,
                (128, 128, 134), -1, cv2.LINE_AA)
    lip = max(4, round(0.035 * long_px))
    cv2.ellipse(picture, (middle, (float(long_px), float(short_px)), float(angle_deg)), (212, 212, 218), -1, cv2.LINE_AA)
    cv2.ellipse(picture, (middle, (float(long_px - 2 * lip), float(short_px - 2 * lip)), float(angle_deg)), (74, 74, 80), -1,
                cv2.LINE_AA)


def _hand(centre, long_px, short_px, palm) -> np.ndarray:
    """Over the katori, thumb tip on the left edge of the rim, little fingertip on the right."""
    knuckles = centre + np.array([0, -0.15 * short_px])
    points = np.zeros((21, 2))
    points[0] = knuckles + [0, -1.0 * palm]
    for number, across in ((5, -0.5), (9, -0.17), (13, 0.17), (17, 0.5)):
        points[number] = knuckles + [across * palm, -0.03 * palm if number in (9, 13) else 0]
    for knuckle in (5, 9, 13):
        for step, down in enumerate((0.35, 0.6, 0.8), 1):
            points[knuckle + step] = points[knuckle] + [0, down * palm]
    thumb_tip = centre + [-0.49 * long_px, 0]
    little_tip = centre + [0.49 * long_px, 0]
    points[1] = knuckles + [-0.45 * palm, -0.75 * palm]
    for step in (1, 2, 3):
        points[1 + step] = points[1] + (thumb_tip - points[1]) * step / 3
        points[17 + step] = points[17] + (little_tip - points[17]) * step / 3
    return points


def _draw_hand(picture, points, palm) -> None:
    whole = np.round(points).astype(np.int32)
    cv2.line(picture, tuple(int(v) for v in whole[0]), (int(whole[0][0]), -10), SKIN, round(0.9 * palm), cv2.LINE_AA)  # arm
    cv2.fillConvexPoly(picture, cv2.convexHull(whole[[0, 1, 5, 9, 13, 17]]), SKIN, cv2.LINE_AA)
    for finger in ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20)):
        cv2.polylines(picture, [whole[list(finger)]], False, SKIN, round(0.22 * palm), cv2.LINE_AA)
