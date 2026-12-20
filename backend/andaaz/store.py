"""DynamoDB and S3 key builders.

Numbers in sort keys are zero-padded because DynamoDB sorts keys as text:
without padding, LINE#10 would sort before LINE#2.
"""

import re

PART_WIDTH = 2
LINE_WIDTH = 4
CLIP_WIDTH = 3
# Every question is kept until S11 picks which to ask, and an hour of cooking can have over 99
QUESTION_WIDTH = 3
PHASE_WIDTH = 2
STEP_WIDTH = 3


def _padded(prefix: str, number: int, width: int) -> str:
    if number < 0:
        raise ValueError(f"{prefix} number cannot be negative: {number}")
    return f"{prefix}#{number:0{width}d}"


def cook_pk(cook_id: str) -> str:
    return f"COOK#{cook_id}"


def recipe_pk(recipe_id: str) -> str:
    return f"RECIPE#{recipe_id}"


def part_sk(part_number: int) -> str:
    return _padded("PART", part_number, PART_WIDTH)


def line_sk(line_number: int) -> str:
    return _padded("LINE", line_number, LINE_WIDTH)


def clip_sk(clip_number: int) -> str:
    return _padded("CLIP", clip_number, CLIP_WIDTH)


def question_sk(question_number: int) -> str:
    return _padded("QUESTION", question_number, QUESTION_WIDTH)


def tip_sk(question_number: int) -> str:
    """A cook's-tip question. Its number goes on after the last QUESTION#."""
    return _padded("TIP", question_number, QUESTION_WIDTH)


def answer_sk(question_key: str) -> str:
    """One answer of hers. The key of a question stays the same when its number changes."""
    return f"ANSWER#{question_key}"


def phase_sk(phase_number: int) -> str:
    return _padded("PHASE", phase_number, PHASE_WIDTH)


def step_sk(step_number: int) -> str:
    return _padded("STEP", step_number, STEP_WIDTH)


def vessel_sk(letter: str) -> str:
    return f"VESSEL#{letter}"


def utensil_sk(utensil_id: str) -> str:
    return f"UTENSIL#{utensil_id}"


def dict_sk(word: str) -> str:
    return f"DICT#{word}"


def usage_sk(day_iso: str) -> str:
    """Per-cook daily minutes counter, one item per UTC day (YYYY-MM-DD)."""
    return f"USAGE#{day_iso}"


META_SK = "META"
PROFILE_SK = "PROFILE"
PLAN_SK = "PLAN"  # the questions she is asked (review_store.py)
PICTURES_SK = "PICTURES"  # what each look cue shows, and her "aise" pictures (S13)


# What she may upload (measuring doc: MP4, MOV, M4A, MP3, Ogg, WebM, WAV). ffmpeg reads
# the audio from all of them. The extension is kept in the key so the file keeps its name.
UPLOAD_CONTENT_TYPES = {
    "webm": "video/webm",
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "m4a": "audio/mp4",
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "wav": "audio/wav",
}


def raw_part_key(recipe_id: str, part_number: int, extension: str = "webm") -> str:
    if extension not in UPLOAD_CONTENT_TYPES:
        raise ValueError(f"not an upload format: {extension!r}")
    return f"raw/{recipe_id}/part-{part_number:0{PART_WIDTH}d}.{extension}"


def raw_extension(key: str) -> str:
    parse_raw_key(key)
    return key.rsplit(".", 1)[1]


def recipe_prefixes(recipe_id: str) -> list[str]:
    """Every S3 prefix that can hold something of this recipe. Discarding deletes them all."""
    return [f"{folder}/{recipe_id}/" for folder in
            ("raw", "audio", "stages", "frames", "clips", "out", "drafts")]


def audio_key(recipe_id: str, part_number: int) -> str:
    return f"audio/{recipe_id}/part-{part_number:0{PART_WIDTH}d}.flac"


def stage_key(recipe_id: str, part_number: int, stage: str) -> str:
    """Saved output of one pipeline stage, e.g. stage="segments" gives
    stages/{recipe}/part-01.segments.json. Any step can be re-run from these."""
    return f"stages/{recipe_id}/part-{part_number:0{PART_WIDTH}d}.{stage}.json"


def recipe_stage_key(recipe_id: str, stage: str) -> str:
    """The same for a stage of the whole recipe: stages/{recipe}/recipe.joined.json."""
    return f"stages/{recipe_id}/recipe.{stage}.json"


def palm_key(recipe_id: str) -> str:
    """The palm step's frame records and readings (S14). Kept 7 days like every stage output."""
    return f"stages/{recipe_id}/palm.json"


def draft_key(recipe_id: str) -> str:
    """The unpublished recipe. A private prefix: CloudFront has no route to drafts/."""
    return f"drafts/{recipe_id}/draft.json"


def published_key(recipe_id: str) -> str:
    """The published recipe, kept. The card is read from here (S16)."""
    return f"out/{recipe_id}/recipe.json"


def kept_parts_key(recipe_id: str) -> str:
    """The joined parts again, beside the draft. stages/ is deleted after 7 days, and she may answer
    later than that: every answer builds the recipe again from these."""
    return f"drafts/{recipe_id}/parts.json"


def parse_raw_key(key: str) -> tuple[str, int]:
    """(recipe_id, part_number) from raw/{recipe}/part-{nn}.{ext}. Raises ValueError otherwise."""
    match = _RAW_KEY.fullmatch(key)
    if not match:
        raise ValueError(f"not a raw part key: {key!r}")
    return match.group(1), int(match.group(2))


_RAW_KEY = re.compile(r"raw/([0-9a-f]{32})/part-(\d{2,})\.(" + "|".join(UPLOAD_CONTENT_TYPES) + ")")
