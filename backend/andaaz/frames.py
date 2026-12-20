"""Frames and clips from her recording (measuring doc, "Cutting frames and clips").

Pure functions: which moments of a part get pictures, at which seconds, the ffmpeg commands, and the
code filter that drops blurry and dark frames. Running ffmpeg is the clips Lambda's work.

A moment is a labelled time: a line that opens a cue ("jab tak tel na chhode"), a visit ("abhi nahi
hua", "haan, ho gaya"), a step, "aise", or the end of the part. Frames are cut BEFORE the line and
inside it, because she says "tel chhod diya" after the oil has left. Times are seconds inside the
part's own file; on a whole upload cut into pieces, add the piece's offset_seconds to seek in the
original (clock_in_file).
"""

from dataclasses import dataclass
from enum import StrEnum

from andaaz import sensitive, texture
from andaaz.contracts import ReadingStatus, SegmentType
from andaaz.done_moment import Verdict, classify
from andaaz.view import CLIP_LEAD_S, LabelledPart, RecipeView

CLIP_SECONDS = 3.0  # her clip for a done moment (the doc: a 3-second clip with sound)
AISE_CLIP_SECONDS = 2.0
SENSITIVE_TAIL_S = 0.5  # the clip runs a little past her sentence, so the amount is not cut off
SENSITIVE_MOST_S = 6.0
DOUBTED = frozenset({ReadingStatus.SUSPECT, ReadingStatus.UNPARSED})
LOOP_MIN_SECONDS, LOOP_MAX_SECONDS = 4.0, 8.0
FRAMES_BEFORE_A_VISIT_S = 6.0
FRAMES_BEFORE_A_STEP_S = 4.0
MOST_FRAMES_PER_PART = 240  # keeps one part under about 6 MB in frames/
SAME_FRAME_S = 0.5  # two moments that want the same second share one frame
FRAME_WIDTH = 480  # portrait phone video is scaled to this width: enough to see oil, small to send

# A frame is dropped when it is this dark or this flat (code, never a model)
MIN_BRIGHTNESS = 40.0  # mean of a 0 to 255 grey picture
MIN_SHARPNESS = 25.0  # variance of the Laplacian of the grey picture
QUALITY_SIDE = 64  # the grey picture the quality is measured on, in pixels


class Why(StrEnum):
    CUE = "cue"  # she says what to look for: the start frame
    VISIT = "visit"  # she looks at the pan: not yet, done, or a check
    STEP = "step"  # something she does, a candidate for the "next action" done moment
    AISE = "aise"  # "aisa hona chahiye": the picture is her target
    END = "end"  # the last seconds of the part: a cue that never closed
    SENSITIVE = "sensitive"  # a pinch of baking soda, salt in a sweet: her own clip of how much (rule 9)
    UNCLEAR_AMOUNT = "unclear_amount"  # misheard or not certain: the card has no number, only her clip (rule 15)


@dataclass(frozen=True)
class Moment:
    segment_id: str  # full id, "P1S12"; "P1END" for the end of the part
    why: Why
    verdict: str | None  # for a visit: not_yet, done or check
    start: float
    end: float
    frame_times: tuple[float, ...]
    clip: tuple[float, float] | None = None  # her own clip, seconds in the part


@dataclass(frozen=True)
class Shot:
    """One frame that was cut. usable is decided by code from its brightness and sharpness."""

    time: float
    key: str
    brightness: float
    sharpness: float

    @property
    def usable(self) -> bool:
        return self.brightness >= MIN_BRIGHTNESS and self.sharpness >= MIN_SHARPNESS


def spread(first: float, last: float, count: int) -> tuple[float, ...]:
    if count <= 1 or last <= first:
        return (round(last, 2),)
    step = (last - first) / (count - 1)
    return tuple(round(first + step * index, 2) for index in range(count))


def clip_window(wanted_end: float, length: float, total_seconds: float) -> tuple[float, float]:
    """The clip ends where she finishes the line. At the very end of the video it is the last
    seconds, and a clip never runs outside the file."""
    end = min(max(wanted_end, 0.0), total_seconds)
    start = max(0.0, end - length)
    if end - start < length and total_seconds >= length:  # too close to the start: go forward
        start, end = 0.0, length
    return round(start, 2), round(end, 2)


