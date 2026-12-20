"""Data shapes shared by every stage of the pipeline.

Word positions are 1-based and count inside one segment, as in the design doc
("S5, words 1 to 3"). Amounts are Fractions, so 1.75 and 1/3 are both exact;
they are saved as text such as "7/4".
"""

import dataclasses
import types
import typing
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction


class SegmentType(StrEnum):
    INGREDIENT_AMOUNT = "ingredient_amount"
    STEP = "step"
    DONE_WHEN_CUE = "done_when_cue"
    TEXTURE_TARGET = "texture_target"
    CORRECTION = "correction"
    MEANWHILE_PREP = "meanwhile_prep"
    RECIPE_INFO = "recipe_info"  # the dish name, the servings or both: code reads them
    SIZE_STATEMENT = "size_statement"  # "ek katori matlab 200 gram": her utensil, not an add
    NOT_ABOUT_RECIPE = "not_about_recipe"


class CueSense(StrEnum):
    LOOK = "look"
    SMELL = "smell"
    SOUND = "sound"
    TOUCH = "touch"
    TASTE = "taste"
    NONE = "none"


class TimeTag(StrEnum):
    NOW = "now"
    EARLIER = "earlier"
    FORGOT_SAYS_WHERE = "forgot_says_where"
    FORGOT_NOT_WHERE = "forgot_not_where"
    LATER = "later"
    BEFORE_RECORDING = "before_recording"
    RECAP = "recap"
    MEANWHILE_PREP = "meanwhile_prep"
    NONE = "none"


class VesselEvent(StrEnum):
    ADD = "add"
    TRANSFER = "transfer"
    PREP = "prep"
    NONE = "none"


class TextureFamily(StrEnum):
    SOFT = "soft"
    CRISP = "crisp"
    THICK_OR_THIN = "thick_or_thin"
    SMOOTH = "smooth"
    UNSURE = "unsure"
    NONE = "none"


class LabelFlag(StrEnum):
    """Something the labeller inferred instead of reading it in her words."""

    VERB_ELIDED = "verb_elided"  # "namak do chammach": the add is inferred, no verb said
    CUE_SENSE_GUESSED = "cue_sense_guessed"  # "galne tak": the pattern is a cue, the sense is not known
    OPTIONAL = "optional"  # "pasand ho to", "achha lage to": an add she leaves to taste or liking


class ReadingStatus(StrEnum):
    PARSED = "parsed"
    SUSPECT = "suspect"  # read, but probably misheard: needs a question, has no value
    UNPARSED = "unparsed"  # a number word whose meaning is not certain
    NOT_AMOUNT = "not_amount"  # a number word that is grammar: "ek saath", "daal do"


class UnitKind(StrEnum):
    VESSEL = "vessel"
    PINCH = "pinch"
    HANDFUL = "handful"
    DROP = "drop"
    REAL = "real"
    PACKET = "packet"
    COUNT = "count"
    LENGTH = "length"
    PEOPLE = "people"
    TIME = "time"
    EVENT = "event"
    TEMPERATURE = "temperature"
    NOT_STATED = "not_stated"  # a number with no unit and no counted thing after it


class Fill(StrEnum):
    LEVEL = "level"
    HEAPED = "heaped"
    HALF = "half"
    UNKNOWN = "unknown"


class SizeState(StrEnum):
    UNKNOWN = "unknown"
    SAID_BY_COOK = "said_by_cook"
    APPROXIMATE = "approximate"
    SHAPE_KNOWN_WIDTH_UNKNOWN = "shape_known_width_unknown"


class VesselRole(StrEnum):
    MAIN = "main"
    TADKA = "tadka"
    GARNISH = "garnish"
    SIDE = "side"
    UNLABELLED = "unlabelled"


class ClipKind(StrEnum):
    PHASE_LOOP = "phase_loop"
    REFERENCE_PICTURE = "reference_picture"
    HER_ORIGINAL = "her_original"


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    confidence: float


@dataclass(frozen=True)
class Segment:
    part_number: int
    number: int
    first_word: int  # position of its first word in the part's transcript, 1-based
    words: tuple[Word, ...]

    def __post_init__(self):
        if not self.words:
            raise ValueError("a segment needs at least one word")

    @property
    def segment_id(self) -> str:
        return f"S{self.number}"

    @property
    def full_id(self) -> str:
        """Unique in the recipe. Links across parts use this form."""
        return f"P{self.part_number}S{self.number}"

    @property
    def last_word(self) -> int:
        return self.first_word + len(self.words) - 1

    @property
    def start(self) -> float:
        return self.words[0].start

    @property
    def end(self) -> float:
        return self.words[-1].end

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words)

    def words_at(self, positions: tuple[int, ...]) -> tuple[Word, ...]:
        for position in positions:
            if not 1 <= position <= len(self.words):
                raise ValueError(f"{self.segment_id} has no word {position}")
        return tuple(self.words[position - 1] for position in positions)


