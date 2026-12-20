"""The P6 harness against made-up hands, where the truth is known: it must see an error that is there,
and not one that is not. No photo and no MediaPipe (tests/eval/p6_photos.py has those)."""

import math
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from andaaz.palm_geometry import lean_of
from andaaz.palm_input import frame_from_plain
from palm_synthetic import HandMade, Held, Mistakes, Phone, film

sys.path.append(str(Path(__file__).parents[1] / "eval"))
import p6_photos
import p6_score as p6

HAND = HandMade()
PERFECT = Mistakes()
PHONE = Phone(distance=45, above=75, aim=(0.1, 0.1), focal_share=0.8)


def ruler_of(hand):
    """The palm's width, length and slant give the three sides of the triangle."""
    half, lean = hand.palm / 2, math.asin(hand.slant)
    ends = [(sign * half * math.cos(lean), sign * half * math.sin(lean)) for sign in (1, -1)]
    wrist = (0.0, -hand.length * hand.palm)
    return p6.Ruler(hand.palm, math.dist(ends[0], wrist), math.dist(ends[1], wrist))


RULER = ruler_of(HAND)


def photos(name, width, poses, mistakes=PERFECT, phone=PHONE, seed=1):
    """The marks come from the same picture without a mistake."""
    true = film(HAND, width, phone, poses, PERFECT, seed)
    seen = film(HAND, width, phone, poses, mistakes, seed)
    made = []
    for number, (a, b) in enumerate(zip(true, seen, strict=True), 1):
        file_name = f"{name}_{number}.jpg"
        dots = tuple(tuple(a["hand"]["points"][i]) for i in (5, 17, 0))
        frame = frame_from_plain({**b, "name": file_name, "rim": a["rim"], "seconds": None})
        made.append(p6.Photo(file_name, p6.read_name(file_name), frame, dots, phone.focal_share * 1920))
    return made


def wobbly(**fields):
    grip = Held(**{"thumb_at": 90, "opposite": 180, **fields})
    return [replace(grip, turned=grip.turned + off, above_rim=grip.above_rim + off / 100)
            for off in (-4, -2, 0, 2, 4)]


def kitchen(mistakes=PERFECT, **fields):
    far, low = replace(PHONE, distance=70), replace(PHONE, above=60)
    return [*photos("hand_open_a", None, wobbly(), mistakes),
            *photos("badi_126mm_grip_a", 12.6, wobbly(**fields), mistakes),
            *photos("badi_126mm_grip_b", 12.6, wobbly(**fields), mistakes, far, seed=2),
            *photos("choti_84mm_grip_a", 8.4, wobbly(**fields), mistakes, seed=3),
            *photos("choti_84mm_grip_b", 8.4, wobbly(**fields), mistakes, low, seed=4)]


def with_hand(photo, **fields):
    return replace(photo, frame=replace(photo.frame, hand=replace(photo.frame.hand, **fields)))


def errors(scored, allowance):
    return [one for one in scored.found if one.allowance == allowance]


def test_the_file_name_gives_the_true_width():
    named = p6.read_name("Badi_126mm_grip_a_1.JPG")
    assert (named.katori, named.width_cm, named.pose, named.set_name) == ("badi", 12.6, "grip", "a")
    assert p6.read_name("hand_open_a_1.jpg").width_cm is None
    for wrong in ("badi_12mm_grip_a_1.jpg", "badi_grip_a_1.jpg", "IMG_2031.jpg", "badi_126mm_held_a_1.jpg",
                  "badi_126mm_grip_a_1.heic"):
        with pytest.raises(p6.WrongName):
            p6.read_name(wrong)
    with pytest.raises(p6.WrongName, match="another width"):
        p6.check_names(["badi_126mm_grip_a_1.jpg", "badi_125mm_grip_b_1.jpg"])


@pytest.mark.parametrize("turned, tipped", [(0, 0), (35, 0), (-50, 5), (10, 40), (20, -30)])
def test_three_dots_and_a_ruler_give_the_real_angles(turned, tipped):
    (photo,) = photos("badi_120mm_grip_a", 12.0, [Held(turned, tipped, thumb_at=90)])
    true, doubt = p6.truth_of(photo, RULER), p6.doubts_of(photo, RULER)
    made = lean_of(photo.frame.hand)  # this made-up hand model makes no mistakes
    assert (true.turned, true.tipped) == pytest.approx((made.turned, made.tipped), abs=0.5)
    # Posed as seen towards her knuckles, measured towards the middle of her hand
    assert (true.turned, true.tipped) == pytest.approx((abs(turned), abs(tipped)), abs=5)
    assert true.to_rim == pytest.approx(0.45, abs=0.1)
    if turned == tipped == 0:
        assert doubt.turned > 5  # a nearly flat hand looks flat, and the report must know that


def test_a_perfect_hand_model_is_flagged_for_nothing():
    scored = p6.score(kitchen(), RULER)
    assert scored.found and not [one for one in scored.found if one.state == p6.OVER]
    assert scored.alone and max(map(abs, scored.alone.values())) < 0.05
    text = p6.report(scored)
    assert "EXCEEDED" not in text and "MISSED: 0 (must be 0)" in text and "WRONG: 0 (must be 0)" in text
    assert "Ranges given: 0." not in text and "right 4" in text


