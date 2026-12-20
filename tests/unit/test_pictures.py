"""S13: moments to cut, the quality filter, picking the done frame, and the five evidence levels."""

import dataclasses
import itertools

import pytest
from andaaz import frames
from andaaz.checker.view import RecipeView
from andaaz.done_moment import DoneMoment
from andaaz.frames import Shot, Why
from andaaz.pictures import (
    CARD_WORDS,
    Choice,
    CuePicture,
    Evidence,
    Shelf,
    aise_pictures,
    check_pictures,
    evidence_of,
    for_publishing,
    pick_pictures,
    picture_to_saved,
)
from andaaz.state import work_out
from checker_helpers import part_of
from test_done_moment import CUE, MASALA, add, unlabelled

SHARP, DARK, FLAT = (200.0, 100.0), (10.0, 100.0), (100.0, 1.0)


def shot(time, quality=SHARP, part=1):
    return Shot(time, f"frames/r/part-{part:02d}/t{round(time * 1000):07d}.jpg", *quality)


def recipe(*rows):
    part = part_of(MASALA, CUE, *rows)
    view = RecipeView([part])
    return part, view, work_out(view).done_moments


PULAO = (add("ab paani daalo", 2),)
CONFIRMED = (unlabelled("abhi nahi hua"), unlabelled("haan tel chhod diya"), *PULAO)


def test_a_visit_cue_and_step_each_get_frames_before_them_and_the_end_of_the_part_too():
    part, _, _ = recipe(*CONFIRMED)
    found = {m.segment_id: m for m in frames.moments_in(part, 90.0)}
    assert found["P1S2"].why is Why.CUE and found["P1S3"].why is Why.VISIT
    assert found["P1S3"].verdict == "not_yet" and found["P1S3"].clip is None
    assert found["P1S4"].verdict == "done" and found["P1S4"].clip is not None
    assert found["P1S1"].why is Why.STEP and found["P1S5"].why is Why.STEP
    assert found["P1END"].why is Why.END
    # The oil leaves before she says so: the frames start well before the line
    assert found["P1S4"].frame_times[0] < found["P1S4"].start - 4


def test_her_done_clip_is_three_seconds_ending_with_her_sentence_and_never_outside_the_file():
    assert frames.clip_window(40.9, 3.0, 90.0) == (37.9, 40.9)
    assert frames.clip_window(95.0, 3.0, 90.0) == (87.0, 90.0)  # a cue at the very end: the last 3 s
    assert frames.clip_window(1.0, 3.0, 90.0) == (0.0, 3.0)
    assert frames.clip_window(2.0, 3.0, 2.0) == (0.0, 2.0)  # a file shorter than a clip


def test_frames_are_cut_once_per_half_second_and_visits_win_when_there_are_too_many():
    part, _, _ = recipe(*CONFIRMED)
    moments = frames.moments_in(part, 90.0)
    times = frames.frame_times(moments)
    assert times == sorted(times)
    assert all(b - a >= frames.SAME_FRAME_S for a, b in itertools.pairwise(times))
    few = frames.frame_times(moments, most=10)
    visit = next(m for m in moments if m.segment_id == "P1S4")
    assert len(few) == 10 and set(visit.frame_times[:3]) & set(few)


def test_frames_of_a_part_end_inside_the_file():
    part, _, _ = recipe(*CONFIRMED)
    assert max(frames.frame_times(frames.moments_in(part, 52.0))) < 52.0


def test_aise_gets_a_two_second_clip_and_4_frames():
    part = part_of(("kadhai mein masala daalo", MASALA[1]), ("aisa hona chahiye", {
        "type": "texture_target", "cue_words": [1, 2, 3], "texture_family": "none"}))
    aise = next(m for m in frames.moments_in(part, 60.0) if m.why is Why.AISE)
    assert len(aise.frame_times) == 4 and aise.clip[1] - aise.clip[0] <= 2.0 + 1e-6


def test_the_quality_filter_drops_dark_and_blurry_frames():
    side = frames.QUALITY_SIDE
    bright_edges = bytes(255 if (x + y) % 2 else 0 for y in range(side) for x in range(side))
    assert frames.brightness_and_sharpness(bright_edges)[1] > frames.MIN_SHARPNESS
    dark = bytes([5]) * (side * side)
    flat = bytes([128]) * (side * side)
    assert frames.brightness_and_sharpness(dark)[0] < frames.MIN_BRIGHTNESS
    assert frames.brightness_and_sharpness(flat)[1] == 0.0
    assert [s.usable for s in (shot(1), shot(1, DARK), shot(1, FLAT))] == [True, False, False]
    with pytest.raises(ValueError):
        frames.brightness_and_sharpness(b"xx")


