"""S14: which frames the palm step measures, its records, and the hand-off to Build (palm_frames.py).
No OpenCV and no MediaPipe here: the records come from the made-up hands of palm_synthetic."""

import math
import random

import pytest
from andaaz import palm_frames
from andaaz.draft import build_draft
from andaaz.palm import PalmRatio, Range
from andaaz.palm_input import NotAFrame, frame_from_plain
from andaaz.saved_parts import PartTimes, SavedRecipe
from andaaz.utensil_links import Held
from checker_helpers import labelled_recipe
from palm_synthetic import HandMade, Mistakes, Phone, photo
from palm_synthetic import Held as Pose
from test_kitchen_set import BIG, SMALL

RICE = ("कुकर गरम करो", "दो कटोरी चावल डालो")


def draft_of(*sentences, **more):
    return build_draft(SavedRecipe(parts=labelled_recipe(*sentences), times=[PartTimes(1, 0.0, 90.0)]), **more)


# Which frames

def test_eight_frames_in_the_two_seconds_before_she_says_katori():
    draft = draft_of(*RICE)
    moments, left_out = palm_frames.katori_moments(draft.view, draft.lines)
    assert left_out == [] and len(moments) == 1
    moment = moments[0]
    said = draft.view.segments["P1S2"].words[1]
    assert said.text == "कटोरी" and moment.said_at == said.start and moment.segment_id == "P1S2"
    assert len(moment.times) == palm_frames.FRAMES_PER_KATORI
    assert moment.times[0] == pytest.approx(said.start - 2.0) and moment.times[-1] == pytest.approx(said.start)


def test_a_line_without_one_of_her_utensils_gets_no_frames():
    draft = draft_of("कुकर गरम करो", "दो चम्मच नमक डालो")  # a spoon is not a bowl in her grip
    assert palm_frames.katori_moments(draft.view, draft.lines) == ([], [])


def test_frames_never_start_before_the_recording():
    draft = draft_of("दो कटोरी चावल डालो")
    moment = palm_frames.katori_moments(draft.view, draft.lines)[0][0]
    assert min(moment.times) >= 0


def test_after_twelve_katori_lines_the_rest_are_listed_not_measured(monkeypatch):
    monkeypatch.setattr(palm_frames, "MOST_KATORI_LINES", 1)
    draft = draft_of("दो कटोरी चावल डालो", "एक कटोरी पानी डालो")
    moments, left_out = palm_frames.katori_moments(draft.view, draft.lines)
    assert len(moments) == 1 and len(left_out) == 1 and left_out[0] != moments[0].line_number


def test_the_whole_video_is_spread_by_length_and_skips_tiny_parts():
    times = palm_frames.whole_video_times({1: 300.0, 2: 100.0, 3: 2.0})
    assert set(times) == {1, 2} and len(times[1]) == 30 and len(times[2]) == 10
    assert all(palm_frames.EDGE_SECONDS <= at <= 300 - palm_frames.EDGE_SECONDS for at in times[1])
    assert palm_frames.whole_video_times({}) == {}


def test_a_frame_id_is_the_picture_tools_one_and_reads_back():
    from andaaz.frames import Shot
    from andaaz.picture_tools import frame_id

    assert palm_frames.frame_name(2, 12.25) == frame_id(2, Shot(12.25, "k", 100, 100)) == "F2T12250"
    assert palm_frames.frame_place("F2T12250") == (2, 12.25)
    for wrong in ("P1S2", "F2", "FxT1", "F2T", "2T100"):
        with pytest.raises(ValueError):
            palm_frames.frame_place(wrong)


def test_frames_are_cut_at_their_original_size_upright_and_never_saved():
    command = palm_frames.picture_command("ffmpeg", "raw.webm", 12.25)
    assert "-vf" not in command and "scale" not in " ".join(command)  # the clips step's are 480 wide
    assert command[command.index("-ss") + 1] == "12.250" and command.index("-ss") < command.index("-i")
    assert command[-1] == "-" and "png" in command and "-noautorotate" not in command


# Of two hands, hers

def hand_at(x, y, size=50):
    points = [[x, y + size] for _ in range(21)]
    points[5], points[17] = [x - size / 2, y], [x + size / 2, y]
    return points


def test_a_knuckle_outside_the_picture_or_under_the_other_hand_is_not_visible():
    assert palm_frames.knuckles_visible(hand_at(500, 500), [], 1080, 1920)
    assert not palm_frames.knuckles_visible(hand_at(10, 500), [], 1080, 1920)
    assert not palm_frames.knuckles_visible(hand_at(500, 1920), [], 1080, 1920)
    over_index = [[475 + 30 * math.cos(a), 500 + 30 * math.sin(a)] for a in range(21)]
    assert not palm_frames.knuckles_visible(hand_at(500, 500), [over_index], 1080, 1920)
    away = [[900 + 30 * math.cos(a), 1500 + 30 * math.sin(a)] for a in range(21)]
    assert palm_frames.knuckles_visible(hand_at(500, 500), [away], 1080, 1920)


def candidate(x, size=50, visible=True, rim_at=None):
    rim = None if rim_at is None else {"x": rim_at, "y": 500, "long_px": 200, "short_px": 150, "angle_deg": 0}
    return {"points": hand_at(x, 500, size), "depth_points": [[0, 0, 0]] * 21, "knuckles_visible": visible,
            "rim": rim}


