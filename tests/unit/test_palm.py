"""The palm ratio on made-up hands (palm_synthetic.py draws them and shares no code with palm.py).
T1 to T10 are the test cases of the measuring doc's test plan."""

import copy
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from andaaz import palm
from andaaz.palm import Range, learn_shape, read_clip, width_from_known
from andaaz.palm_geometry import (
    PalmShape,
    _corrected,
    lean_of,
    palm_corners,
    palm_view,
    rim_looks,
)
from andaaz.palm_input import NotAFrame, frame_from_plain
from palm_cases import MUST_BE_REFUSED, POSES, run
from palm_synthetic import HandMade, Held, Mistakes, Phone, film

ROOT = Path(__file__).parent.parent.parent
HAND = HandMade()
SHAKY = Mistakes(0.008, 0.005, 0.0, (2.0, -2.0, 1.0), 1.0)
STRAIGHT, PHONE = Held(), Phone()
CHOTI, MIDDLE, BADI = 8.0, 11.0, 15.0  # cm


def clip(width, held=STRAIGHT, phone=PHONE, mistakes=SHAKY, seed=1, frames=8, **more):
    return [frame_from_plain(row) for row in
            film(HAND, width, phone, [held] * frames, mistakes, seed, **more)]


def her_shape(phone=PHONE, mistakes=SHAKY):
    return learn_shape(clip(None, mistakes=mistakes, phone=phone, name="free"))


def ratio(width, held=STRAIGHT, phone=PHONE, seed=1):
    found = read_clip(clip(width, held, phone, seed=seed), her_shape())
    assert found.problem is None, found
    return found.palms


def middle(found: Range) -> float:
    return (found.low + found.high) / 2


def example() -> dict:
    page = (ROOT / "docs" / "palm-input.md").read_text(encoding="utf-8")
    return json.loads(re.search(r"```json\n(.*?)```", page, re.DOTALL).group(1))


# The contract with S14

def test_the_example_s14_builds_to_is_read():
    frame = frame_from_plain(example())
    assert len(frame.hand.points) == len(frame.hand.depth_points) == 21
    assert frame.rim.long_px > frame.rim.short_px
    assert frame.focal_px is None


def _put(path, value):
    def change(row):
        *way, last = path
        for key in way:
            row = row[key]
        row[last] = value
    return change


@pytest.mark.parametrize("change", [
    _put(["palm_cm"], 8.0),  # a size has no place here
    _put(["hand", "ratio"], 1.5),
    lambda row: row.pop("focal_px"),
    lambda row: row["hand"]["points"].pop(),
    _put(["hand", "points", 3], [1.0, float("nan")]),
    _put(["hand", "depth_points", 3], [1.0, 2.0]),
    _put(["hand", "knuckles_visible"], "yes"),
    _put(["sharp"], None),
    _put(["rim", "short_px"], 0),
    _put(["rim", "long_px"], 1.0),
    _put(["width"], 1080.5),
    _put(["seconds"], -1),
    _put(["focal_px"], 0),
])
def test_a_record_that_breaks_the_contract_is_refused(change):
    row = example()
    change(row)
    with pytest.raises(NotAFrame):
        frame_from_plain(row)


# The maths

def test_the_turned_hand_sum_of_the_design_doc():
    """40 by 90 pixels, face-on 0.67: the true width is 60.6, and the katori 1.49 palms, not 2.25."""
    corners = ((20.0, 0.0), (-20.0, 0.0), (0.0, 90.0))
    view = _corrected(corners, PalmShape(1 / 0.67, 0.0))
    assert view.looks == pytest.approx(60.3, abs=0.4)
    assert view.turned == pytest.approx(48.5, abs=1)
    assert view.tipped == pytest.approx(0, abs=0.1)
    assert 90 / view.looks == pytest.approx(1.49, abs=0.01)


@pytest.mark.parametrize("above", [20, 45, 70, 89])
@pytest.mark.parametrize("sideways", [0, 35, 90, 180])
def test_the_rim_looks_as_wide_from_any_angle(above, sideways):
    """T10. Also away from the middle of the picture, where a wide lens stretches things."""
    phone = Phone(above=above, sideways=sideways, aim=(0.5, -0.4))
    frame = clip(MIDDLE, phone=phone, mistakes=Mistakes(), says_focal=True)[0]
    assert rim_looks(frame, frame.rim, frame.focal_px) == pytest.approx(MIDDLE / phone.distance, rel=0.004)


