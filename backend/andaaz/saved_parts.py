"""Reads the saved parts of a recipe back for the finish run, and saves the joined recipe.

Everything comes from stages/, so Transcribe is never run again. Parts checked by an older version
of the rules (before 2026-12-19 amounts such as "12 chammach jeera" were not yet doubted) are
labelled and checked again from their saved segments, with the rules only.
"""

from dataclasses import dataclass, field

from andaaz import labeller_rules, stages
from andaaz.checker import label_and_check
from andaaz.contracts import Label, Segment, from_plain, to_plain
from andaaz.view import CheckSettings, LabelledPart

# Raised when the rules change in a way that makes the labels saved before unsafe to use
LABELS_VERSION = 2


@dataclass(frozen=True)
class PartTimes:
    """Where a part sits. Pieces of one long upload share one clock; recorded parts do not."""

    part_number: int
    offset_seconds: float = 0.0
    audio_seconds: float = 0.0
    piece_of_whole: bool = False


@dataclass
class SavedRecipe:
    parts: list[LabelledPart]
    times: list[PartTimes] = field(default_factory=list)
    held_back: list[str] = field(default_factory=list)  # on the "We didn't understand" list
    ask_about: list[str] = field(default_factory=list)
    opinions: dict[str, str] = field(default_factory=dict)  # second opinions, by full id
    links: list[dict] = field(default_factory=list)
    missing_parts: list[int] = field(default_factory=list)
    relabelled: list[int] = field(default_factory=list)
    join_model_status: str = "not_asked"  # not_asked, ok, unavailable (model_use.in_use reads it)
    # Lines where she says "aise" and her clip was cut with at least one clear frame (S13). Only then
    # is the aise question not asked
    her_clips: list[str] = field(default_factory=list)
    pan_votes: dict[str, str] = field(default_factory=dict)  # the video signal for pans (S13)


def read_part(s3, bucket: str, item: dict) -> tuple[LabelledPart, list[str], list[str], bool]:
    """(the part, held back, ask about, was it labelled again) from one PART# item."""
    number = int(item["sk"].split("#")[1])
    segments = tuple(stages.segments_from_saved(stages.read_json(s3, bucket, item["segments_key"])))
    if not segments:
        return LabelledPart(number, (), ()), [], [], False
    saved = stages.read_json(s3, bucket, item["checked_key"])
    if saved.get("labels_version") == LABELS_VERSION:
        labels = tuple(from_plain(Label, label) for label in saved["labels"])
        held_back = [row["segment_id"] for row in saved["not_understood"]]
        return LabelledPart(number, segments, labels), held_back, saved.get("ask_about", []), False
    checked = label_and_check(segments, lambda error: labeller_rules.label_segments(segments, error))
    return checked.part, [row.segment_id for row in checked.not_understood], [], True


def times_of(item: dict) -> PartTimes:
    return PartTimes(
        int(item["sk"].split("#")[1]), float(item.get("offset_seconds", 0)),
        float(item.get("audio_seconds") or 0), bool(item.get("piece_of_whole")))


def to_saved(recipe: SavedRecipe) -> dict:
    return {
        "labels_version": LABELS_VERSION,
        "parts": [{"part_number": part.part_number, "segments": to_plain(part.segments),
                   "labels": to_plain(part.labels)} for part in recipe.parts],
        "times": to_plain(recipe.times),
        **{name: getattr(recipe, name) for name in
           ("held_back", "ask_about", "opinions", "links", "missing_parts", "relabelled",
            "join_model_status", "her_clips", "pan_votes")},
    }


def from_saved(saved: dict) -> SavedRecipe:
    return SavedRecipe(
        parts=[LabelledPart(row["part_number"],
                            tuple(from_plain(Segment, segment) for segment in row["segments"]),
                            tuple(from_plain(Label, label) for label in row["labels"]))
               for row in saved["parts"]],
        times=[PartTimes(**row) for row in saved["times"]],
        **{name: saved[name] for name in
           ("held_back", "ask_about", "opinions", "links", "missing_parts", "relabelled")},
        join_model_status=saved.get("join_model_status", "not_asked"),  # older files have none
        her_clips=list(saved.get("her_clips", [])),
        pan_votes=dict(saved.get("pan_votes", {})),
    )


def settings_for(recipe: SavedRecipe) -> CheckSettings:
    return CheckSettings(ask_about=frozenset(recipe.ask_about), second_opinions=dict(recipe.opinions),
                         aise_clips=frozenset(recipe.her_clips), pan_votes=dict(recipe.pan_votes))