def test_ffmpeg_commands_seek_before_the_input_and_make_h264_mp4():
    seek = frames.frame_command("ff", "in.webm", "out.jpg", 12.5)
    assert seek.index("-ss") < seek.index("-i")  # no decoding up to the moment
    clip = frames.clip_command("ff", "in.mov", "o.mp4", 10.0, 13.0)
    assert "libx264" in clip and "+faststart" in clip and "-an" not in clip
    assert "-an" in frames.clip_command("ff", "in.mov", "o.mp4", 10.0, 14.0, with_sound=False)
    assert frames.clock_in_file(10.0, 600.0) == 610.0


def test_a_recording_with_no_picture_is_audio_only():
    assert not frames.has_video("  Stream #0:0: Audio: opus, 48000 Hz")
    assert frames.has_video("  Stream #0:0: Video: vp8, yuv420p, 1080x1920\n  Stream #0:1: Audio: opus")
    assert not frames.has_video("  Stream #0:1: Video: mjpeg (attached pic)")


def _shelf(*times, part=1, clips=None, quality=SHARP):
    shelf = Shelf(shots={part: [shot(t, quality, part) for t in times]})
    shelf.clips = clips or {}
    return shelf


def test_without_a_model_the_sharpest_frame_inside_her_moment_is_taken_and_marked_as_code():
    _, view, done = recipe(*CONFIRMED)
    assert done[0].how == "confirmation"
    sharp = dataclasses.replace(shot(39.0), sharpness=900.0)
    shelf = Shelf(shots={1: [shot(20.0), sharp, shot(35.0), shot(80.0)]})
    (picture,) = pick_pictures(view, done, shelf)
    assert picture.done_frame == sharp.key and picture.chosen_by == "code"
    assert "not looked at" in picture.reason and picture.evidence is Evidence.HER_FRAMES
    assert picture.looked_at == 0
    assert check_pictures(view, done, [picture]) == []


def test_frames_outside_the_confirmed_moment_are_never_used():
    _, view, done = recipe(*CONFIRMED)
    shelf = _shelf(10.0, 20.0, 50.0, 80.0)  # she confirmed at 40
    (picture,) = pick_pictures(view, done, shelf)
    assert picture.done_frame is None and picture.evidence is Evidence.WORDS_ONLY
    assert picture.reason == "no usable frame"
    forged = dataclasses.replace(picture, done_frame="k", done_time=60.0, done_part=1, reason="x",
                                 evidence=Evidence.HER_FRAMES)
    assert [i.rule for i in check_pictures(view, done, [forged])] == ["picture_inside_her_moment"]


def test_dark_and_blurry_frames_leave_no_clear_picture_and_her_words_stand():
    _, view, done = recipe(*CONFIRMED)
    for quality in (DARK, FLAT):
        (picture,) = pick_pictures(view, done, _shelf(36.0, 38.0, 40.0, quality=quality))
        assert picture.evidence is Evidence.WORDS_ONLY and picture.done_frame is None


def test_her_clip_is_the_top_level_and_the_strip_has_start_and_not_yet_pictures():
    _, view, done = recipe(*CONFIRMED)
    shelf = _shelf(20.0, 29.0, 36.0, 39.0, clips={"P1S4": "clips/r/her/c.mp4"})
    (picture,) = pick_pictures(view, done, shelf)
    assert picture.evidence is Evidence.HER_CLIP and picture.clip == "clips/r/her/c.mp4"
    assert picture.start_frame.endswith("t0020000.jpg")
    assert [k.rsplit("/", 1)[1] for k in picture.visit_frames] == ["t0029000.jpg"]
    assert CARD_WORDS[picture.evidence] == picture.card_words == "Her pan, clip with sound"


def test_the_end_of_the_video_never_gets_a_done_frame_and_the_done_moment_is_not_moved():
    _, view, done = recipe(unlabelled("abhi nahi hua"))
    assert done[0].how == "end_of_video"
    (picture,) = pick_pictures(view, done, _shelf(30.0, 31.0, 32.0))
    assert picture.done_frame is None and picture.reason == "not shown being completed"
    assert picture.evidence is Evidence.WORDS_ONLY


