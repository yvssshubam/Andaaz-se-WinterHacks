"""Draws a hand holding a katori, good enough for MediaPipe to find, with the truth written next to it.
It tests the P6 harness from the picture to the report without a real photo. It says nothing about how
good MediaPipe is on real hands: this one is made of sausages.
"""

import json
import math
import random
import sys
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np

sys.path.append(str(Path(__file__).parents[1] / "unit"))
from palm_synthetic import FINGERS, HandMade, Held, Phone, _camera, _joints

HAND = HandMade(arch=0.06)
PHONE = Phone(distance=45, above=80, focal_share=0.8)
GRIP = Held(thumb_at=90, opposite=180, beside=(0.15, 0.0))
SETS = (  # file name without the number, rim in cm, pose, phone
    ("hand_open_a", None, GRIP, PHONE),
    ("badi_126mm_grip_a", 12.6, GRIP, PHONE),
    ("badi_126mm_grip_b", 12.6, GRIP, replace(PHONE, distance=60)),
    ("choti_104mm_grip_a", 10.4, GRIP, PHONE),
    ("choti_104mm_grip_b", 10.4, GRIP, replace(PHONE, distance=55, above=85)),
    ("badi_126mm_turned_a", 12.6, replace(GRIP, turned=35), PHONE),
    ("badi_126mm_tipped_a", 12.6, replace(GRIP, tipped=40), PHONE),
)
TIPS = {8: (0.35, 0.95), 12: (0.1, 1.05), 16: (-0.2, 0.95)}  # sideways and ahead of the knuckle, in palms
EACH = 5


def draw_all(folder: Path) -> None:
    """The photos, hand.toml and marks.json, as the user would make them."""
    folder.mkdir(parents=True, exist_ok=True)
    chance, marks = random.Random(7), {}
    for name, rim_cm, pose, phone in SETS:
        for number in range(1, EACH + 1):
            held = replace(pose, turned=pose.turned + chance.uniform(-4, 4),
                           heading=pose.heading + chance.uniform(-6, 6))
            file_name = f"{name}_{number}.jpg"
            picture, marks[file_name] = draw(rim_cm, phone, held)
            cv2.imwrite(str(folder / file_name), picture, [cv2.IMWRITE_JPEG_QUALITY, 95])
    (folder / "marks.json").write_text(json.dumps(marks, indent=1), encoding="utf-8")
    half, lean = HAND.palm / 2, math.asin(HAND.slant)
    wrist = (0.0, -HAND.length * HAND.palm)
    sides = [math.dist((sign * half * math.cos(lean), sign * half * math.sin(lean)), wrist)
             for sign in (1, -1)]
    (folder / "hand.toml").write_text(
        f"index_little_mm = {HAND.palm * 10:.1f}\nindex_wrist_mm = {sides[0] * 10:.1f}\n"
        f"little_wrist_mm = {sides[1] * 10:.1f}\n", encoding="utf-8")


def draw(rim_cm: float | None, phone: Phone, held: Held):
    eye, right, down, ahead = (np.array(v) for v in _camera(phone))
    focal = phone.focal_share * max(phone.width, phone.height)

    def seen(point):
        away = np.asarray(point, float) - eye
        far = away @ ahead
        return np.array([phone.width / 2 + focal * (away @ right) / far,
                         phone.height / 2 + focal * (away @ down) / far, far])

    edge = [(math.cos(math.radians(d)), math.sin(math.radians(d)), 0.0) for d in range(360)]
    size = (rim_cm or 1.6 * HAND.palm) / 2
    rim = [tuple(size * value for value in point) for point in edge]
    joints = np.array(_joints(HAND, rim, held, tuple(eye), tuple(right), tuple(down)))
    if rim_cm is None:
        _open(joints)
    else:
        _bend(joints)
    picture = np.full((phone.height, phone.width, 3), (120, 140, 150), float)
    if rim_cm:
        for share, colour in ((1.0, (225, 225, 225)), (0.94, (95, 100, 105)), (0.6, (130, 135, 140))):
            ring = np.array([seen(np.array(point) * share)[:2] for point in rim])
            cv2.fillPoly(picture, [(ring * 16).round().astype(np.int32)], colour, cv2.LINE_8, 4)
    _paint_hand(picture, joints, seen, focal)
    picture = cv2.GaussianBlur(picture, (0, 0), 1.2)
    picture += np.random.default_rng(1).normal(0, 3, picture.shape)
    marks = {"dots": {name: [float(v) for v in seen(joints[at])[:2]]
                      for name, at in (("index", 5), ("little", 17), ("wrist", 0))},
             "rim": [[float(v) for v in seen(rim[d])[:2]] for d in range(0, 360, 30)] if rim_cm else []}
    return np.clip(picture, 0, 255).astype(np.uint8), marks