def moments_in(part: LabelledPart, total_seconds: float) -> list[Moment]:
    """Every labelled moment of one part that wants pictures. Nothing is decided here about which
    frame is the done frame: that waits for the whole recipe (pictures.py)."""
    view = RecipeView([part])
    found: list[Moment] = []
    for full_id in view.ids:
        segment, label = view.segments[full_id], view.trusted.get(full_id)
        start, end = max(0.0, segment.start), min(segment.end, total_seconds)
        verdict = classify(view.keys(full_id))
        if verdict:
            first = max(0.0, start - FRAMES_BEFORE_A_VISIT_S)
            clip = clip_window(end, CLIP_SECONDS, total_seconds) if verdict == Verdict.DONE else None
            found.append(Moment(full_id, Why.VISIT, verdict, start, end, spread(first, end, 8), clip))
        elif label is not None and label.type is SegmentType.DONE_WHEN_CUE:
            found.append(Moment(full_id, Why.CUE, None, start, end, spread(start, min(end, start + 1.0), 2)))
        elif label is not None and label.type is SegmentType.TEXTURE_TARGET and label.cue_words \
                and texture.is_bare_aise(view, full_id, label):
            first = max(0.0, start - CLIP_LEAD_S / 3)
            last = min(total_seconds, first + AISE_CLIP_SECONDS)
            found.append(Moment(full_id, Why.AISE, None, start, end, spread(first, last, 4),
                                (round(first, 2), round(last, 2))))
        elif label is not None and label.type in {SegmentType.STEP, SegmentType.INGREDIENT_AMOUNT}:
            first = max(0.0, start - FRAMES_BEFORE_A_STEP_S)
            found.append(Moment(full_id, Why.STEP, None, start, end, spread(first, start, 3)))
        why = _why_her_amount_is_kept(view, full_id, label) if label is not None else None
        if why is not None and total_seconds > 0:
            found.append(Moment(full_id, why, None, start, end, (),
                                clip_window(end + SENSITIVE_TAIL_S, _sensitive_clip_seconds(start, end),
                                            total_seconds)))
    if total_seconds > 0:
        last_seconds = max(0.0, total_seconds - CLIP_SECONDS)
        found.append(Moment(f"P{part.part_number}END", Why.END, None, last_seconds, total_seconds,
                            spread(last_seconds, total_seconds - 0.1, 4),
                            clip_window(total_seconds, CLIP_SECONDS, total_seconds)))
    return found


def _says_a_sensitive_ingredient(view: RecipeView, full_id: str, label) -> bool:
    """The part cannot know the dish yet, so any ingredient that is sensitive in some dish gets her clip.
    The card shows it only for the lines the whole recipe finds sensitive."""
    return any(sensitive.could_be_sensitive(view.ingredient(full_id, item.ingredient_words))
               for item in label.items if item.ingredient_words)


def _why_her_amount_is_kept(view: RecipeView, full_id: str, label) -> Why | None:
    if _says_a_sensitive_ingredient(view, full_id, label):
        return Why.SENSITIVE
    readings = (view.amount(full_id, item.amount_words) for item in label.items if item.amount_words)
    return Why.UNCLEAR_AMOUNT if any(r and r.status in DOUBTED for r in readings) else None


def _sensitive_clip_seconds(start: float, end: float) -> float:
    """Long enough for the whole sentence with its amount, never longer than 6 seconds."""
    return min(SENSITIVE_MOST_S, max(CLIP_SECONDS, end - start + SENSITIVE_TAIL_S))


def _urgency(moment: Moment) -> int:
    """Lower is cut first. A confirmation is the moment a done picture comes from, then the cue and
    the end of the part, then her "aise", then the other visits, and last the steps."""
    if moment.why is Why.VISIT and moment.verdict == Verdict.DONE:
        return 0
    return {Why.CUE: 1, Why.END: 1, Why.AISE: 2, Why.SENSITIVE: 2, Why.UNCLEAR_AMOUNT: 2, Why.VISIT: 3, Why.STEP: 4}[moment.why]