@pytest.mark.parametrize("turned", [-58, -30, 0, 30, 58])
@pytest.mark.parametrize("tipped", [-15, 0, 15])
def test_a_turned_palm_looks_as_wide_as_a_flat_one(turned, tipped):
    flat, seen = (clip(MIDDLE, Held(turned, tipped) if posed else Held(), mistakes=Mistakes(),
                       says_focal=True)[0] for posed in (False, True))
    shape = PalmShape(HAND.length, HAND.slant)
    looks = [palm_view(palm_corners(f, f.hand, f.focal_px), shape, lean_of(f.hand)) for f in (flat, seen)]
    assert looks[1].looks == pytest.approx(looks[0].looks, rel=0.01)
    if tipped == 0:
        assert looks[1].turned == pytest.approx(abs(turned), abs=4)


# T1 to T10

def test_t1_three_katoris_in_the_usual_grip_are_three_groups():
    groups = {width: [ratio(width, Held(heading=20 * seed), seed=seed) for seed in range(5)]
              for width in (CHOTI, MIDDLE, BADI)}
    for width, found in groups.items():
        assert all(one.holds(width / HAND.palm) for one in found)
    middles = {width: [middle(one) for one in found] for width, found in groups.items()}
    assert max(middles[CHOTI]) < min(middles[MIDDLE]) and max(middles[MIDDLE]) < min(middles[BADI])


@pytest.mark.parametrize("turned", [20, 35, 50, 56])
def test_t2_a_turned_hand_lands_with_the_face_on_one(turned):
    face_on, found = ratio(MIDDLE), ratio(MIDDLE, Held(turned=turned))
    assert found.holds(MIDDLE / HAND.palm)
    assert middle(found) == pytest.approx(middle(face_on), rel=0.07)


def test_t2_past_sixty_degrees_is_skipped():
    found = read_clip(clip(MIDDLE, Held(turned=72)), her_shape())
    assert found.palms is None and found.problem == "turned_too_far"


@pytest.mark.parametrize("tipped", [-50, -38, 38, 50])
def test_t3_a_tipped_hand_is_skipped_never_corrected(tipped):
    found = read_clip(clip(MIDDLE, Held(tipped=tipped)), her_shape())
    assert found.palms is None and found.problem == "tipped"


def test_t4_knuckles_hidden_under_the_katori_give_nothing():
    hidden = [replace(f, hand=replace(f.hand, knuckles_visible=False)) for f in clip(MIDDLE)]
    found = read_clip(hidden, her_shape())
    assert found.palms is None and found.problem == "knuckles_hidden"


def test_t4_fingertips_that_only_line_up_with_the_rim_are_not_the_usual_grip():
    """In her palm the rim is nearer to the phone than her knuckles, not further. Read as the usual
    grip it would give a range without the true size."""
    phone = Phone(above=80, distance=110)
    in_palm = Held(above_rim=-0.6, tips_past_rim=0.3, palm_up=True)
    found = read_clip(clip(MIDDLE, in_palm, phone), her_shape(phone))
    assert found.palms.holds(MIDDLE / HAND.palm)
    usual = read_clip(clip(MIDDLE, Held(), phone), her_shape(phone))
    assert found.palms.high / found.palms.low > usual.palms.high / usual.palms.low
    assert usual.usual_grip and not found.usual_grip
    assert width_from_known(Range(14.4, 15.8), usual, usual)
    assert width_from_known(Range(14.4, 15.8), usual, found) is None  # which katori, never its width


def test_t5_a_chutney_katori():
    assert ratio(5.0).holds(5.0 / HAND.palm)


def test_t7_a_hidden_thumb_leaves_the_oval_alone_and_a_wider_range():
    phone = Phone(distance=110)
    frames = clip(MIDDLE, phone=phone)
    no_thumb = [replace(f, hand=replace(f.hand, points=(*f.hand.points[:4], f.hand.points[0],
                                                        *f.hand.points[5:]))) for f in frames]
    with_thumb, without = (read_clip(some, her_shape(phone)).palms for some in (frames, no_thumb))
    assert not read_clip(no_thumb, her_shape(phone)).usual_grip
    assert without.holds(MIDDLE / HAND.palm)
    assert without.high / without.low > with_thumb.high / with_thumb.low


def test_t9_close_and_far_give_the_same_ratio():
    close, far = (ratio(MIDDLE, phone=Phone(distance=away)) for away in (35, 90))
    assert close.holds(MIDDLE / HAND.palm) and far.holds(MIDDLE / HAND.palm)
    assert middle(close) == pytest.approx(middle(far), rel=0.07)


