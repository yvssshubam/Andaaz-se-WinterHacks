"""Running ffmpeg for the audio step. The command and the duration reading are plain
functions so they can be tested without ffmpeg installed."""

import re
import shutil
import stat
import subprocess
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