@dataclass(frozen=True)
class PackSize:
    """The weight printed on a packet, as she read it out."""

    value: Fraction
    unit: str


@dataclass(frozen=True)
class AmountReading:
    """What the number parser made of one number phrase.

    Only a PARSED reading has a value, so a misheard or unclear number can
    never be used as an amount by mistake. low equals high unless she said a
    range. "Aadhi katori" is the value 1/2 with fill unknown; fill HALF is kept
    for "do katori aadhi bhari" (2, each half full), so a half counts once.
    """

    status: ReadingStatus
    positions: tuple[int, ...]
    low: Fraction | None = None
    high: Fraction | None = None
    unit: str | None = None
    unit_kind: UnitKind | None = None
    unit_size: str | None = None  # "small", "big" or "tea", as she said it
    fill: Fill = Fill.UNKNOWN
    pack_size: PackSize | None = None
    reason: str | None = None
    suggested: Fraction | None = None  # may only pre-fill her question
    suggested_words: str | None = None

    def __post_init__(self):
        has_value = self.low is not None and self.high is not None
        if self.status is ReadingStatus.PARSED:
            if not has_value or self.low > self.high or self.unit_kind is None:
                raise ValueError("a parsed amount needs a unit kind and low <= high")
        elif self.low is not None or self.high is not None:
            raise ValueError(f"a reading marked {self.status} cannot hold a value")
        elif self.reason is None:
            raise ValueError(f"a reading marked {self.status} needs a reason")

    @property
    def is_range(self) -> bool:
        return self.low != self.high

    @property
    def is_ingredient_amount(self) -> bool:
        return self.status is ReadingStatus.PARSED and self.unit_kind not in {
            UnitKind.PEOPLE, UnitKind.TIME, UnitKind.EVENT, UnitKind.TEMPERATURE,
        }


@dataclass(frozen=True)
class LabelItem:
    """One ingredient in a segment. Empty amount_words means she gave no amount.

    prep_words: how it was prepared, said right before the name ("कटे टमाटर",
    "कटा हुआ प्याज"). The ingredient is the noun; the prep words are kept as her
    note and are never part of the name (S08: no plain-ingredient weight for it).
    """

    ingredient_words: tuple[int, ...]
    amount_words: tuple[int, ...] = ()
    prep_words: tuple[int, ...] = ()


@dataclass(frozen=True)
class Label:
    """The labeller's answer for one segment. It points at words, never retypes them."""

    segment_id: str
    type: SegmentType
    cue_sense: CueSense
    time_tag: TimeTag
    time_tag_words: tuple[int, ...]  # the words that show the time tag
    vessel_event: VesselEvent
    vessel: str | None  # pan letter inside this part: "A", "B"
    vessel_words: tuple[int, ...]  # the words that name the pan, "isme" included
    linked_segment: str | None  # "S4" in the same part, "P1S4" when the join adds it
    cue_words: tuple[int, ...]  # the cue or the texture target
    texture_family: TextureFamily
    action_words: tuple[int, ...]
    items: tuple[LabelItem, ...]
    unsure: bool
    flags: tuple[LabelFlag, ...] = ()  # what was inferred, so later steps can say so


@dataclass(frozen=True)
class Line:
    """One recipe line, stored as LINE#nnnn. A segment with two ingredients gives two."""

    line_number: int
    segment_id: str  # full id, "P1S4"
    type: SegmentType
    her_words: str  # the whole sentence, exactly as recorded
    start: float
    end: float
    ingredient: str | None = None  # her word for it
    ingredient_words: tuple[int, ...] = ()
    prep: str | None = None  # her prep words ("कटे"), exactly; never part of the name
    prep_words: tuple[int, ...] = ()
    amount_text: str | None = None  # her amount words, exactly
    amount: AmountReading | None = None
    variable: str | None = None  # "K1", "C2", "P", "H", "count"; None until linked
    time_tag: TimeTag = TimeTag.NONE
    cue_sense: CueSense = CueSense.NONE
    vessel_event: VesselEvent = VesselEvent.NONE
    vessel: str | None = None
    phase: int | None = None
    flags: tuple[str, ...] = ()
    # The line holding her final amount, when a correction replaced this one. A replaced
    # line stays in the "Her words" history only: nothing on the card may show it.
    replaced_by: int | None = None
    # What the card shows instead of amount_text, once she said it was another amount
    # (amount_answers.py). amount_text and amount stay as they were recorded.
    amount_answer: str | None = None
    # "अगर दाल बहुत गाढ़ी लगे", said just before a pause and "तो ... डाल दीजिए" (conditions.py).
    # The card must show it with this add, which is not always done.
    only_if: str | None = None


