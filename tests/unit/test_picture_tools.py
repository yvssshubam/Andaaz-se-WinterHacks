"""S13: the three picture tools of the agent, through the Toolbox."""

import pytest
from andaaz.agent.tools import RecipeNow, Toolbox, ToolRefused
from andaaz.frames import Shot
from andaaz.picture_tools import PictureBox, frame_id
from andaaz.pictures import Choice, Shelf
from andaaz.saved_parts import SavedRecipe
from checker_helpers import part_of
from test_done_moment import CUE, MASALA, add, unlabelled

PART = part_of(MASALA, CUE, unlabelled("abhi nahi hua"), unlabelled("haan tel chhod diya"),
               add("ab paani daalo", 2))


def shot(time, sharp=200.0, bright=100.0):
    return Shot(time, f"frames/r/part-01/t{round(time * 1000):07d}.jpg", bright, sharp)


def fid(time):
    return frame_id(1, shot(time))


def box_with(*shots, chooser=None, looker=None):
    shelf = Shelf(shots={1: list(shots)})
    return Toolbox(RecipeNow(SavedRecipe(parts=[PART]), "r1"),
                   pictures=PictureBox(shelf, chooser, looker, lambda key: b"jpeg"))


def test_without_pictures_the_tools_say_so():
    box = Toolbox(RecipeNow(SavedRecipe(parts=[PART]), "r1"))
    with pytest.raises(ToolRefused, match="no pictures"):
        box.call("find_frames", {"line": "P1S4", "seconds_before": 5, "seconds_after": 1, "most": 3})


def test_find_frames_lists_usable_frames_of_the_lines_own_part_nearest_first_and_counts_the_dropped():
    box = box_with(shot(36.0), shot(38.0), shot(39.0, sharp=2.0), shot(80.0))
    found = box.call("find_frames", {"line": "P1S4", "seconds_before": 5, "seconds_after": 1, "most": 8})
    assert [row["time"] for row in found["frames"]] == [36.0, 38.0]
    assert found["not_usable_dropped"] == 1
    assert found["frames"][0]["frame"] == fid(36.0)


@pytest.mark.parametrize("arguments", [
    {"line": "P9S9", "seconds_before": 5, "seconds_after": 1, "most": 3},
    {"line": "P1S4", "seconds_before": 99, "seconds_after": 1, "most": 3},
    {"line": "P1S4", "seconds_before": 5, "seconds_after": 1, "most": 30},
])
def test_find_frames_refuses_odd_windows(arguments):
    with pytest.raises(ToolRefused):
        box_with(shot(36.0)).call("find_frames", arguments)


def test_compare_without_a_model_gives_the_code_choice_and_says_so():
    box = box_with(shot(36.0, sharp=100.0), shot(38.0, sharp=500.0))
    answer = box.call("compare_frames", {"cue_line": "P1S2", "frames": [fid(36.0), fid(38.0)]})
    assert answer["frame"] == fid(38.0) and answer["looked_by"] == "code"
    assert "not looked at" in answer["reason"]
    assert box.now.recipe_id == "r1"


def test_compare_uses_the_model_at_most_twice_for_a_cue_and_three_frames_a_time():
    seen = []

    def chooser(words, shots):
        seen.append(len(shots))
        return Choice(None, "steam")

    box = box_with(shot(35.0), shot(36.0), shot(37.0), shot(38.0), chooser=chooser)
    frames = [fid(t) for t in (35.0, 36.0, 37.0)]
    assert box.call("compare_frames", {"cue_line": "P1S2", "frames": frames})["frame"] is None
    assert box.call("compare_frames", {"cue_line": "P1S2", "frames": frames})["reason"] == "no clear picture"
    with pytest.raises(ToolRefused, match="2 times at most"):
        box.call("compare_frames", {"cue_line": "P1S2", "frames": frames})
    with pytest.raises(ToolRefused, match="1 to 3"):
        box.call("compare_frames", {"cue_line": "P1S2", "frames": [fid(t) for t in (35.0, 36.0, 37.0, 38.0)]})
    assert seen == [3, 3]


def test_compare_only_takes_frames_inside_the_moment_she_confirmed():
    box = box_with(shot(10.0), shot(38.0))
    with pytest.raises(ToolRefused, match="outside the moment"):
        box.call("compare_frames", {"cue_line": "P1S2", "frames": [fid(10.0)]})
    with pytest.raises(ToolRefused, match="no such frame"):
        box.call("compare_frames", {"cue_line": "P1S2", "frames": ["F1T1"]})
    with pytest.raises(ToolRefused, match="not a cue"):
        box.call("compare_frames", {"cue_line": "P1S4", "frames": [fid(38.0)]})


def test_a_failing_model_is_no_clear_picture_and_the_winner_is_kept_for_the_run():
    def broken(words, shots):
        raise RuntimeError("down")

    box = box_with(shot(38.0), chooser=broken)
    assert box.call("compare_frames", {"cue_line": "P1S2", "frames": [fid(38.0)]})["frame"] is None
    good = box_with(shot(38.0), chooser=lambda words, shots: Choice(0, "oil at the edge"))
    assert good.call("compare_frames", {"cue_line": "P1S2", "frames": [fid(38.0)]})["frame"] == fid(38.0)
    assert good.pictures.chosen["P1S2"][1] == "oil at the edge"


def test_look_at_frame_needs_a_model_and_is_limited_to_three_looks():
    with pytest.raises(ToolRefused, match="model is off"):
        box_with(shot(38.0)).call("look_at_frame", {"frame": fid(38.0)})
    box = box_with(shot(38.0), looker=lambda picture: {"pan_visible": True, "blocked_by": "nothing", "sees": "oil"})
    for _ in range(3):
        assert box.call("look_at_frame", {"frame": fid(38.0)})["pan_visible"] is True
    with pytest.raises(ToolRefused, match="3 frames at most"):
        box.call("look_at_frame", {"frame": fid(38.0)})
