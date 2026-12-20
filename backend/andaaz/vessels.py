"""Pans: identity, contents and role (measuring doc, "Pans: identity, role and contents").

Identity. A pan is created when her words first name it ("कुकर में", "chhoti kadhai").
The same words later, in any part, mean the same pan, unless she says "dusri". Each
action line is assigned to a pan by these signals:
1. words: the pan she names, or contents and role words ("dal mein", "tadke mein").
   "Isme" names nothing.
2. thread: the labeller's pan letter for an unnamed pan, else the last pan used.
3. video: votes from a picture model comparing the frame with each pan's latest picture
   (pan_video.py, S13); with none saved it is unsure.
4. position: an interface; it never assigns, it may only pre-fill a question on a tie.

Her words decide when they name a pan (unless the video disagrees). With only one pan
open it is that pan. Thread and video agreeing is assigned, shown as "tap to change".
The thread alone is assigned as "assumed, tap to change": non-blocking, and never used
for grams (confirmed_pan leaves it out). Only signals that disagree, or no signal at
all, make one question (the user's decision D2, revised before the S07 commit).

Contents follow add, transfer and prep events. A transfer moves everything, unless
she splits it ("aadha"): both parts are recorded and the source empties when the
parts make a whole. Role comes from her words, else from where the contents went.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import Protocol

from andaaz.contracts import (
    Button,
    Label,
    Line,
    SegmentType,
    Vessel,
    VesselEvent,
    VesselRole,
    question_key,
)
from andaaz.findings import Finding, is_risky, note, question
from andaaz.rules import kitchen_words as kitchen
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.timeline import Place, Placement, Timeline, is_step, match
from andaaz.view import RecipeView

# More pans than this besides the main one go to review (hackathon scope)
MAX_OTHER_PANS = 2


class PanSignal(Protocol):
    def which_pan(self, segment_id: str, candidates: tuple[str, ...]) -> str | None: ...


class Unavailable:
    """The video and position signals until S13 builds them: always unsure."""

    def which_pan(self, segment_id: str, candidates: tuple[str, ...]) -> str | None:
        return None


class VideoVotes:
    """The video signal: what a picture model said for a line, kept from an earlier look
    (pan_video.py). A line with no vote, or a vote for a pan that is not a candidate, is unsure."""

    def __init__(self, votes: Mapping[str, str]):
        self.votes = votes

    def which_pan(self, segment_id: str, candidates: tuple[str, ...]) -> str | None:
        vote = self.votes.get(segment_id)
        return vote if vote in candidates else None


@dataclass(frozen=True)
class Item:
    name: frozenset[str]
    her_words: str
    segment_id: str  # where it went in
    split: bool = False  # one part of a split transfer
    # False when only an assumed pan says it is here. Such contents are never shown to her
    known: bool = field(default=True, compare=False)


@dataclass
class Pan:
    letter: str
    her_words: str | None  # her words that name it; None for "Pan A"
    name: frozenset[str] | None
    contents: list[Item] = field(default_factory=list)
    role: VesselRole = VesselRole.UNLABELLED
    role_from: str | None = None  # "words" or "contents"
    cooked_at: list[str] = field(default_factory=list)  # cook steps and cues on it
    poured_into: tuple[str, str] | None = None  # (pan, segment) of its last whole transfer
    split_moved: Fraction = Fraction(0)
    emptied: bool = False
    transfers_in: int = 0


@dataclass(frozen=True)
class Assignment:
    segment_id: str
    pan: str | None  # None while her answer is awaited
    # The signals that agreed: words, thread, video, only_pan, linked_step (a cue on its step)
    signals: tuple[str, ...]
    review: bool = False  # shown on review as "tap to change"
    assumed: bool = False  # the thread alone: her units only, never grams, until she confirms


@dataclass(frozen=True)
class Event:
    segment_id: str
    kind: str  # add, implied_add, transfer, forgotten
    pan: str
    items: tuple[Item, ...]
    source: str | None = None
    portion: Fraction | None = None  # a split transfer


@dataclass
class Kitchen:
    pans: dict[str, Pan] = field(default_factory=dict)
    assignments: dict[str, Assignment] = field(default_factory=dict)
    events: list[Event] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    main: str | None = None

    def pan_of(self, segment_id: str) -> str | None:
        assignment = self.assignments.get(segment_id)
        return assignment.pan if assignment else None

    def confirmed_pan(self, segment_id: str) -> str | None:
        """The pan for anything that leads to grams: never an assumed one."""
        assignment = self.assignments.get(segment_id)
        return assignment.pan if assignment and not assignment.assumed else None

    def contents(self, letter: str) -> list[str]:
        return [item.her_words for item in self.pans[letter].contents]

    def questions(self) -> list[Finding]:
        return [finding for finding in self.findings if finding.level == "question"]


def track(
    view: RecipeView,
    timeline: Timeline,
    video: PanSignal | None = None,
    position: PanSignal | None = None,
) -> Kitchen:
    return _Tracker(view, timeline, video or Unavailable(), position or Unavailable()).run()


def as_vessels(kitchen_state: Kitchen, lines: list[Line]) -> list[Vessel]:
    """VESSEL# items: contents as line numbers, and the signals that decided. An amount
    she corrected is in the pan once, as the line that holds her final amount."""
    line_of = {(line.segment_id, line.ingredient): line.replaced_by or line.line_number
               for line in lines}
    vessels = []
    for letter, pan in kitchen_state.pans.items():
        signals = sorted({signal for assignment in kitchen_state.assignments.values()
                          if assignment.pan == letter for signal in assignment.signals})
        contents = tuple(sorted({line_of[(item.segment_id, item.her_words)]
                                 for item in pan.contents
                                 if (item.segment_id, item.her_words) in line_of}))
        vessels.append(Vessel(letter, pan.her_words, pan.role, contents, tuple(signals)))
    return vessels


class _Tracker:
    def __init__(self, view: RecipeView, timeline: Timeline, video: PanSignal,
                 position: PanSignal):
        self.view = view
        self.timeline = timeline
        self.video = video
        self.position = position
        self.state = Kitchen()
        self.letters: dict[tuple[int, str], str] = {}  # (part, labeller letter) -> pan
        self.last_used: str | None = None

    @property
    def pans(self) -> dict[str, Pan]:
        return self.state.pans

    def run(self) -> Kitchen:
        for full_id in self.view.ids:
            label = self.view.trusted.get(full_id)
            if label is None or not self._acts_on_a_pan(full_id, label):
                continue
            self._line(full_id, label)
        self._forgotten_items()
        self._finish()
        return self.state

    def _acts_on_a_pan(self, full_id: str, label: Label) -> bool:
        if label.type is SegmentType.DONE_WHEN_CUE:
            # On its step's pan; a cue with no step and no verb waits for one
            return bool(label.linked_segment or label.action_words)
        placements = self.timeline.at(full_id)
        if any(p.place in {Place.STEP, Place.ADDED_LATE} for p in placements):
            return True
        if any(p.place is Place.SIDE for p in placements):
            return bool(self._named_pan_key(full_id, label))  # prep in a named bowl
        return is_step(label) and not label.items

    # One line

    def _line(self, full_id: str, label: Label) -> None:
        placements = self.timeline.at(full_id)
        from_pan = self._item_source(full_id, label, placements)
        pan = self._assign(full_id, label, exclude=from_pan)
        if pan is None:
            return
        self.last_used = pan
        self._role_from_words(full_id, pan)
        if self._cooks(full_id, label):
            self.pans[pan].cooked_at.append(full_id)
        for placement in placements:
            self._event(full_id, label, placement, pan)

    def _cooks(self, full_id: str, label: Label) -> bool:
        """A cue, or a cooking verb ("bhuno", "pakao", "garam karo"); kneading is not cooking."""
        if label.type is SegmentType.DONE_WHEN_CUE:
            return True
        keys = self.view.keys(full_id)
        return any(keys[p - 1] in kitchen.HEAT_WORDS or any(
            keys[p - 1].startswith(stem) for stem in words.COOK_STEMS)
            for p in label.action_words)

    def _event(self, full_id: str, label: Label, placement: Placement, pan: str) -> None:
        if placement.place is Place.ADDED_LATE:
            forgot = self._first(self.timeline.at(placement.same_as), placement.name)
            self._put(full_id, "add", pan, Item(placement.name, placement.ingredient,
                                                 forgot or full_id))
            return
        if placement.name is None:
            return
        item = Item(placement.name, placement.ingredient, full_id)
        if placement.place is Place.SIDE:
            self._put(full_id, "add", pan, item)  # prep in a named bowl
            return
        if placement.place is not Place.STEP:
            return
        if label.vessel_event is VesselEvent.TRANSFER:
            self._transfer(full_id, label, placement, pan)
            return
        holder = self._moved_from(full_id, label, placement.name, exclude=pan)
        if holder is not None:
            self._move_items(full_id, holder, pan, [self._take(holder, placement.name)])
        elif label.vessel_event is VesselEvent.ADD:
            self._put(full_id, "add", pan, item)
        elif self._holder(placement.name) is None and placement.counted:
            self._put(full_id, "implied_add", pan, item)
            self.state.findings.append(note(
                "in_pan_without_add", full_id,
                f"{placement.ingredient} is in the pan here, but she was not heard adding it.",
                ingredient=placement.ingredient,
            ))

    # Which pan

    def _her_pan(self, kind: str, full_id: str, about: str | None) -> str | None:
        answer = self.view.settings.her_answers.get(question_key(kind, full_id, about))
        return answer if answer in self.pans else None

    def _named_here(self, full_id: str) -> str | None:
        return ", ".join(placement.ingredient for placement in self.timeline.at(full_id)
                         if placement.ingredient) or None

    def _assign(self, full_id: str, label: Label, exclude: str | None = None) -> str | None:
        if label.type is SegmentType.DONE_WHEN_CUE and label.linked_segment:
            linked = self.view.link(full_id)
            if linked and self.state.pan_of(linked):
                return self._record(full_id, self.state.pan_of(linked), ("linked_step",))
            if linked in self.state.assignments:
                return None  # its step waits for her answer; the cue follows it
        picked = self._her_pan("which_pan", full_id, self._named_here(full_id))
        if picked:
            return self._record(full_id, picked, ("her_answer",))
        named = self._words_signal(full_id, label)
        thread = self._thread(full_id, label)
        candidates = tuple(letter for letter in self._open_pans() if letter != exclude)
        if named is not None:
            video = self.video.which_pan(full_id, tuple({*candidates, named}))
            if video not in (None, named):
                return self._ask_pan(full_id, label, (named, video), None)
            signals = ["words"] + (["thread"] if thread == named else [])
            return self._record(full_id, named, (*signals, *(["video"] if video else [])))
        if not candidates:
            return self._record(full_id, self._new_pan(None, None), ("only_pan",))
        video = self.video.which_pan(full_id, candidates)
        if thread not in candidates:
            thread = None
        said = {name: value for name, value in (("thread", thread), ("video", video)) if value}
        if len(set(said.values())) > 1:
            guess = self.position.which_pan(full_id, candidates)
            return self._ask_pan(full_id, label, tuple(said.values()),
                                 guess if guess in said.values() else None)
        if len(candidates) == 1:
            (only,) = candidates
            return self._record(full_id, only, ("only_pan", *said))
        if len(said) == 2:
            return self._record(full_id, thread, tuple(said), review=True)
        if said == {"thread": thread}:
            self.state.findings.append(note(
                "pan_assumed", full_id,
                f"Assumed {self._called(thread)} from what she was doing; tap to change.",
            ))
            return self._record(full_id, thread, ("thread",), review=True, assumed=True)
        return self._ask_pan(full_id, label, candidates, thread)

    def _record(self, full_id: str, pan: str, signals: tuple[str, ...],
                review: bool = False, assumed: bool = False) -> str:
        self.state.assignments[full_id] = Assignment(full_id, pan, signals, review, assumed)
        label = self.view.trusted[full_id]
        if label.vessel:
            self.letters.setdefault((self.view.segments[full_id].part_number, label.vessel), pan)
        return pan

    def _ask_pan(self, full_id: str, label: Label, choices: tuple[str, ...],
                 guess: str | None) -> None:
        self.state.assignments[full_id] = Assignment(full_id, None, ())
        names = [placement.name for placement in self.timeline.at(full_id)]
        named = self._named_here(full_id)
        what = named or self.view.segments[full_id].text
        buttons = self._pan_buttons(tuple(dict.fromkeys(choices)))
        self.state.findings.append(question(
            "which_pan", full_id, f"{what} went into which pan?",
            ingredient=named, prefilled=guess if buttons else None,
            blocking=any(is_risky(name) for name in names),
            choices=tuple(button.value for button in buttons), buttons=buttons,
        ))

    def _words_signal(self, full_id: str, label: Label) -> str | None:
        """The pan her words name: cookware ("कुकर में"), or contents and role words."""
        key = self._named_pan_key(full_id, label)
        if key:
            return self._pan_called(full_id, label, key)
        keys = self.view.keys(full_id)
        place_keys = {keys[p - 1] for p in label.vessel_words} - words.PLACE_PRONOUNS - \
            words.PLACE_AFTER - words.FUNCTION_WORDS
        if label.vessel_event is VesselEvent.NONE:
            # "Pyaaz ko bhuno": the contents she names show the pan. In a transfer they
            # name what moves, not where it goes.
            for item in label.items:
                if item.ingredient_words:
                    place_keys |= {keys[p - 1] for p in item.ingredient_words}
        if not place_keys:
            return None
        found = {letter for letter, pan in self.pans.items()
                 if any(item.name & place_keys for item in pan.contents)}
        if place_keys & kitchen.TADKA_WORDS:
            found |= self._tadka_pans()
        return found.pop() if len(found) == 1 else None

    def _named_pan_key(self, full_id: str, label: Label) -> tuple[str, ...]:
        keys = self.view.keys(full_id)
        cookware = [p for p in label.vessel_words if keys[p - 1] in numbers.COOKWARE]
        if not cookware:
            return ()
        first = cookware[0]
        size = [first - 1] if first > 1 and keys[first - 2] in numbers.UNIT_SIZES else []
        return tuple(keys[p - 1] for p in (*size, first))

    def _pan_called(self, full_id: str, label: Label, key: tuple[str, ...]) -> str:
        keys = self.view.keys(full_id)
        another = any(keys[p - 1] in words.SECOND_PAN for p in label.vessel_words)
        name = frozenset(key)
        same = [letter for letter, pan in self.pans.items() if pan.name == name]
        if same and not another:
            return same[-1]
        positions = [p for p in label.vessel_words if keys[p - 1] not in words.PLACE_AFTER]
        her_words = " ".join(self.view.words(full_id)[p - 1] for p in positions)
        return self._new_pan(her_words, name)

    def _new_pan(self, her_words: str | None, name: frozenset[str] | None) -> str:
        letter = chr(ord("A") + len(self.pans))
        self.pans[letter] = Pan(letter, her_words, name)
        return letter

    def _thread(self, full_id: str, label: Label) -> str | None:
        """The labeller's letter for an unnamed pan, else the last pan used."""
        part = self.view.segments[full_id].part_number
        if label.vessel and (part, label.vessel) in self.letters:
            return self.letters[(part, label.vessel)]
        return self.last_used

    def _open_pans(self) -> list[str]:
        return [letter for letter, pan in self.pans.items() if pan.contents or not pan.emptied]

    def _tadka_pans(self) -> set[str]:
        """Pans her words call the tadka, else pans that started with oil or ghee."""
        said = {letter for letter, pan in self.pans.items()
                if pan.role is VesselRole.TADKA and pan.contents}
        if said:
            return said
        return {letter for letter, pan in self.pans.items()
                if pan.contents and pan.contents[0].name & kitchen.FATS
                and pan.transfers_in == 0 and letter != self.state.main}

    # Contents

    def _item_source(self, full_id: str, label: Label, placements: list[Placement]) -> str | None:
        """ "Upar se kaju daal do": the kaju is in the tawa, so the tawa is not its target."""
        for placement in placements:
            if placement.place is Place.STEP and placement.name:
                holder = self._moved_from(full_id, label, placement.name)
                if holder:
                    return holder
        return None

    def _moved_from(self, full_id: str, label: Label, name: frozenset[str],
                    exclude: str | None = None) -> str | None:
        """An add moves an item out of another pan only when she puts it on top or serves
        it ("upar se kaju daal ke serve karo") and names it exactly. Otherwise it is a new
        add: salt can go into the dal and into the tadka."""
        if label.vessel_event is not VesselEvent.ADD:
            return None
        keys = self.view.keys(full_id)
        if not (set(keys) & kitchen.UPAR or self._serves(keys)):
            return None
        holders = {letter for letter, pan in self.pans.items() if letter != exclude
                   for item in pan.contents if item.name == name and not item.split}
        return holders.pop() if len(holders) == 1 else None

    def _holder(self, name: frozenset[str], exclude: str | None = None) -> str | None:
        pool = [(item.name, letter) for letter, pan in self.pans.items() if letter != exclude
                for item in pan.contents if not item.split]
        return match(name, pool)

    def _take(self, letter: str, name: frozenset[str]) -> Item:
        pan = self.pans[letter]
        index = match(name, [(item.name, n) for n, item in enumerate(pan.contents)])
        return pan.contents.pop(index)

    def _put(self, full_id: str, kind: str, pan: str, item: Item,
             assigned_at: str | None = None) -> None:
        item = self._as_known(item, assigned_at or full_id)
        self.pans[pan].contents.append(item)
        self.state.events.append(Event(full_id, kind, pan, (item,)))

    def _as_known(self, item: Item, full_id: str) -> Item:
        """In this pan by evidence, or only by an assumed pan on this line or before it."""
        assignment = self.state.assignments.get(full_id)
        return replace(item, known=item.known and not (assignment and assignment.assumed))

    def _transfer(self, full_id: str, label: Label, placement: Placement, target: str) -> None:
        source = self._her_pan("transfer_source", full_id, placement.ingredient) or \
            self._transfer_source(full_id, placement)
        if source is None or source == target or not self.pans[source].contents:
            buttons = self._pan_buttons(tuple(self.pans))
            self.state.findings.append(question(
                "transfer_source", full_id,
                f"What went in here: which pan's {placement.ingredient}?",
                ingredient=placement.ingredient, blocking=False,
                choices=tuple(button.value for button in buttons), buttons=buttons,
            ))
            return
        item = self.view.trusted[full_id].items[placement.item]
        reading = self.view.amount(full_id, item.amount_words)
        portion = reading.low if reading and reading.is_ingredient_amount and reading.low == \
            reading.high and reading.low < 1 else None
        pan = self.pans[source]
        if portion is None:
            moved = list(pan.contents)
            pan.contents.clear()
            self._move_items(full_id, source, target, moved)
            return
        copies = [self._as_known(replace(item_, split=True), full_id) for item_ in pan.contents]
        self.pans[target].contents.extend(copies)
        self.state.events.append(Event(full_id, "transfer", target, tuple(copies), source,
                                       portion))
        pan.split_moved += portion
        if pan.split_moved >= 1:
            pan.contents.clear()
            pan.emptied = True
            self._inferred_role(full_id, source, target)

    def _transfer_source(self, full_id: str, placement: Placement) -> str | None:
        """Her words name what moves: a pan, its contents, or its role ("tadka")."""
        keys = placement.name or frozenset()
        named = [letter for letter, pan in self.pans.items() if pan.name and pan.name <= keys]
        if len(named) == 1:
            return named[0]
        holders = {letter for letter, pan in self.pans.items()
                   if any(item.name & keys and not item.split for item in pan.contents)}
        if not holders:  # only split parts hold it: "aadha isme, aadha usme"
            holders = {letter for letter, pan in self.pans.items()
                       if any(item.name & keys for item in pan.contents)}
        if keys & kitchen.TADKA_WORDS:
            holders |= self._tadka_pans()
        return holders.pop() if len(holders) == 1 else None

    def _move_items(self, full_id: str, source: str, target: str, items: list[Item]) -> None:
        """The items are already out of the source."""
        items = [self._as_known(item, full_id) for item in items]
        self.pans[target].contents.extend(items)
        self.pans[target].transfers_in += 1
        self.state.events.append(Event(full_id, "transfer", target, tuple(items), source))
        if not self.pans[source].contents:
            self.pans[source].emptied = True
            self._inferred_role(full_id, source, target)

    # Role

    def _role_from_words(self, full_id: str, letter: str) -> None:
        keys = self.view.keys(full_id)
        role = None
        for n, key in enumerate(keys[:-1]):
            follows = set(keys[n + 1:n + 3])
            if key in kitchen.TADKA_WORDS and follows & kitchen.FOR:
                role = VesselRole.TADKA
            elif key in kitchen.GARNISH_WORDS and follows & kitchen.FOR:
                role = VesselRole.GARNISH
        if role is None and set(keys) & kitchen.SIDE_WORDS and self._serves(keys):
            role = VesselRole.SIDE
        if role is not None:
            self.pans[letter].role, self.pans[letter].role_from = role, "words"

    def _inferred_role(self, full_id: str, source: str, target: str) -> None:
        pan = self.pans[source]
        pan.poured_into = (target, full_id)
        keys = self.view.keys(full_id)
        on_top = (set(keys) & kitchen.UPAR) or self._serves(keys)
        if pan.role_from == "words":
            return
        if on_top:
            pan.role = VesselRole.GARNISH
        elif self.pans[target].cooked_at:
            pan.role = VesselRole.TADKA
        else:
            return
        pan.role_from = "contents"

    def _serves(self, keys: list[str]) -> bool:
        return any(key in kitchen.SERVE_WORDS or any(key.startswith(stem) for stem in
                   words.SERVE_STEMS) for key in keys)

    # End

    def _forgotten_items(self) -> None:
        """A moved item she never added goes into the pan of the step it joins."""
        for placement in self.timeline.placements:
            if placement.place is not Place.MOVED or placement.same_as:
                continue
            letter = self.state.pan_of(placement.after_segment)
            if letter:
                self._put(placement.segment_id, "forgotten", letter,
                          Item(placement.name, placement.ingredient, placement.segment_id),
                          assigned_at=placement.after_segment)

    def _finish(self) -> None:
        holding = [letter for letter, pan in self.pans.items() if pan.contents]
        main_candidates = [letter for letter in holding
                           if self.pans[letter].role not in {VesselRole.GARNISH, VesselRole.SIDE}]
        if main_candidates:
            self.state.main = max(main_candidates, key=lambda letter: (
                self.pans[letter].transfers_in, len(self.pans[letter].contents),
                -ord(letter)))
        elif self.last_used:
            self.state.main = self.last_used
        if self.state.main:
            self.pans[self.state.main].role = VesselRole.MAIN
        for letter in holding:
            pan = self.pans[letter]
            if letter != self.state.main and pan.role is not VesselRole.SIDE:
                self.state.findings.append(question(
                    "pan_left_over", self._last_line(letter),
                    f"What happened to {self._called(letter)} "
                    f"({', '.join(self.state.contents(letter))})?", blocking=False,
                    variant="" if pan.her_words else "unnamed",
                    words={"pan": pan.her_words, "step": self._her_sentence(letter),
                           "contents": self._known_contents(letter)},
                ))
        for letter, pan in self.pans.items():
            if pan.role is VesselRole.GARNISH and pan.role_from == "words" and pan.poured_into:
                target, at = pan.poured_into
                later = [step for step in self.pans[target].cooked_at
                         if self.view.is_before(at, step)]
                if later:
                    self.state.findings.append(question(
                        "role_mismatch", at,
                        f"{self._called(letter)} was for garnish, but it went in while "
                        "cooking. Is it a garnish?", blocking=False,
                        words={"pan": pan.her_words or f'"{self._her_sentence(letter)}"'},
                    ))
        if len(self.pans) > MAX_OTHER_PANS + 1:
            first_extra = list(self.pans)[MAX_OTHER_PANS + 1]
            self.state.findings.append(question(
                "too_many_pans", self._last_line(first_extra),
                f"This recipe uses {len(self.pans)} pans. Please check which pan each "
                "step was in.", blocking=False, words={"count": str(len(self.pans))},
                variant="" if self._pans_all_certain() else "uncertain",
            ))

    def _pans_all_certain(self) -> bool:
        """A count is shown only when every pan is named in her words and no line's pan is
        assumed or still waiting for her answer."""
        return all(pan.her_words for pan in self.pans.values()) and not any(
            a.assumed or a.pan is None for a in self.state.assignments.values())

    def _called(self, letter: str) -> str:
        return self.pans[letter].her_words or f"Pan {letter}"

    def _her_sentence(self, letter: str) -> str | None:
        """The first line that is surely about this pan, in her words. Never an assumed one."""
        return next((self.view.segments[full_id].text
                     for full_id, assignment in self.state.assignments.items()
                     if assignment.pan == letter and not assignment.assumed), None)

    def _known_contents(self, letter: str) -> str:
        """ " (दाल, नमक)", or nothing while only an assumed pan says what is in it."""
        known = [item.her_words for item in self.pans[letter].contents if item.known]
        return f" ({', '.join(known)})" if known else ""

    def _pan_buttons(self, letters: tuple[str, ...]) -> tuple[Button, ...]:
        """Each pan by her own name for it, else by her own sentence about it, with what is
        surely in it. No name or number is made up: when that leaves a pan with nothing to
        show, or two that read the same, there are no buttons and she types."""
        shown = {}
        for letter in letters:
            sentence = self._her_sentence(letter)
            name = self.pans[letter].her_words or (f'"{sentence}"' if sentence else None)
            if name is None:
                return ()
            shown[letter] = name + self._known_contents(letter)
        if len(set(shown.values())) < len(shown):
            return ()
        return tuple(Button(letter, text) for letter, text in shown.items())

    def _last_line(self, letter: str) -> str:
        lines = [full_id for full_id, assignment in self.state.assignments.items()
                 if assignment.pan == letter]
        return lines[-1]

    @staticmethod
    def _first(placements: list[Placement], name) -> str | None:
        for placement in placements:
            if placement.name == name:
                return placement.segment_id
        return None