@dataclass(frozen=True)
class Vessel:
    """A pan or bowl in this recipe, stored as VESSEL#A."""

    letter: str
    her_words: str | None = None
    role: VesselRole = VesselRole.UNLABELLED
    contents: tuple[int, ...] = ()  # line numbers
    # "words", "thread", "video", "only_pan" (no other pan open), "linked_step" (a cue on
    # its step's pan). "position" never decides on its own.
    deciding_signals: tuple[str, ...] = ()


# How far off a size she states may be, each way. PROVISIONAL, approved by the user on
# 2026-12-19: the wide end of what the design doc expects from AR (15 to 30 percent), so a
# remark never looks surer than a measurement. Change it only with their approval.
SAID_WIDTH = Fraction(30, 100)
SAID_SOURCES = frozenset({"her_words", "her_answer"})
# One katori of one food on her kitchen scale. 5 percent each way, approved 2026-12-19.
# SOURCE: America's Test Kitchen, "Taking Multiple Measures": 10 people, flour scooped and
# levelled the same way, most samples under 3 percent apart. So it holds for a level katori
# only; any other fill is multiplied by the fill range (grams.py).
WEIGHED_BY_HER = "weighed_by_her"
WEIGHED_WIDTH = Fraction(5, 100)


@dataclass(frozen=True)
class UtensilSize:
    """Size of one of her utensils. An estimate, so always a range, whatever its source.
    Never built from a typical value."""

    state: SizeState = SizeState.UNKNOWN
    low: Fraction | None = None
    high: Fraction | None = None
    measure: str | None = None  # "ml", or "gram" for "ek katori matlab 200 gram"
    source: str | None = None  # "her_words", "ar_capture", "palm_ratio", "her_answer"
    shape: Fraction | None = None
    shape_error: Fraction | None = None

    def __post_init__(self):
        sized = self.state in {SizeState.SAID_BY_COOK, SizeState.APPROXIMATE}
        if not sized:
            if self.low is not None or self.high is not None:
                raise ValueError(f"a size that is {self.state} cannot hold a range")
            if self.state is SizeState.SHAPE_KNOWN_WIDTH_UNKNOWN and self.shape is None:
                raise ValueError("shape_known_width_unknown needs a shape")
            return
        if None in (self.low, self.high, self.measure, self.source):
            raise ValueError("a known size needs low, high, measure and source")
        if self.state is SizeState.SAID_BY_COOK and self.source not in SAID_SOURCES:
            raise ValueError(f"a size from {self.source} is not one she said")
        if not 0 < self.low < self.high:
            raise ValueError("a size is always a range, never one exact number")
        if self.source in SAID_SOURCES and \
                self.high * (1 - SAID_WIDTH) < self.low * (1 + SAID_WIDTH):
            raise ValueError("a size she stated is an estimate: its range is too narrow")
        if self.source == WEIGHED_BY_HER:
            self._check_weighed()

    def _check_weighed(self):
        if self.measure != "gram":
            raise ValueError("a scale gives grams of one food, not ml")
        if self.high * (1 - WEIGHED_WIDTH) < self.low * (1 + WEIGHED_WIDTH):
            raise ValueError("a weighed katori is still a range: this one is too narrow")

    @classmethod
    def said(cls, stated: Fraction, measure: str, source: str = "her_words") -> "UtensilSize":
        """ "Meri katori 200 ml ki hoti hai": her estimate, stored only as a range."""
        return cls(SizeState.SAID_BY_COOK, stated * (1 - SAID_WIDTH), stated * (1 + SAID_WIDTH),
                   measure, source)

    @classmethod
    def weighed(cls, grams: Fraction) -> "UtensilSize":
        """One katori of one food on her scale: good for that food in that katori only."""
        return cls(SizeState.APPROXIMATE, grams * (1 - WEIGHED_WIDTH),
                   grams * (1 + WEIGHED_WIDTH), "gram", WEIGHED_BY_HER)


@dataclass(frozen=True)
class Button:
    """One answer she can tap. The value is for code only and is never shown."""

    value: str
    text: str


def question_key(kind: str, place: str | None, about: str | None = None) -> str:
    """What a question is about. Question numbers change when the recipe is built again; this does
    not, so her answer is saved under it. place: answer_to, or the full id of the line."""
    return "|".join((kind, place or "recipe", about or ""))