def frame_times(moments: list[Moment], most: int = MOST_FRAMES_PER_PART,
                in_order_of_need: bool = False) -> list[float]:
    """Every second to cut, once, in order. When there are too many, the most urgent moments keep
    their frames (see _urgency). in_order_of_need keeps that order, so a run that must stop early cuts
    the frames that matter most first; otherwise the times come in order."""
    chosen: list[float] = []
    for moment in sorted(moments, key=_urgency):
        for time in moment.frame_times:
            if len(chosen) < most and all(abs(time - other) >= SAME_FRAME_S for other in chosen):
                chosen.append(time)
    return chosen if in_order_of_need else sorted(chosen)


# ---- ffmpeg commands ----

def clock_in_file(part_seconds: float, offset_seconds: float) -> float:
    """A second inside a part on the clock of the file that was uploaded."""
    return round(part_seconds + offset_seconds, 3)


def has_video(ffmpeg_text: str) -> bool:
    """From the stream lines of `ffmpeg -i file`. An audio-only recording has no picture to cut."""
    return any(" Video:" in line and "attached pic" not in line for line in ffmpeg_text.splitlines())


def probe_command(ffmpeg: str, source: str) -> list[str]:
    return [ffmpeg, "-nostdin", "-hide_banner", "-i", source]


def frame_command(ffmpeg: str, source: str, target: str, at: float) -> list[str]:
    """-ss before -i jumps to the nearest key frame without decoding the video before it. Phone
    rotation is applied by ffmpeg itself (autorotate), so a portrait video comes out upright."""
    return [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at:.3f}",
            "-i", source, "-frames:v", "1", "-vf", f"scale={FRAME_WIDTH}:-2", "-q:v", "4", target]


def grey_command(ffmpeg: str, source: str) -> list[str]:
    """A small grey copy of a saved frame, as raw bytes on stdout, for the quality measure."""
    return [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", source,
            "-vf", f"scale={QUALITY_SIDE}:{QUALITY_SIDE}", "-pix_fmt", "gray", "-f", "rawvideo", "-"]


def clip_command(ffmpeg: str, source: str, target: str, start: float, end: float,
                 with_sound: bool = True) -> list[str]:
    """H.264 and AAC in an MP4 that starts playing at once (faststart): plays on every phone,
    whatever the recording was (WebM, HEVC from an iPhone)."""
    command = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{start:.3f}",
               "-t", f"{end - start:.3f}", "-i", source, "-vf", f"scale={FRAME_WIDTH}:-2",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p"]
    command += ["-c:a", "aac", "-b:a", "64k"] if with_sound else ["-an"]
    return [*command, "-movflags", "+faststart", target]


# ---- the quality filter ----

def brightness_and_sharpness(grey: bytes, side: int = QUALITY_SIDE) -> tuple[float, float]:
    """Mean brightness and the variance of the Laplacian of a square grey picture. A blurred frame
    has almost no edges, so a low variance."""
    if len(grey) != side * side:
        raise ValueError("a grey picture is side by side bytes")
    mean = sum(grey) / len(grey)
    responses = []
    for row in range(1, side - 1):
        base = row * side
        for column in range(1, side - 1):
            at = base + column
            responses.append(4 * grey[at] - grey[at - 1] - grey[at + 1] - grey[at - side] - grey[at + side])
    average = sum(responses) / len(responses)
    return round(mean, 1), round(sum((value - average) ** 2 for value in responses) / len(responses), 1)


def frame_key(recipe_id: str, part_number: int, time: float) -> str:
    return f"frames/{recipe_id}/part-{part_number:02d}/t{round(time * 1000):07d}.jpg"


def clip_key(recipe_id: str, part_number: int, start: float, why: str) -> str:
    return f"clips/{recipe_id}/her/part-{part_number:02d}-{why}-{round(start * 1000):07d}.mp4"
