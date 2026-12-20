"""What the checker rules read (the recipe so far) and what they return (issues)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum

from andaaz.contracts import AmountReading, Button, Fill, Label, Segment, question_key
from andaaz.doubted import without_doubted_values
from andaaz.numbers import amount_at, read_amounts
from andaaz.rules.question_words import buttons_for, wording
from andaaz.text import match_key
from andaaz.transcript import LOW_CONFIDENCE

# How far before a sentence its clip may start. Transcribe gives a digit word
# such as "35" almost no time, so the real speech sits in the gap before it.
CLIP_LEAD_S = 3.0


class Level(StrEnum):
    FAILED = "failed"  # a wrong label or line: retry once, then the line is held back
    QUESTION = "question"  # the label is fine, but only the cook can settle her words
    NOTE = "note"  # kept with the line; never shown to her on its own


class Priority(IntEnum):
    """The order questions are asked in, so that if she stops answering, what matters most is
    settled (user, 2026-12-20): safety, then unclear amounts of main ingredients, then the rest."""

    SAFETY = 1  # a blocking question on a sensitive or risky line (salt, hing, soda)
    MAIN_AMOUNT = 2  # how much dal, rice, oil: anything but a spice, and whatever is not known
    BLOCKING = 3  # publishing waits for it
    NORMAL = 4  # what goes in, how much spice, or when
    OPTIONAL = 5  # looks and roles: the recipe cooks the same without it


@dataclass(frozen=True)
class Issue:
    rule: str
    level: Level
    message: str  # a question: what she reads, in English. A failure or note: for logs
    segment_id: str | None = None  # full id, "P1S4"
    positions: tuple[int, ...] = ()
    clip_start: float | None = None
    clip_end: float | None = None
    suggested_words: str | None = None  # may only pre-fill her question
    blocking: bool = False  # a question publishing waits for (risky lines, corrections, moves)
    choices: tuple[str, ...] = ()  # answers she can tap; never a filled-in amount
    priority: int | None = None  # a Priority, set on every question by the report
    # The choices in words for her; a value is never shown. A question with none lets her type
    buttons: tuple[Button, ...] = ()
    log_detail: str | None = None  # why the question is asked, for logs only
    # The key in CheckSettings.amount_answers for her answer, when it is about an amount
    answer_to: str | None = None
    about: str | None = None  # the ingredient, unit or utensil name, when a line may hold several

    @property
    def key(self) -> str:
        """Her answer is saved under this (contracts.question_key)."""
        return question_key(self.rule, self.answer_to or self.segment_id, self.about)


@dataclass(frozen=True)
class SavedAnswer:
    """One sensitive amount she confirmed in an earlier recipe (her profile)."""

    ingredient: str  # her word: "हींग"
    dish_kind: str  # "sweet", "drink" or "other"
    amount_text: str  # the amount it was about: "एक चुटकी"
    answer: str  # "poori chutki"


@dataclass(frozen=True)
class FillPick:
    """Her answer to "level or heaped?" in an earlier recipe, for one kind of utensil."""

    recipe_id: str
    unit: str  # "katori", "spoon"
    fill: Fill

    def __post_init__(self):
        if self.fill not in {Fill.LEVEL, Fill.HEAPED}:
            raise ValueError("a fill pick is level or heaped")


@dataclass(frozen=True)
class CheckSettings:
    low_confidence: float = LOW_CONFIDENCE
    # Words she confirmed in her dictionary: her word -> ingredient name
    aliases: Mapping[str, str] = field(default_factory=dict)
    # Segments where a small mistake matters. Sensitive amounts ask their own question,
    # which takes in an unsure word, so they need not be listed here.
    careful_segments: frozenset[str] = frozenset()
    # Lines nobody could place that may matter (labeller_model.py), by full id: she is asked
    ask_about: frozenset[str] = frozenset()
    # Second opinions already given before a move, by full id: "yes", "no" or "unsure".
    # A move with no "yes" here is asked about instead.
    second_opinions: Mapping[str, str] = field(default_factory=dict)
    # "Did you say this?" and "how much was it?": the answer_to key of the question -> a
    # button value, or the amount she typed (amount_answers.py)
    amount_answers: Mapping[str, str] = field(default_factory=dict)
    # Sensitive amounts she confirmed for this recipe: her word -> her answer
    sensitive_answers: Mapping[str, str] = field(default_factory=dict)
    # Sensitive answers from her profile. They can save a question, never allow grams.
    saved_sensitive: tuple[SavedAnswer, ...] = ()
    # What "aise" looked like, in her answer: full id -> "soft", "crisp"...
    texture_answers: Mapping[str, str] = field(default_factory=dict)
    # The picture model's vote on which pan a line is about: full id -> pan letter (pan_video.py)
    pan_votes: Mapping[str, str] = field(default_factory=dict)
    # Lines where "aise" has her own clip and a clear frame (S13): the card shows her picture, so the
    # question about what it should be like is not asked. Never a bare "like this" without it
    aise_clips: frozenset[str] = frozenset()
    # Prepared ingredients she confirmed weigh like the plain one: "full id" of the line
    plain_weight_confirmed: frozenset[str] = frozenset()
    # "Level or heaped?" in this recipe, her final pick: unit -> fill
    fill_answers: Mapping[str, Fill] = field(default_factory=dict)
    # The same in her earlier recipes, oldest first
    fill_picks: tuple[FillPick, ...] = ()
    # "Same as your 200 g katori?": full id of the line -> yes or no
    same_fill_answers: Mapping[str, bool] = field(default_factory=dict)
    # Her answers about steps and pans, and everything she typed that code cannot turn into a
    # value: question key -> a step's full id, a pan letter, or her words (answers.py)
    her_answers: Mapping[str, str] = field(default_factory=dict)
    # Her own title, and her number of people: "4", or "3-4", which stays a range
    title_answer: str | None = None
    servings_answer: str | None = None
    # "For how many people?", tapped at the start. Her words may say another number: then
    # neither is taken and she is asked
    tapped_servings: int | None = None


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

    def said(self, full_id: str, positions: tuple[int, ...]) -> str:
        return " ".join(word.text for word in self.segments[full_id].words_at(positions))

    def readings(self, full_id: str) -> list[AmountReading]:
        if full_id not in self._readings:
            self._readings[full_id] = without_doubted_values(
                self, full_id, read_amounts(self.words(full_id)))
        return self._readings[full_id]

    def amount(self, full_id: str, positions: tuple[int, ...]) -> AmountReading | None:
        found = amount_at(self.words(full_id), positions) if positions else None
        if found is None:
            return None
        # The same reading as the checker sees, so a doubted amount has no value here either
        return next((reading for reading in self.readings(full_id)
                     if reading.positions == found.positions), found)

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
              blocking: bool = False, choices: tuple[str, ...] = (),
              buttons: tuple[Button, ...] = (), variant: str = "",
              words: Mapping[str, object] | None = None,
              answer_to: str | None = None, about: str | None = None) -> Issue:
        """A question takes its text from the approved wording (rules/question_words.py):
        variant picks it, words fills in hers, and message only goes to the logs."""
        segment = self.segments[full_id]
        index = self._order[full_id]
        earlier = self.segments[self.ids[index - 1]] if index else None
        same_part = earlier and earlier.part_number == segment.part_number
        gap_start = earlier.end if same_part else 0.0
        shown = {"message": message}
        if level is Level.QUESTION:
            shown = {"message": wording(rule, variant, **(words or {})), "log_detail": message,
                     "buttons": buttons or buttons_for(choices)}
        return Issue(
            rule=rule, level=level, **shown, segment_id=full_id, positions=positions,
            clip_start=min(segment.start, max(gap_start, segment.start - CLIP_LEAD_S)),
            clip_end=segment.end, suggested_words=suggested_words, blocking=blocking,
            choices=choices, answer_to=answer_to, about=about,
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
