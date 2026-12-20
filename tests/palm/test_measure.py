"""S14: the palm container's picture work. Drawn pictures with their truth (rim_pictures.py), the drawn
P6 hands through the real MediaPipe, and the user's P6 photos once they exist (local/p6, out of git).
Run: local/p6/.venv/Scripts/python -m pytest tests/palm -q -p no:cacheprovider
"""

import json
import math
from pathlib import Path

import cv2
import measure
import numpy as np
import pytest
import rim_pictures
from andaaz.palm_input import frame_from_plain

ROOT = Path(__file__).resolve().parents[2]
P6 = ROOT / "local" / "p6"
MODEL = P6 / "hand_landmarker.task"


def rim_of(scene: rim_pictures.Scene) -> dict | None:
    return measure.find_rim(cv2.cvtColor(scene.rgb, cv2.COLOR_RGB2GRAY), cv2.cvtColor(scene.rgb, cv2.COLOR_RGB2LAB),
                            scene.points, [scene.points])


def off_by(found: dict, truth: dict) -> dict:
    return {"long": found["long_px"] / truth["long_px"] - 1, "short": found["short_px"] / truth["short_px"] - 1,
            "middle": math.dist((found["x"], found["y"]), (truth["x"], truth["y"])) / truth["long_px"]}


SCENES = {
    "level": {},
    "seen_from_low": {"short_px": 240},
    "turned_rim": {"angle_deg": 30, "short_px": 330},
    "wood_like_her_skin": {"background": "wood"},
    "from_above": {"short_px": 420},
    "cloth_over_part_of_it": {"hidden": (200, 340)},
    "big_katori_wood_turned": {"long_px": 560, "short_px": 380, "palm": 140, "background": "wood", "angle_deg": -20},
}


@pytest.mark.parametrize("name", SCENES)
def test_the_rim_is_found_on_its_outside_edge(name):
    scene = rim_pictures.draw(seed=len(name), **SCENES[name])
    found = rim_of(scene)
    assert found is not None
    off = off_by(found, scene.rim)
    # The inside of the lip is 3.5 percent smaller, so within 1 percent is the outside edge
    assert abs(off["long"]) < 0.01 and abs(off["short"]) < 0.02 and off["middle"] < 0.01
    if scene.rim["short_px"] / scene.rim["long_px"] < 0.9:  # a near circle has no clear long axis
        assert abs(found["angle_deg"] - scene.rim["angle_deg"]) < 2


@pytest.mark.parametrize("background", ["cloth", "wood"])
def test_no_katori_no_rim(background):
    assert rim_of(rim_pictures.draw(katori=False, background=background, seed=3)) is None


def test_a_rim_mostly_under_a_cloth_gives_no_rim():
    assert rim_of(rim_pictures.draw(hidden=(-40, 260), seed=4)) is None


def test_never_a_wrong_rim():
    """Over many drawn pictures, a rim is either right or not there. A wrong one would become a wrong
    katori; a missing one only leaves fewer frames."""
    found_any = 0
    for seed in range(12):
        chance = np.random.default_rng(seed)
        long_px = float(chance.uniform(300, 560))
        scene = rim_pictures.draw(long_px=long_px, short_px=long_px * float(chance.uniform(0.5, 1.0)),
                                  angle_deg=float(chance.uniform(-40, 40)), palm=float(chance.uniform(120, 170)),
                                  background=("cloth", "wood")[seed % 2], seed=seed)
        found = rim_of(scene)
        if found:
            found_any += 1
            off = off_by(found, scene.rim)
            assert abs(off["long"]) < 0.02 and off["middle"] < 0.02, (seed, off)
    assert found_any >= 8


def test_a_shaken_frame_is_not_sharp():
    scene = rim_pictures.draw(katori=False, seed=5)
    grey = cv2.cvtColor(scene.rgb, cv2.COLOR_RGB2GRAY)
    shaken = cv2.cvtColor(rim_pictures.blurred(scene, 0.15).rgb, cv2.COLOR_RGB2GRAY)
    assert measure.hand_sharpness(grey, scene.points) >= measure.SHARP_AT
    assert measure.hand_sharpness(shaken, scene.points) < measure.SHARP_AT


