"""The agent's three picture tools (find_frames, look_at_frame, compare_frames), on the frames the
clips step cut. Plain data in and out, as in schemas/agent_tools.json.

Limits kept here, by code, whatever the model asks for:
- frames come only from the line's own part, and only usable ones (not dark, not blurry);
- compare_frames takes only frames inside the moment she confirmed for that cue, never moves it,
  shows a model at most 3 at a time and is called at most twice for a cue;
- look_at_frame is for a frame the agent already holds, at most 3 times a run;
- with no picture model (VISION=off) compare_frames still answers: the sharpest frame by code, said
  to be so, and look_at_frame says that nobody can look.
"""

from collections.abc import Callable, Sequence

from andaaz.done_moment import DoneMoment
from andaaz.frames import Shot
from andaaz.pictures import (
    MOST_COMPARISONS,
    MOST_IMAGES,
    Chooser,
    Shelf,
    candidates_for,
    choose_by_code,
    is_look_cue,
)
from andaaz.view import RecipeView

MOST_FRAMES_LISTED = 8
MOST_SECONDS_AROUND = 12.0
MOST_LOOKS_A_RUN = 3


class PictureRefused(ValueError):
    """The call cannot be done. The message never holds her words."""


def frame_id(part_number: int, shot: Shot) -> str:
    return f"F{part_number}T{round(shot.time * 1000)}"


class PictureBox:
    def __init__(self, shelf: Shelf, chooser: Chooser | None = None,
                 looker: Callable[[bytes], dict] | None = None,
                 read_picture: Callable[[str], bytes] | None = None):
        """chooser and looker are None when the picture model is off."""
        self.shelf, self.chooser, self.looker, self.read_picture = shelf, chooser, looker, read_picture
        self._by_id = {frame_id(part, shot): (part, shot)
                       for part, shots in shelf.shots.items() for shot in shots}
        self.comparisons: dict[str, int] = {}
        self.looks = 0
        self.chosen: dict[str, tuple[Shot, str]] = {}  # cue -> (frame, reason), for the run to save

    def _shot(self, frame: str) -> tuple[int, Shot]:
        if frame not in self._by_id:
            raise PictureRefused("there is no such frame")
        return self._by_id[frame]

    def find_frames(self, view: RecipeView, line: str, seconds_before: float, seconds_after: float,
                    most: int) -> dict:
        segment = view.segments.get(line)
        if segment is None:
            raise PictureRefused("there is no such line")
        if not (0 <= seconds_before <= MOST_SECONDS_AROUND and 0 <= seconds_after <= MOST_SECONDS_AROUND):
            raise PictureRefused(f"look at most {MOST_SECONDS_AROUND:.0f} seconds around a line")
        if not 1 <= most <= MOST_FRAMES_LISTED:
            raise PictureRefused(f"ask for 1 to {MOST_FRAMES_LISTED} frames")
        first, last = segment.start - seconds_before, segment.end + seconds_after
        found = [shot for shot in self.shelf.shots.get(segment.part_number, ())
                 if first <= shot.time <= last and shot.usable]
        found.sort(key=lambda shot: abs(shot.time - segment.start))
        return {"frames": [{"frame": frame_id(segment.part_number, shot), "part": segment.part_number,
                            "time": shot.time} for shot in sorted(found[:most], key=lambda s: s.time)],
                "not_usable_dropped": sum(1 for shot in self.shelf.shots.get(segment.part_number, ())
                                          if first <= shot.time <= last and not shot.usable)}

    def look_at_frame(self, frame: str) -> dict:
        part, shot = self._shot(frame)
        if self.looker is None or self.read_picture is None:
            raise PictureRefused("the picture model is off, so nobody can look at it")
        if self.looks >= MOST_LOOKS_A_RUN:
            raise PictureRefused(f"a run looks at {MOST_LOOKS_A_RUN} frames at most")
        self.looks += 1
        return {**self.looker(self.read_picture(shot.key)), "frame": frame, "part": part}

    def compare_frames(self, view: RecipeView, done_moments: Sequence[DoneMoment], cue_line: str,
                       frames: list[str]) -> dict:
        done = next((moment for moment in done_moments if moment.cue_segment == cue_line), None)
        if done is None or not is_look_cue(view, cue_line):
            raise PictureRefused("this line is not a cue to look for")
        if done.how == "end_of_video":
            raise PictureRefused("she never said it was done, so there is no moment to pick from")
        if not 1 <= len(frames) <= MOST_IMAGES:
            raise PictureRefused(f"compare 1 to {MOST_IMAGES} frames at a time")
        if self.comparisons.get(cue_line, 0) >= MOST_COMPARISONS:
            raise PictureRefused(f"a cue is compared {MOST_COMPARISONS} times at most")
        part_of_done = view.segments[done.done_segment or done.cue_segment].part_number
        allowed = {shot.key for shot in candidates_for(done, self.shelf.shots.get(part_of_done, ()))}
        shots = []
        for frame in frames:
            part, shot = self._shot(frame)
            if part != part_of_done or shot.key not in allowed:
                raise PictureRefused("a frame is outside the moment she confirmed")
            shots.append(shot)
        words = view.segments[cue_line].text
        if self.chooser is None:
            choice, looked_by = choose_by_code(words, shots), "code"
        else:
            self.comparisons[cue_line] = self.comparisons.get(cue_line, 0) + 1
            try:
                choice, looked_by = self.chooser(words, shots), "model"
            except Exception:  # noqa: BLE001 - a failed look is "no clear picture"
                choice, looked_by = None, "model"
        if choice is None or choice.position is None or not 0 <= choice.position < len(shots):
            return {"frame": None, "reason": "no clear picture", "looked_by": looked_by}
        self.chosen[cue_line] = (shots[choice.position], choice.reason)
        return {"frame": frames[choice.position], "reason": choice.reason, "looked_by": looked_by}