def _open(joints) -> None:
    ahead, side = _directions(joints)
    for (knuckle, (low, middle, tip)), (out, far) in zip(
            FINGERS.items(), ((0.16, 0.95), (0.05, 1.05), (-0.07, 1.0), (-0.2, 0.8)), strict=True):
        _finger(joints, knuckle, (low, middle, tip), joints[knuckle] + (side * out + ahead * far) * HAND.palm)
    _finger(joints, 0, (1, 2, 3, 4), joints[0] + (side * 0.95 + ahead * 0.75) * HAND.palm)


def _bend(joints) -> None:
    """The three middle fingers reach over the far edge, spread."""
    ahead, side = _directions(joints)
    for knuckle, (low, middle, tip) in list(FINGERS.items())[:3]:
        out, far = TIPS[tip]
        _finger(joints, knuckle, (low, middle, tip),
                joints[knuckle] + (side * out * 0.6 + ahead * far * 0.85) * HAND.palm)


def _directions(joints):
    ahead = (joints[5] + joints[17]) / 2 - joints[0]
    side = joints[5] - joints[17]
    return ahead / np.linalg.norm(ahead), side / np.linalg.norm(side)


def _finger(joints, start, others, tip) -> None:
    for at, share in zip(others, (0.45, 0.75, 1.0) if len(others) == 3 else (0.3, 0.58, 0.8, 1.0),
                         strict=True):
        joints[at] = joints[start] + (tip - joints[start]) * share


def _paint_hand(picture, joints, seen, focal) -> None:
    """Sausages with a round shade, nearest on top."""
    thick = HAND.palm * 0.115
    wrist, middle = joints[0], (joints[5] + joints[17]) / 2
    parts = [(wrist + (joints[17] - middle) * 0.5 * (1 - 2 * t), joints[17] * (1 - t) + joints[5] * t,
              thick * 1.5) for t in np.linspace(0, 1, 12)]
    parts.append((wrist, wrist - (middle - wrist) * 2.0, HAND.palm * 0.36))
    parts.append((wrist, joints[2], thick * 1.5))
    for chain in ((1, 2, 3, 4), *((knuckle, *others) for knuckle, others in FINGERS.items())):
        for step, (a, b) in enumerate(pairwise(chain)):
            parts.append((joints[a], joints[b], thick * (1.12 - 0.08 * step)))
    nearest = np.full(picture.shape[:2], np.inf)
    rows, columns = np.mgrid[:picture.shape[0], :picture.shape[1]].astype(np.float32)
    for start, end, radius in parts:
        a, b = seen(start), seen(end)
        way = b[:2] - a[:2]
        along = np.clip(((columns - a[0]) * way[0] + (rows - a[1]) * way[1]) / max(way @ way, 1e-6), 0, 1)
        far = a[2] + (b[2] - a[2]) * along
        out = np.hypot(columns - a[0] - along * way[0], rows - a[1] - along * way[1]) / (focal * radius / far)
        height = np.sqrt(np.clip(1 - out**2, 0, 1))
        on_top = (out < 1) & (far - radius * height < nearest)
        nearest[on_top] = (far - radius * height)[on_top]
        picture[on_top] = (np.array((105, 140, 200.0)) * (0.45 + 0.55 * height[..., None]))[on_top]