def test_sharpness_does_not_depend_on_how_far_the_hand_is():
    near = rim_pictures.draw(katori=False, palm=170, seed=6)
    far = rim_pictures.draw(katori=False, palm=170, seed=6)
    small = cv2.resize(far.rgb, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    half = [[x / 2, y / 2] for x, y in far.points]
    one = measure.hand_sharpness(cv2.cvtColor(near.rgb, cv2.COLOR_RGB2GRAY), near.points)
    other = measure.hand_sharpness(cv2.cvtColor(small, cv2.COLOR_RGB2GRAY), half)
    assert 0.5 < other / one < 2


class FakeFinder:
    def __init__(self, *hands):
        self.found = [(points, [[0.0, 0.0, 0.0]] * 21) for points in hands]

    def hands(self, rgb):
        return self.found


def test_one_record_exactly_as_palm_input_says():
    scene = rim_pictures.draw(seed=7)
    record = measure.measure_picture(scene.rgb, "F1T12000", 12.0, FakeFinder(scene.points))
    frame = frame_from_plain(record)  # refuses anything that does not follow docs/palm-input.md
    assert (frame.width, frame.height) == (900, 1300) and frame.seconds == 12.0 and frame.focal_px is None
    assert frame.sharp and frame.hand.knuckles_visible
    assert frame.hand.points[5] == pytest.approx(tuple(scene.points[5]), abs=0.05)
    assert abs(frame.rim.long_px / scene.rim["long_px"] - 1) < 0.01
    assert set(record) == {"name", "width", "height", "seconds", "focal_px", "sharp", "hand", "rim"}


def test_no_hand_no_rim_and_not_sharp():
    record = measure.measure_picture(rim_pictures.draw(seed=8).rgb, "F1T0", 0.0, FakeFinder())
    assert record["hand"] is None and record["rim"] is None and record["sharp"] is False


def test_of_two_hands_hers_on_the_katori():
    scene = rim_pictures.draw(seed=9)
    other = [[x + 330, y - 420] for x, y in scene.points]  # her other hand, away from the katori
    record = measure.measure_picture(scene.rgb, "F1T0", 0.0, FakeFinder(other, scene.points))
    assert record["hand"]["points"][0] == pytest.approx(scene.points[0], abs=0.05)
    assert record["hand"]["knuckles_visible"] is True and record["rim"] is not None


def test_a_knuckle_under_her_other_hand_is_flagged():
    scene = rim_pictures.draw(seed=10)
    index = scene.points[5]
    over_it = [[index[0] + 60 * math.cos(at), index[1] + 60 * math.sin(at)] for at in np.linspace(0, 6.2, 21)]
    record = measure.measure_picture(scene.rgb, "F1T0", 0.0, FakeFinder(scene.points, over_it))
    # Neither shows both knuckles: the one with a rim beside it is hers, flagged
    assert record["hand"]["points"][0] == pytest.approx(scene.points[0], abs=0.05)
    assert record["hand"]["knuckles_visible"] is False


needs_model = pytest.mark.skipif(not MODEL.exists(), reason="the hand model is not in local/p6 (docs/p6-checklist.md)")


@needs_model
def test_another_mediapipe_is_refused(monkeypatch):
    import mediapipe

    monkeypatch.setattr(mediapipe, "__version__", "0.10.35")
    with pytest.raises(measure.WrongMediaPipe, match="usage numbers"):
        measure.HandFinder(MODEL)


def test_another_hand_model_is_refused(tmp_path):
    other = tmp_path / "hand_landmarker.task"
    other.write_bytes(b"not the pinned model")
    with pytest.raises(measure.WrongMediaPipe, match="another version"):
        measure.HandFinder(other)


# With the real MediaPipe

def _photo(path: Path) -> np.ndarray:
    import p6_photos

    return p6_photos.open_photo(path)[0]


def _marked_rims(folder: Path) -> dict:
    import p6_photos

    marks = json.loads((folder / "marks.json").read_text(encoding="utf-8"))
    return {name: (p6_photos._oval(name, row["rim"]), row["dots"]) for name, row in marks.items()}


@pytest.fixture(scope="module")
def finder():
    if not MODEL.exists():
        pytest.skip("the hand model is not in local/p6 (docs/p6-checklist.md)")
    import sys

    sys.path.append(str(ROOT / "tests" / "eval"))
    return measure.HandFinder(MODEL)


DRAWN = P6 / "drawn"


@pytest.mark.skipif(not (DRAWN / "marks.json").exists(), reason="run tests/eval/p6_photos.py drawn first")
def test_drawn_hands_through_mediapipe_never_give_a_wrong_rim(finder):
    """The sausage hands of p6_drawn.py cover most of the rim, so most frames rightly get none. None
    may be wrong. Says nothing about real hands: that is the next test."""
    hands = wrong = 0
    for name, (marked, _) in _marked_rims(DRAWN).items():
        record = measure.measure_picture(_photo(DRAWN / name), name, None, finder)
        hands += record["hand"] is not None
        if record["rim"] and marked:
            wrong += abs(record["rim"]["long_px"] / marked["long_px"] - 1) > 0.03
        elif record["rim"]:
            wrong += 1
    assert hands >= 25 and wrong == 0


P6_PHOTOS = sorted(p for p in P6.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"}) if P6.exists() else []
needs_photos = pytest.mark.skipif(not P6_PHOTOS or not (P6 / "marks.json").exists(),
                                  reason="the P6 photos are not taken yet (docs/p6-checklist.md)")


@needs_photos
def test_p6_rims_against_her_marks(finder):
    """Every rim found is within 3 percent of the rim the user marked (palm.py's POINTS_ERROR), and at
    least half the marked rims are found."""
    marked_rims = found = 0
    for name, (marked, _) in _marked_rims(P6).items():
        record = measure.measure_picture(_photo(P6 / name), name, None, finder)
        if marked:
            marked_rims += 1
        if record["rim"]:
            assert marked is not None, f"{name}: a rim where none was marked"
            assert abs(record["rim"]["long_px"] / marked["long_px"] - 1) <= 0.03, name
            found += 1
    assert found >= marked_rims / 2


@needs_photos
@pytest.mark.xfail(reason="open issue 59: a knuckle hidden by the katori itself is not seen yet", strict=False)
def test_p6_hidden_knuckles_are_flagged(finder):
    for name, (_, dots) in _marked_rims(P6).items():
        record = measure.measure_picture(_photo(P6 / name), name, None, finder)
        if record["hand"] and (dots["index"] is None or dots["little"] is None):
            assert record["hand"]["knuckles_visible"] is False, name