def test_the_same_offset_in_every_photo_is_no_error():
    """A pen dot is on the skin, MediaPipe's point inside the joint."""
    made = []
    for photo in kitchen():
        index, little, _ = photo.dots
        points = list(photo.frame.hand.points)
        points[5] = (index[0] + 0.05 * (index[0] - little[0]), index[1] + 0.05 * (index[1] - little[1]))
        made.append(with_hand(photo, points=tuple(points)))
    scored = p6.score(made, RULER)
    assert scored.always == pytest.approx(1.05, abs=0.001)
    assert max(one.error for one in errors(scored, "POINTS_ERROR")) < 0.001


@pytest.mark.parametrize("mistakes, allowance", [
    (Mistakes(point=0.06), "POINTS_ERROR"),
    (Mistakes(point=0.06), "SHAPE_ERROR"),
    (Mistakes(depth_turn=(0, 24, 0)), "DEPTH_ERROR"),
])
def test_an_error_over_an_allowance_is_flagged(mistakes, allowance):
    scored = p6.score(kitchen(mistakes, turned=25), RULER)
    assert p6.OVER in {one.state for one in errors(scored, allowance)}
    assert f"EXCEEDED: {allowance}" in p6.report(scored)


def test_a_wrong_height_above_the_rim_is_flagged():
    """The height comes from the fingertips' depth. Here the model puts them 0.7 of a palm too far."""
    made = []
    for photo in kitchen():
        points = list(photo.frame.hand.depth_points)
        for tip in (4, 20):
            points[tip] = (*points[tip][:2], points[tip][2] + 0.7 * math.dist(points[5], points[17]))
        made.append(with_hand(photo, depth_points=tuple(points)))
    assert "EXCEEDED: GRIP_ERROR" in p6.report(p6.score(made, RULER))


def test_what_the_ruler_cannot_tell_is_not_called_within():
    photo = kitchen()[0]
    states = [p6.Found("DEPTH_ERROR", photo, error, 4).state for error in (5, 8, 12, 15)]
    assert states == [p6.WITHIN, p6.UNCLEAR, p6.UNCLEAR, p6.OVER]


def test_tipped_hands_are_counted_with_what_they_would_have_cost():
    tipped = photos("badi_126mm_tipped_a", 12.6, [Held(0, angle, thumb_at=90) for angle in (35, 40, 45)])
    text = p6.report(p6.score([*kitchen(), *tipped], RULER))
    assert "Skipped as tipped: 3 of 23 photos" in text and "would have been" in text
    assert "no range: tipped" in text


def test_a_katori_resting_in_the_palm_must_not_pass_for_the_usual_grip():
    resting = Held(above_rim=-0.6, tips_past_rim=0.2, thumb_at=90, palm_up=True)
    text = p6.report(p6.score([*kitchen(), *photos("badi_126mm_resting_a", 12.6, [resting] * 3)], RULER))
    assert "taken for the usual grip: 0 of 3" in text


def test_a_hidden_knuckle_and_a_missing_hand_are_reported_not_scored():
    made = kitchen()
    made[5] = replace(with_hand(made[5], knuckles_visible=False), dots=None)
    made[6] = replace(made[6], frame=replace(made[6].frame, hand=None))
    text = p6.report(p6.score(made, RULER))
    assert "skipped: knuckles_hidden" in text and "no hand found" in text


def test_with_too_few_photos_nothing_is_claimed():
    text = p6.report(p6.score(kitchen()[:3], RULER))
    assert "POINTS_ERROR         3.0%   NOT CHECKED" in text


def test_marking_takes_the_dots_then_the_rim():
    """The window itself needs OpenCV, which only the harness's own environment has."""
    marking = p6_photos.Marking(has_rim=True)
    marking.add(1, 2)
    marking.not_visible()
    marking.add(5, 6)
    marking.add(7, 8)
    marking.undo()
    assert not marking.done and marking.rim == []
    for at in range(p6_photos.FEWEST_RIM_MARKS):
        assert not marking.done
        marking.add(at, at)
    assert marking.done
    assert marking.plain()["dots"] == {"index": [1, 2], "little": None, "wrist": [5, 6]}
    open_hand = p6_photos.Marking(has_rim=False)
    for at in range(4):
        open_hand.add(at, at)
    assert open_hand.done and open_hand.rim == []


@pytest.mark.parametrize("text, problem", [
    ("", "is missing"),
    ("index_little_mm = 78\nindex_wrist_mm = 95\nlittle_wrist_mm = 8.8\n", "each in mm"),
    ("index_little_mm = 78\nindex_wrist_mm = 95\n", "each in mm"),
    ("index_little_mm = 30\nindex_wrist_mm = 95\nlittle_wrist_mm = 60\n", "no triangle"),
])
def test_a_wrong_ruler_file_is_refused(tmp_path, text, problem):
    if text:
        (tmp_path / "hand.toml").write_text(text, encoding="utf-8")
    with pytest.raises(p6_photos.CannotScore, match=problem):
        p6_photos.read_ruler(tmp_path)


def test_nothing_is_scored_before_every_photo_is_marked(tmp_path):
    (tmp_path / "hand.toml").write_text(
        "index_little_mm = 78\nindex_wrist_mm = 95\nlittle_wrist_mm = 88\n", encoding="utf-8")
    with pytest.raises(p6_photos.CannotScore, match="no photos"):
        p6_photos.score(tmp_path)
    (tmp_path / "badi_126mm_grip_a_1.jpg").write_bytes(b"")
    with pytest.raises(p6_photos.CannotScore, match="not marked"):
        p6_photos.score(tmp_path)