@dataclass(frozen=True)
class Question:
    question_number: int
    kind: str
    segment_id: str | None
    text: str  # English, as she reads it
    choices: tuple[str, ...] = ()
    prefilled: str | None = None  # a guess, shown as one
    blocking: bool = False
    clip_number: int | None = None
    answer: str | None = None
    skipped: bool = False
    # 1 safety, 2 blocking, 3 normal, 4 optional (view.Priority). S11 asks in this order.
    priority: int | None = None
    buttons: tuple[Button, ...] = ()  # the choices, in words for her. With none, she types
    answer_to: str | None = None  # her answer is saved under this key (view.Issue)
    log_detail: str | None = None  # why it is asked, for logs only. Never shown
    clip_start: float | None = None  # her own moment, in seconds of the part in segment_id
    clip_end: float | None = None
    about: str | None = None  # the ingredient, unit or utensil name it is about (view.Issue)

    @property
    def key(self) -> str:
        return question_key(self.kind, self.answer_to or self.segment_id, self.about)


class PhaseKind(StrEnum):
    INGREDIENTS = "ingredients"  # her list and what she gets ready on the side
    COOKING = "cooking"


@dataclass(frozen=True)
class Phase:
    """One group of steps, stored as PHASE#nn. It has no name of its own: the page shows the
    pan in her words, and nothing when she never named it."""

    phase_number: int
    kind: PhaseKind
    pan: str | None = None
    role: VesselRole = VesselRole.UNLABELLED
    pan_words: str | None = None  # her words for the pan
    title: str | None = None  # empty until she or S11 fills it
    meanwhile_with: int | None = None  # the phase that was still going on when this one began
    boundary_unclear: bool = False  # it began after a cue, but she never said it was done
    line_numbers: tuple[int, ...] = ()  # ingredients only: what she listed before cooking


@dataclass(frozen=True)
class Step:
    """One step, stored as STEP#nnn. Amounts are never copied here: they stay on the lines."""

    step_number: int
    phase: int
    segment_ids: tuple[str, ...]  # what she said, in order
    sentences: tuple[str, ...]  # exactly as recorded, one for each segment
    line_numbers: tuple[int, ...] = ()
    cue_segments: tuple[str, ...] = ()  # cues and texture targets that belong to this step
    moved_here: tuple[str, ...] = ()  # segments of items moved into this step from later on
    title: str | None = None
    meanwhile: bool = False  # she did this while something else was cooking
    pan_unsure: bool = False  # which pan is still a question


@dataclass(frozen=True)
class Clip:
    clip_number: int
    kind: ClipKind
    part_number: int
    start: float
    end: float
    phase: int | None = None
    chosen_frame: float | None = None


def to_plain(value):
    """Contracts to JSON-ready data."""
    if dataclasses.is_dataclass(value):
        return {f.name: to_plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, (list, tuple)):
        return [to_plain(item) for item in value]
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, Fraction):
        return str(value)
    return value


def current_question_shape(saved: dict) -> dict:
    """A saved question or button from before the site became English: the Hindi text becomes
    `text` and the Hinglish copy is dropped. New items are returned as they are."""
    upgraded = dict(saved)
    upgraded.pop("hinglish", None)
    if "hindi" in upgraded:
        upgraded["text"] = upgraded.pop("hindi")
    if "buttons" in upgraded:
        upgraded["buttons"] = [current_question_shape(button) for button in upgraded["buttons"]]
    return upgraded


def from_plain(shape, data):
    """JSON data back to a contract. Anything that does not fit raises ValueError.

    Values are never converted to fit: "false" is not False, and 2.7 is not
    word 2. The labeller's answer comes through here.
    """
    if typing.get_origin(shape) in (types.UnionType, typing.Union):
        if data is None:
            return None
        shape = next(arg for arg in typing.get_args(shape) if arg is not type(None))
    if dataclasses.is_dataclass(shape):
        if not isinstance(data, dict):
            raise ValueError(f"expected {shape.__name__}, got {data!r}")
        hints = typing.get_type_hints(shape)
        unknown = set(data) - set(hints)
        if unknown:
            raise ValueError(f"{shape.__name__} has no field {sorted(unknown)}")
        missing = [
            field.name
            for field in dataclasses.fields(shape)
            if field.name not in data and field.default is dataclasses.MISSING
        ]
        if missing:
            raise ValueError(f"{shape.__name__} is missing {missing}")
        values = {}
        for name, item in data.items():
            try:
                values[name] = from_plain(hints[name], item)
            except ValueError as error:
                raise ValueError(f"{name}: {error}") from error
        return shape(**values)
    if typing.get_origin(shape) is tuple:
        if not isinstance(data, (list, tuple)):
            raise ValueError(f"expected a list, got {data!r}")
        return tuple(from_plain(typing.get_args(shape)[0], item) for item in data)
    accepted = {float: (int, float), int: int, bool: bool}.get(shape, str)
    if not isinstance(data, accepted) or (isinstance(data, bool) and shape is not bool):
        raise ValueError(f"expected {shape.__name__}, got {data!r}")
    return shape(data)