def test_a_jumping_point_is_skipped_and_a_moving_katori_is_not():
    frames = clip(MIDDLE)
    points = list(frames[3].hand.points)
    points[5] = (points[5][0] + 90, points[5][1] - 60)
    frames[3] = replace(frames[3], hand=replace(frames[3].hand, points=tuple(points)))
    found = read_clip(frames, her_shape())
    assert found.skipped == {"f3": "points_jumped"}
    moving = []
    for number, frame in enumerate(clip(MIDDLE)):
        shift = 25 * number
        moving.append(replace(
            frame, hand=replace(frame.hand, points=tuple((x + shift, y) for x, y in frame.hand.points)),
            rim=replace(frame.rim, x=frame.rim.x + shift)))
    assert read_clip(moving, her_shape()).skipped == {}


def test_a_plate_elsewhere_in_the_picture_is_not_her_katori():
    phone = Phone(distance=80)
    far = [replace(f, rim=replace(f.rim, y=f.rim.y - 600)) for f in clip(MIDDLE, phone=phone)]
    assert read_clip(far, her_shape(phone)).problem == "hand_not_on_it"


def test_a_hand_partly_outside_the_picture_is_skipped_and_teaches_nothing():
    """The hand model makes up the points it cannot see. Found by a made-up case whose range missed
    the true size: a wrist far outside taught a palm 16 percent too short."""
    def moved(frames):
        return [replace(f, hand=replace(f.hand, points=tuple((x - 600, y) for x, y in f.hand.points)))
                for f in frames]
    assert learn_shape(moved(clip(None))) is None
    assert read_clip(moved(clip(MIDDLE)), her_shape()).problem == "outside_the_picture"


def test_two_good_frames_are_not_enough():
    frames = clip(MIDDLE)
    found = read_clip([replace(f, sharp=number < 2) for number, f in enumerate(frames)], her_shape())
    assert found.palms is None and found.problem == "blurry"
    assert read_clip(frames[:2], her_shape()).problem == "too_few_frames"


def test_a_hand_that_never_faces_the_phone_gives_nothing():
    frames = clip(MIDDLE, Held(turned=40))
    assert learn_shape(frames) is None
    assert read_clip(frames, learn_shape(frames)).problem == "hand_never_face_on"


# No typical sizes

def test_nothing_here_knows_a_centimetre():
    """The same scene three times as big (hand, katori and distance) gives the very same reading: no
    typical palm or katori can be hiding in the numbers."""
    def reading(times):
        rows = film(HandMade(8.0 * times), 11.0 * times, Phone(50.0 * times), [Held()] * 8, SHAKY, 3)
        frames = [frame_from_plain(row) for row in rows]
        return read_clip(frames, learn_shape(frames)).palms
    small, big = reading(1), reading(3)
    assert big.low == pytest.approx(small.low) and big.high == pytest.approx(small.high)


def test_the_size_in_the_3d_points_is_never_used():
    """They are made for a typical hand. Only their directions count."""
    rows = film(HAND, MIDDLE, Phone(), [Held(turned=25)] * 4 + [Held()] * 4, SHAKY, 3)
    stretched = copy.deepcopy(rows)
    for row in stretched:
        row["hand"]["depth_points"] = [[50 * v for v in point] for point in row["hand"]["depth_points"]]
    results = [read_clip(frames, learn_shape(frames)).palms for frames in
               ([frame_from_plain(row) for row in some] for some in (rows, stretched))]
    assert results[0].low == pytest.approx(results[1].low)
    assert results[0].high == pytest.approx(results[1].high)


def test_a_size_is_a_range_and_needs_a_known_katori():
    with pytest.raises(ValueError):
        Range(11.0, 11.0)
    known, other = (read_clip(clip(width), her_shape()) for width in (BADI, CHOTI))
    width = width_from_known(Range(14.4, 15.8), known, other)
    assert width.holds(CHOTI)
    assert width.high / width.low > 15.8 / 14.4  # never surer than the katori it came from
    assert width_from_known(Range(9.0, 21.0), known, other) is None  # too unsure is no size


# The whole way, on made-up videos

@pytest.mark.parametrize("pose", POSES)
def test_no_range_misses_the_true_size(pose):
    results = [run(pose, seed) for seed in range(12)]
    assert [r for r in results if r.missed] == []
    if pose in MUST_BE_REFUSED:
        assert all(r.width is None and r.other.palms is None for r in results)
    elif pose == "resting in her palm":  # it may say which katori, and never how wide it is
        assert all(r.width is None for r in results if not r.other.usual_grip)
    else:
        assert any(r.width for r in results)


def test_the_drawing_shares_nothing_with_the_measuring():
    drawing = (ROOT / "tests" / "unit" / "palm_synthetic.py").read_text(encoding="utf-8")
    imports = re.findall(r"^(?:from|import) (\S+)", drawing, re.MULTILINE)
    assert set(imports) == {"math", "random", "dataclasses"}


def test_every_allowance_is_stated_as_provisional():
    assert "PROVISIONAL" in palm.__doc__
