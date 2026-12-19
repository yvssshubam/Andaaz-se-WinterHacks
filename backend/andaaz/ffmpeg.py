"""Running ffmpeg for the audio step. The command and the duration reading are plain
functions so they can be tested without ffmpeg installed."""

import re
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

MAX_AUDIO_SECONDS = 60 * 60  # the same 60 minute cap as the API
LAYER_BINARY = Path("/opt/bin/ffmpeg")
RUNNABLE_BINARY = Path("/tmp/ffmpeg")

_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


class AudioError(Exception):
    """A part that cannot be turned into audio. Not worth retrying."""


def runnable_ffmpeg() -> str:
    """The layer is zipped on a machine that may drop the execute bit, so copy the
    binary to /tmp and mark it runnable once per container."""
    if not RUNNABLE_BINARY.exists():
        shutil.copyfile(LAYER_BINARY, RUNNABLE_BINARY)
        RUNNABLE_BINARY.chmod(RUNNABLE_BINARY.stat().st_mode | stat.S_IXUSR)
    return str(RUNNABLE_BINARY)


def convert_command(ffmpeg: str, source: str, target: str) -> list[str]:
    """Audio track only, mono, 16 kHz, lossless FLAC: Transcribe's preferred input."""
    return [ffmpeg, "-nostdin", "-hide_banner", "-y", "-i", source,
            "-vn", "-ac", "1", "-ar", "16000", "-c:a", "flac", target]


def duration_from_ffmpeg_text(text: str) -> float | None:
    """Seconds from ffmpeg's "Duration: 00:00:41.60" line, None when it says N/A."""
    match = _DURATION.search(text)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def extract_audio(source: str, target: str, ffmpeg: str | None = None) -> float:
    """Write the audio track of source to target and return its length in seconds.
    The length is read from the FLAC file: a browser WebM often has no duration."""
    ffmpeg = ffmpeg or runnable_ffmpeg()
    converted = subprocess.run(
        convert_command(ffmpeg, source, target), check=False, capture_output=True, text=True, timeout=240
    )
    if converted.returncode != 0:
        if "does not contain any stream" in converted.stderr or "Stream map" in converted.stderr:
            raise AudioError("no_audio_track")
        raise AudioError("ffmpeg_failed: " + converted.stderr.strip().splitlines()[-1][:200])
    probe = subprocess.run(
        [ffmpeg, "-nostdin", "-hide_banner", "-i", target],
        check=False, capture_output=True, text=True, timeout=30
    )  # exits 1 because there is no output file; the stream info is all we want
    seconds = duration_from_ffmpeg_text(probe.stderr)
    if seconds is None or seconds <= 0:
        raise AudioError("no_audio_duration")
    return seconds


# ---- Splitting a long upload into pieces (S09) ----

PIECE_MIN_SECONDS = 5 * 60
PIECE_MAX_SECONDS = 10 * 60
PIECE_PREFERRED_MIN_SECONDS = 8 * 60  # looks for a pause between 8 and 10 minutes first
OVERLAP_SECONDS = 3.0
SILENCE_NOISE = "-35dB"
SILENCE_MIN_SECONDS = 0.5
MAX_PIECES = 9  # line numbers are part * 1000 + n, so a recipe has parts 1 to 9 (S06)

_SILENCE_START = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
_SILENCE_END = re.compile(r"silence_end:\s*(-?\d+(?:\.\d+)?)")


@dataclass(frozen=True)
class PiecePlan:
    number: int  # 1-based, becomes the part number
    start: float  # seconds into the whole recording, including the overlap
    end: float
    overlap_before: float  # seconds at the start that the previous piece already covers


def silence_command(ffmpeg: str, source: str) -> list[str]:
    return [ffmpeg, "-nostdin", "-hide_banner", "-i", source,
            "-af", f"silencedetect=noise={SILENCE_NOISE}:d={SILENCE_MIN_SECONDS}", "-f", "null", "-"]


def parse_silences(text: str, total_seconds: float) -> list[tuple[float, float]]:
    """(start, end) of every pause from ffmpeg's silencedetect lines. A pause still open at the
    end of the file runs to total_seconds."""
    silences, open_start = [], None
    for line in text.splitlines():
        start, end = _SILENCE_START.search(line), _SILENCE_END.search(line)
        if start:
            open_start = max(0.0, float(start.group(1)))
        elif end and open_start is not None:
            silences.append((open_start, float(end.group(1))))
            open_start = None
    if open_start is not None and open_start < total_seconds:
        silences.append((open_start, total_seconds))
    return silences


def _cut_point(silences: list[tuple[float, float]], low: float, high: float) -> float:
    """Middle of the longest pause that lies inside [low, high]. With no pause there, cut at high:
    a piece is never longer than ten minutes."""
    inside = [(end - start, start, end) for start, end in silences if start >= low and end <= high]
    if not inside:
        return high
    _, start, end = max(inside)
    return (start + end) / 2


def plan_pieces(total_seconds: float, silences: list[tuple[float, float]]) -> list[PiecePlan]:
    """Cut points at pauses so every piece is 5 to 10 minutes (the last may be shorter only when the
    whole recording is). A recording of 10 minutes or less stays one piece. Each piece after the
    first starts a few seconds early, so a word at a cut is whole in one of them."""
    cuts, position = [], 0.0
    while total_seconds - position > PIECE_MAX_SECONDS:
        remaining = total_seconds - position
        high = position + min(PIECE_MAX_SECONDS, remaining - PIECE_MIN_SECONDS)
        low = max(position + PIECE_MIN_SECONDS, position + PIECE_PREFERRED_MIN_SECONDS, high - 2 * 60)
        low = min(low, high)
        cut = _cut_point(silences, low, high)
        cuts.append(cut)
        position = cut
    if len(cuts) + 1 > MAX_PIECES:
        raise AudioError("too_many_pieces")
    edges = [0.0, *cuts, total_seconds]
    pieces = []
    for index in range(len(edges) - 1):
        overlap = OVERLAP_SECONDS if index else 0.0
        pieces.append(PiecePlan(index + 1, edges[index] - overlap, edges[index + 1], overlap))
    return pieces


def piece_command(ffmpeg: str, source: str, target: str, plan: PiecePlan) -> list[str]:
    return [ffmpeg, "-nostdin", "-hide_banner", "-y", "-ss", f"{plan.start:.3f}", "-t",
            f"{plan.end - plan.start:.3f}", "-i", source, "-c:a", "flac", target]


def find_silences(source: str, total_seconds: float, ffmpeg: str | None = None) -> list[tuple[float, float]]:
    ffmpeg = ffmpeg or runnable_ffmpeg()
    run = subprocess.run(silence_command(ffmpeg, source), check=False, capture_output=True, text=True, timeout=240)
    return parse_silences(run.stderr, total_seconds)


def cut_piece(source: str, target: str, plan: PiecePlan, ffmpeg: str | None = None) -> None:
    ffmpeg = ffmpeg or runnable_ffmpeg()
    run = subprocess.run(piece_command(ffmpeg, source, target, plan),
                         check=False, capture_output=True, text=True, timeout=120)
    if run.returncode != 0:
        raise AudioError("ffmpeg_cut_failed: " + run.stderr.strip().splitlines()[-1][:200])