def test_a_frame_must_come_from_the_part_of_the_confirmation():
    _, view, done = recipe(*CONFIRMED)
    shelf = Shelf(shots={2: [shot(39.0, part=2)]})
    (picture,) = pick_pictures(view, done, shelf)
    assert picture.done_frame is None


class Looker:
    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    def __call__(self, words, shots):
        self.seen.append([s.time for s in shots])
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_a_model_sees_at_most_three_frames_a_call_and_two_calls_a_cue():
    _, view, done = recipe(*CONFIRMED)
    shelf = _shelf(32.0, 33.0, 34.0, 35.0, 36.0, 37.0, 38.0, 39.0)
    looker = Looker(Choice(None, "steam on all three"), Choice(None, "a hand in the way"))
    (picture,) = pick_pictures(view, done, shelf, looker)
    assert [len(group) for group in looker.seen] == [3, 3] and picture.looked_at == 2
    assert picture.done_frame is None and picture.reason == "no clear picture"


def test_the_second_call_is_made_only_when_the_first_found_none():
    _, view, done = recipe(*CONFIRMED)
    shelf = _shelf(32.0, 33.0, 34.0, 35.0, 36.0, 37.0, 38.0, 39.0)
    looker = Looker(Choice(1, "oil visible at the edges"))
    (picture,) = pick_pictures(view, done, shelf, looker)
    assert picture.looked_at == 1 and picture.chosen_by == "model"
    assert picture.reason == "oil visible at the edges" and picture.done_time == 38.0


def test_a_model_that_fails_or_answers_out_of_range_is_no_clear_picture_not_a_failure():
    _, view, done = recipe(*CONFIRMED)
    shelf = _shelf(36.0, 38.0, 39.0)
    for answer in (RuntimeError("down"), Choice(7, "nonsense")):
        (picture,) = pick_pictures(view, done, shelf, Looker(answer, answer))
        assert picture.done_frame is None and picture.evidence is Evidence.WORDS_ONLY


def test_the_kept_copy_is_what_the_picture_points_at():
    _, view, done = recipe(*CONFIRMED)
    (picture,) = pick_pictures(view, done, _shelf(39.0), keep=lambda key: key.replace("frames/", "clips/"))
    assert picture.done_frame.startswith("clips/")


def test_each_level_needs_what_it_names():
    _, view, done = recipe(*CONFIRMED)
    cue = "P1S2"
    assert evidence_of(CuePicture(cue, Evidence.WORDS_ONLY)) is Evidence.WORDS_ONLY
    assert evidence_of(CuePicture(cue, Evidence.WORDS_ONLY, photo="p")) is Evidence.HER_PHOTO
    # No library photos exist yet: an example that is not in the library is never level 4
    assert evidence_of(CuePicture(cue, Evidence.WORDS_ONLY, example="tel-chhodna")) is Evidence.WORDS_ONLY
    lying = CuePicture(cue, Evidence.HER_CLIP)
    assert [i.rule for i in check_pictures(view, done, [lying])] == ["picture_level_fits"]
    unknown_example = CuePicture(cue, Evidence.WORDS_ONLY, example="from-the-web")
    assert "picture_example_exists" in [i.rule for i in check_pictures(view, done, [unknown_example])]
    assert CARD_WORDS[Evidence.LIBRARY_EXAMPLE] == "Example, not her pan"


def test_a_cue_with_no_record_is_words_only_and_a_picture_for_no_cue_is_refused():
    _, view, done = recipe(*CONFIRMED)
    assert check_pictures(view, done, []) == []
    stray = CuePicture("P1S5", Evidence.WORDS_ONLY)
    assert [i.rule for i in check_pictures(view, done, [stray])] == ["picture_for_a_real_cue"]


def test_a_chosen_frame_keeps_its_reason_and_two_looks_are_the_most():
    _, view, done = recipe(*CONFIRMED)
    base = CuePicture("P1S2", Evidence.HER_FRAMES, done_frame="k", done_time=39.0, done_part=1)
    assert [i.rule for i in check_pictures(view, done, [base])] == ["picture_has_a_reason"]
    greedy = dataclasses.replace(base, reason="x", looked_at=3)
    assert [i.rule for i in check_pictures(view, done, [greedy])] == ["picture_two_looks_at_most"]