def test_her_hand_is_the_one_with_knuckles_showing_then_a_rim_then_nearer_then_larger():
    showing, hidden = candidate(300), candidate(600, visible=False, rim_at=600)
    assert palm_frames.pick_hand([hidden, showing]) is showing
    with_rim, without = candidate(300, rim_at=320), candidate(600, size=90)
    assert palm_frames.pick_hand([without, with_rim]) is with_rim
    near, far = candidate(300, rim_at=310), candidate(600, rim_at=700)
    assert palm_frames.pick_hand([far, near]) is near
    small, large = candidate(300, size=40), candidate(600, size=80)
    assert palm_frames.pick_hand([small, large]) is large
    assert palm_frames.pick_hand([]) is None


# Records

FACE_ON = Pose()


def synthetic(name="F1T1000", seconds=1.0, rim_width=12.0, pose=FACE_ON, seed=0) -> dict:
    return photo(HandMade(), rim_width, Phone(), pose, Mistakes(), random.Random(seed), name, seconds)


def test_a_record_is_exactly_what_palm_input_says_and_is_read_back():
    made = synthetic()
    hand = {**made["hand"], "rim": made["rim"]}
    record = palm_frames.frame_record("F1T1000", 1080, 1920, 1.0004, True, hand)
    assert set(record) == {"name", "width", "height", "seconds", "focal_px", "sharp", "hand", "rim"}
    assert set(record["hand"]) == {"points", "depth_points", "knuckles_visible"}
    assert record["seconds"] == 1.0 and record["focal_px"] is None
    frame = frame_from_plain(record)
    assert frame.rim.long_px == pytest.approx(made["rim"]["long_px"], abs=0.05)


def test_no_hand_means_no_rim():
    record = palm_frames.frame_record("F1T0", 1080, 1920, 0.0, False, None)
    assert record["hand"] is None and record["rim"] is None


def test_a_record_that_does_not_fit_is_never_sent():
    made = synthetic()
    short = {**made["hand"], "points": made["hand"]["points"][:20], "rim": None}
    with pytest.raises(NotAFrame):
        palm_frames.frame_record("F1T0", 1080, 1920, 0.0, True, short)
    flat_rim = {**made["hand"], "rim": {**made["rim"], "short_px": made["rim"]["long_px"] * 2}}
    with pytest.raises(NotAFrame):
        palm_frames.frame_record("F1T0", 1080, 1920, 0.0, True, flat_rim)


# Reading the clips, and the hand-off

def clip_records(moment, rim_width=12.0, seed=0) -> dict:
    """The katori frames of one moment, and 8 more over the video with her palm facing the phone."""
    records = {}
    for number, at in enumerate(moment.times):
        name = palm_frames.frame_name(moment.part_number, at)
        records[name] = {**synthetic(name, at, rim_width, seed=seed + number), "name": name}
    for number in range(8):
        name = palm_frames.frame_name(moment.part_number, 50.0 + number)
        records[name] = {**synthetic(name, 50.0 + number, None, seed=100 + number), "name": name}
    return records


def test_a_clip_read_by_palm_py_becomes_held_for_its_line():
    draft = draft_of(*RICE)
    moments, _ = palm_frames.katori_moments(draft.view, draft.lines)
    readings = palm_frames.read_all(moments, clip_records(moments[0]))
    assert readings.learned_shape
    assert [one.line_number for one in readings.held] == [moments[0].line_number]
    palms = readings.held[0].ratio.palms
    assert palms.low < 12.0 / 8.0 < palms.high  # 12 cm in an 8 cm palm, as a range, never one number
    saved = palm_frames.readings_to_saved(readings, [])
    assert saved["clips"][0]["problem"] is None and len(saved["frames"]) == 16


def test_without_her_palm_facing_the_phone_nothing_is_held():
    draft = draft_of(*RICE)
    moments, _ = palm_frames.katori_moments(draft.view, draft.lines)
    records = {name: record for name, record in clip_records(moments[0]).items() if record["rim"]}
    turned = {name: {**record, "hand": {**record["hand"], "knuckles_visible": False}}
              for name, record in records.items()}
    readings = palm_frames.read_all(moments, turned)
    assert readings.held == () and not readings.learned_shape
    assert palm_frames.readings_to_saved(readings, [])["clips"][0]["problem"] == "hand_never_face_on"


def test_held_goes_to_meta_and_back_only_for_the_same_attempt():
    held = (Held(1002, PalmRatio(Range(1.4, 1.6), 0.03, True)),)
    saved = palm_frames.held_to_saved(held)
    assert all(isinstance(row[key], str) for row in saved for key in ("low", "high", "shape_doubt"))
    meta = {"finish_attempt": 2, "palm_attempt": 2, "palm_held": saved}
    assert palm_frames.held_from_meta(meta) == held
    assert palm_frames.held_from_meta({**meta, "palm_attempt": 1}) == ()
    assert palm_frames.held_from_meta({"finish_attempt": 2}) == ()


def test_held_reaches_the_utensil_link_in_build_draft():
    """The other end is S15's (utensil_links.group): here only that it arrives."""
    draft = draft_of(*RICE)
    moments, _ = palm_frames.katori_moments(draft.view, draft.lines)
    readings = palm_frames.read_all(moments, clip_records(moments[0]))
    meta = {"finish_attempt": 1, "palm_attempt": 1, "palm_held": palm_frames.held_to_saved(readings.held)}
    from andaaz.cook_memory import CookMemory

    memory = CookMemory(kitchen=(BIG, SMALL))
    before = draft_of(*RICE, memory=memory).utensils[0]
    after = draft_of(*RICE, memory=memory, held=palm_frames.held_from_meta(meta)).utensils[0]
    assert before.palm is None and after.palm is not None
