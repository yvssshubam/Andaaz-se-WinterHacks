"""What the checker rules read (the recipe so far) and what they return (issues)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from andaaz.contracts import AmountReading, Label, Segment
from andaaz.numbers import amount_at, read_amounts
from andaaz.text import match_key
from andaaz.transcript import LOW_CONFIDENCE

# How far before a sentence its clip may start. Transcribe gives a digit word
# such as "35" almost no time, so the real speech sits in the gap before it.
CLIP_LEAD_S = 3.0


class Level(StrEnum):
    FAILED = "failed"  # a wrong label or line: retry once, then the line is held back
    QUESTION = "question"  # the label is fine, but only the cook can settle her words
    NOTE = "note"  # kept with the line; never shown to her on its own


@dataclass(frozen=True)
class Issue:
    rule: str
    level: Level
    message: str
    segment_id: str | None = None  # full id, "P1S4"
    positions: tuple[int, ...] = ()
    clip_start: float | None = None
    clip_end: float | None = None
    suggested_words: str | None = None  # may only pre-fill her question
    blocking: bool = False  # a question publishing waits for (risky lines, corrections, moves)


@dataclass(frozen=True)
class CheckSettings:
    low_confidence: float = LOW_CONFIDENCE
    # Words she confirmed in her dictionary: her word -> ingredient name
    aliases: Mapping[str, str] = field(default_factory=dict)
    # Segments where a small mistake matters (sensitive amounts). Filled by S08.
    careful_segments: frozenset[str] = frozenset()
    # Second opinions already given before a move, by full id: "yes", "no" or "unsure".
    # A move with no "yes" here is asked about instead.
    second_opinions: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class LabelledPart:
    part_number: int
    segments: tuple[Segment, ...]
    labels: tuple[Label, ...]

    def full_id(self, segment_id: str) -> str:
        return f"P{self.part_number}{segment_id}" if segment_id.startswith("S") else segment_id


class RecipeView:
    """All parts on one timeline, with lookups by full segment id."""

    def __init__(self, parts: Iterable[LabelledPart], settings: CheckSettings | None = None):
        self.parts = sorted(parts, key=lambda part: part.part_number)
        self.settings = settings or CheckSettings()
        self.segments: dict[str, Segment] = {}
        self.labels: dict[str, Label] = {}
        for part in self.parts:
            for segment in part.segments:
                self.segments[segment.full_id] = segment
            for label in part.labels:
                full_id = part.full_id(label.segment_id)
                if full_id in self.segments:
                    self.labels.setdefault(full_id, label)
        # Labels whose word positions can be used safely
        self.trusted = {full_id: label for full_id, label in self.labels.items()
                        if not bad_positions(self.segments[full_id], label)}
        self.ids = list(self.segments)
        self._order = {full_id: index for index, full_id in enumerate(self.ids)}
        self._readings: dict[str, list[AmountReading]] = {}
        self._aliases = {match_key(word): match_key(name)
                         for word, name in self.settings.aliases.items()}

    def labelled(self) -> Iterable[tuple[str, Segment, Label]]:
        """Every labelled segment whose word positions can be trusted."""
        for full_id, label in self.trusted.items():
            yield full_id, self.segments[full_id], label

    def is_before(self, first: str, second: str) -> bool:
        return self._order[first] < self._order[second]

    def index(self, full_id: str) -> int:
        return self._order[full_id]

    def words(self, full_id: str) -> list[str]:
        return [word.text for word in self.segments[full_id].words]

    def keys(self, full_id: str) -> list[str]:
        return [match_key(word) for word in self.words(full_id)]

    def readings(self, full_id: str) -> list[AmountReading]:
        if full_id not in self._readings:
            self._readings[full_id] = read_amounts(self.words(full_id))
        return self._readings[full_id]

    def amount(self, full_id: str, positions: tuple[int, ...]) -> AmountReading | None:
        return amount_at(self.words(full_id), positions) if positions else None

    def link(self, full_id: str) -> str | None:
        """The segment this one is linked to, if that segment exists."""
        linked = self.labels[full_id].linked_segment
        if linked is None:
            return None
        if linked.startswith("S"):
            linked = f"P{self.segments[full_id].part_number}{linked}"
        return linked if linked in self.segments else None

    def ingredient(self, full_id: str, positions: tuple[int, ...]) -> frozenset[str]:
        """Comparable form of an ingredient name, her confirmed words included."""
        words = self.segments[full_id].words_at(positions)
        return self.ingredient_name(" ".join(word.text for word in words))

    def ingredient_name(self, name: str) -> frozenset[str]:
        key = " ".join(match_key(word) for word in name.split())
        return frozenset(self._aliases.get(key, key).split())

    def issue(self, rule: str, level: Level, full_id: str, message: str,
              positions: tuple[int, ...] = (), suggested_words: str | None = None,
              blocking: bool = False) -> Issue:
        segment = self.segments[full_id]
        index = self._order[full_id]
        earlier = self.segments[self.ids[index - 1]] if index else None
        same_part = earlier and earlier.part_number == segment.part_number
        gap_start = earlier.end if same_part else 0.0
        return Issue(
            rule=rule, level=level, message=message, segment_id=full_id, positions=positions,
            clip_start=min(segment.start, max(gap_start, segment.start - CLIP_LEAD_S)),
            clip_end=segment.end, suggested_words=suggested_words, blocking=blocking,
        )


def pointed_words(label: Label) -> list[tuple[str, tuple[int, ...]]]:
    """Every list of word positions in a label, with the name of its field."""
    fields = [(name, getattr(label, name)) for name in
              ("time_tag_words", "vessel_words", "cue_words", "action_words")]
    for number, item in enumerate(label.items, start=1):
        fields.append((f"item {number} ingredient_words", item.ingredient_words))
        fields.append((f"item {number} amount_words", item.amount_words))
        fields.append((f"item {number} prep_words", item.prep_words))
    return fields


def bad_positions(segment: Segment, label: Label) -> list[tuple[str, tuple[int, ...]]]:
    """Fields that point outside the segment, repeat a word or jumble the order."""
    count = len(segment.words)
    return [
        (name, positions)
        for name, positions in pointed_words(label)
        if list(positions) != sorted(set(positions))
        or any(not 1 <= position <= count for position in positions)
    ]