def test_the_done_moment_record_is_untouched_by_picking():
    _, view, done = recipe(*CONFIRMED)
    before = [dataclasses.asdict(d) if isinstance(d, DoneMoment) else d for d in done]
    pick_pictures(view, done, _shelf(39.0))
    assert [dataclasses.asdict(d) for d in done] == before


def test_the_published_recipe_names_a_level_for_every_look_cue_and_drops_what_fails_its_check():
    _, view, done = recipe(*CONFIRMED)
    nothing = for_publishing(view, done, None)
    assert [(c["evidence"], c["card_words"]) for c in nothing["cues"]] == [("words_only", "No picture")]
    assert nothing["cues"][0]["her_words"] == "jab tak tel na chhode bhuno"
    (good,) = pick_pictures(view, done, _shelf(39.0, clips={"P1S4": "clips/r/her/c.mp4"}))
    kept = for_publishing(view, done, {"cues": [picture_to_saved(good)]})
    assert kept["cues"][0]["card_words"] == "Her pan, clip with sound" and kept["dropped"] == []
    forged = dataclasses.replace(good, done_time=70.0)
    dropped = for_publishing(view, done, {"cues": [picture_to_saved(forged)]})
    assert dropped["dropped"] == ["picture_inside_her_moment"] and dropped["cues"][0]["evidence"] == "words_only"


def test_every_aise_line_ends_with_her_clip_her_answer_or_an_open_question():
    from andaaz.checker.report import check_part
    from andaaz.checker.view import CheckSettings, LabelledPart
    from andaaz.texture import texture_on_card
    part = part_of(MASALA, ("aisa hona chahiye", {"type": "texture_target", "cue_words": [1, 2, 3],
                                                    "texture_family": "none"}))

    def asked(settings):
        return "aise_needs_an_answer" in [i.rule for i in check_part(LabelledPart(1, part.segments, part.labels), settings).questions]

    assert asked(CheckSettings())  # nothing yet: an open question
    assert not asked(CheckSettings(aise_clips=frozenset({"P1S2"})))  # her clip
    assert not asked(CheckSettings(texture_answers={"P1S2": "soft"}))  # her answer
    view = RecipeView([part], CheckSettings(aise_clips=frozenset({"P1S2"})))
    assert texture_on_card(view, "P1S2") == "like this (her clip)"
    assert texture_on_card(RecipeView([part]), "P1S2") is None  # never a bare "like this"
    assert texture_on_card(RecipeView([part]), "P1S2", "soft") == "soft"


def test_aise_gets_its_frame_and_clip_only_when_a_clear_frame_exists():
    part = part_of(MASALA, ("aisa hona chahiye", {"type": "texture_target", "cue_words": [1, 2, 3],
                                                    "texture_family": "none"}))
    view = RecipeView([part])
    moment = next(m for m in frames.moments_in(part, 60.0) if m.why is Why.AISE)
    inside = moment.frame_times[1]
    clear = Shelf(shots={1: [shot(inside, part=1)]}, moments=[moment], aise_clips={"P1S2": "clips/r/her/a.mp4"})
    found = aise_pictures(view, clear)
    assert found["P1S2"].clip == "clips/r/her/a.mp4" and found["P1S2"].evidence is Evidence.HER_CLIP
    poor = Shelf(shots={1: [shot(inside, FLAT, part=1)]}, moments=[moment], aise_clips={"P1S2": "clips/r/her/a.mp4"})
    assert aise_pictures(view, poor) == {}  # all poor: no clear picture, and the question stays


def test_a_sensitive_ingredient_gets_her_own_clip_and_a_plain_one_does_not():
    part, _, _ = recipe(add("ek chutki hing daalo", 3), add("ab paani daalo", 2))
    found = {m.segment_id: m for m in frames.moments_in(part, 90.0) if m.why is Why.SENSITIVE}
    assert set(found) == {"P1S3"}  # hing, not water
    start, end = found["P1S3"].clip
    assert 3.0 <= end - start <= frames.SENSITIVE_MOST_S
    assert end >= found["P1S3"].end  # her whole sentence, with the amount, is inside
    assert found["P1S3"].frame_times == ()  # a clip only: no frames are cut for it


def test_salt_and_chilli_get_a_clip_too_because_a_part_cannot_know_the_dish():
    part, _, _ = recipe(add("thoda namak daalo", 2), add("ek mirch daalo", 2))
    assert {m.segment_id for m in frames.moments_in(part, 90.0) if m.why is Why.SENSITIVE} == {"P1S3", "P1S4"}
