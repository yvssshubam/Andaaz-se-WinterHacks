"""Places every ingredient mention by its time tag (measuring doc, "Things said out of order").

The labeller gives each line a time tag; this code places it:
- now: stays where she said it.
- before_recording: the "Before you start" section, flagged.
- meanwhile prep (or any prep): a note; the item waits on the side until she adds it.
- later: a promise. Kept when a later line adds the same ingredient, else a question.
- recap: never added again. Each item is checked against what was added.
- earlier: a mention of something already added, else a question.
- forgot, does not say where: one question.
- forgot, says where: moved automatically only with quoted words that exist, an
  earlier target step and a second opinion of yes. Otherwise one question.
- her tap on a step answers such a question: the ingredient is moved there.

Each ingredient is counted once. A mention that repeats one (recap, a kept promise,
the forgotten item added late) points at the counted one with same_as.
"""

from dataclasses import dataclass, field, replace
from enum import StrEnum

from andaaz.contracts import Label, SegmentType, TimeTag, VesselEvent, question_key
from andaaz.findings import Finding, is_risky, note, question
from andaaz.rules import labeller_words as words
from andaaz.second_opinion import AlwaysUnsure, Answer, SecondOpinion, safely_ask
from andaaz.view import RecipeView


class Place(StrEnum):
    STEP = "step"  # where she said it
    MOVED = "moved"  # into an earlier step (after_segment)
    BEFORE_YOU_START = "before_you_start"
    SIDE = "side"  # prepared, waiting until she adds it
    PROMISE = "promise"  # "baad mein daalenge": not added yet
    RECAP = "recap"  # cross-check only, never added
    MENTION = "mention"  # "pehle daala tha", already added
    ADDED_LATE = "added_late"  # the forgotten item, added now: counted at its own line
    ASK = "ask"  # its place waits for her answer
    NONE = "none"  # cues, corrections, not about the recipe, lines with no item


# Places where an ingredient may be counted
COUNTED_PLACES = frozenset({Place.STEP, Place.MOVED, Place.BEFORE_YOU_START, Place.ASK})
STEP_TYPES = frozenset({SegmentType.STEP, SegmentType.INGREDIENT_AMOUNT})
NOT_PLACED_TYPES = frozenset({
    SegmentType.NOT_ABOUT_RECIPE, SegmentType.CORRECTION, SegmentType.TEXTURE_TARGET,
    SegmentType.DONE_WHEN_CUE, SegmentType.SIZE_STATEMENT, SegmentType.RECIPE_INFO,
})
FORGOT_TAGS = frozenset({TimeTag.FORGOT_SAYS_WHERE, TimeTag.FORGOT_NOT_WHERE, TimeTag.EARLIER})
# Questions whose answer is the step the ingredient goes into
STEP_QUESTIONS = ("move_needs_answer", "forgot_where", "when_added", "recap_only")


@dataclass(frozen=True)
class Placement:
    segment_id: str  # full id
    item: int | None  # index in label.items; None for a line with no items
    ingredient: str | None  # her words
    name: frozenset[str] | None  # comparable form, her dictionary included
    place: Place
    counted: bool
    after_segment: str | None = None  # MOVED: the earlier step it joins
    same_as: str | None = None  # the counted line this mention repeats or waits for
    quoted_words: tuple[int, ...] = ()  # MOVED: her words that show the time tag
    waiting: bool = False  # prepared on the side and not added yet


@dataclass
class Timeline:
    placements: list[Placement] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    opinions: dict[str, str] = field(default_factory=dict)  # full id -> yes, no, unsure
    steps: list[str] = field(default_factory=list)  # step lines, in recipe order

    def at(self, segment_id: str) -> list[Placement]:
        return [placement for placement in self.placements if placement.segment_id == segment_id]

    def questions(self) -> list[Finding]:
        return [finding for finding in self.findings if finding.level == "question"]


def is_step(label: Label) -> bool:
    """A line that does something on a pan now. A cue with its own verb is a step only
    when it is not linked to one ("sunehra hone tak bhuno" said on its own)."""
    if label.type is SegmentType.DONE_WHEN_CUE:
        return bool(label.action_words) and label.linked_segment is None
    return (
        label.type in STEP_TYPES
        and label.time_tag in {TimeTag.NOW, TimeTag.NONE}
        and label.vessel_event is not VesselEvent.PREP
    )


def step_she_picked(view: RecipeView, steps: list[str], full_id: str, ingredient: str | None
                    ) -> str | None:
    """Her tap on "when did it go in?". "Right here" is the step just before her line."""
    for kind in STEP_QUESTIONS:
        answer = view.settings.her_answers.get(question_key(kind, full_id, ingredient))
        if answer == full_id:
            return next((step for step in reversed(steps) if view.is_before(step, full_id)), None)
        if answer in steps:
            return answer
    return None


def place(
    view: RecipeView,
    second_opinion: SecondOpinion | None = None,
    recorded: dict[str, str] | None = None,
) -> Timeline:
    """Place every mention. recorded holds second opinions already given, by full id."""
    return _Placer(view, second_opinion or AlwaysUnsure(), dict(recorded or {})).run()


def match(name: frozenset[str] | None, pool: list[tuple[frozenset[str], int]]) -> int | None:
    """The same name, or else the only name that contains it or is contained in it
    ("मिर्च" matches "हरी मिर्च" when there is one mirch). Returns the pool value."""
    if not name:
        return None
    for other, value in pool:
        if other == name:
            return value
    partial = {other for other, _ in pool if other and (other <= name or name <= other)}
    if len(partial) != 1:
        return None
    (only,) = partial
    return next(value for other, value in pool if other == only)


class _Placer:
    def __init__(self, view: RecipeView, opinion: SecondOpinion, recorded: dict[str, str]):
        self.view = view
        self.opinion = opinion
        self.recorded = recorded
        self.timeline = Timeline()
        self.waiting: list[int] = []  # placement indexes prepared and not added yet
        self.promises: list[int] = []
        self.forgotten: list[int] = []  # forgot lines whose item she has not added yet
        self.recaps: list[int] = []

    @property
    def placements(self) -> list[Placement]:
        return self.timeline.placements

    def run(self) -> Timeline:
        for full_id in self.view.ids:
            label = self.view.trusted.get(full_id)
            if label is None:
                continue
            if label.items:
                for index, item in enumerate(label.items):
                    self._place_item(full_id, label, index, item)
            else:
                self._place_line(full_id, label)
            if is_step(label):
                self.timeline.steps.append(full_id)
        self._finish()
        return self.timeline

    # One item

    def _place_item(self, full_id: str, label: Label, index: int, item) -> None:
        words_said = item.ingredient_words
        her = self._said(full_id, words_said) if words_said else None
        name = self.view.ingredient(full_id, words_said) if words_said else None
        base = Placement(full_id, index, her, name, Place.NONE, False)
        tag, event = label.time_tag, label.vessel_event
        if label.type in NOT_PLACED_TYPES or name is None:
            self._add(base)
        elif tag is TimeTag.RECAP:
            self.recaps.append(self._add(replace(base, place=Place.RECAP)))
        elif tag is TimeTag.LATER:
            self.promises.append(self._add(replace(base, place=Place.PROMISE)))
        elif tag is TimeTag.BEFORE_RECORDING:
            added = event is VesselEvent.ADD
            index_ = self._add(replace(base, place=Place.BEFORE_YOU_START, counted=added,
                                       waiting=not added))
            if not added:
                self.waiting.append(index_)
        elif event is VesselEvent.PREP or (
            tag is TimeTag.MEANWHILE_PREP and event is not VesselEvent.ADD
        ):
            self.waiting.append(self._add(replace(base, place=Place.SIDE, waiting=True)))
        elif tag is TimeTag.EARLIER:
            self._earlier(base)
        elif tag is TimeTag.FORGOT_NOT_WHERE:
            self.forgotten.append(self._at_her_step_or_ask(
                base, "forgot_where", f"{her}: where does it usually go?"))
        elif tag is TimeTag.FORGOT_SAYS_WHERE:
            self.forgotten.append(self._move(base, label))
        else:
            self._now(base, event)

    def _now(self, base: Placement, event: VesselEvent) -> None:
        if event is VesselEvent.TRANSFER:
            self._add(replace(base, place=Place.STEP))  # moves what is already counted
            return
        late = match(base.name, self._pool(self.forgotten))
        if late is not None and event is VesselEvent.ADD:
            self.forgotten.remove(late)
            self._add(replace(base, place=Place.ADDED_LATE, same_as=self.placements[late].segment_id))
            self._added_late(late, base.segment_id)
            return
        counted = event is VesselEvent.ADD or not self._already_counted(base.name)
        self._add(replace(base, place=Place.STEP, counted=counted))
        if not counted:
            return
        for pending in (self.waiting, self.promises):
            found = match(base.name, self._pool(pending))
            if found is not None:
                pending.remove(found)
                self.placements[found] = replace(
                    self.placements[found], same_as=base.segment_id, waiting=False)

    def _earlier(self, base: Placement) -> None:
        found = match(base.name, self._counted_pool())
        if found is not None:
            self._add(replace(base, place=Place.MENTION, same_as=self.placements[found].segment_id))
            return
        self._at_her_step_or_ask(base, "when_added", f"{base.ingredient}: when did it go in?")

    def _move(self, base: Placement, label: Label) -> int:
        """ "Jeera to pehle daalna tha": move it, or ask."""
        picked = self._picked(base)
        if picked:
            return self._add(picked)
        quoted = label.time_tag_words
        target = self._target(base, label)
        if quoted and target:
            answer = self._opinion(base, quoted)
            if answer is Answer.YES:
                return self._add(replace(base, place=Place.MOVED, counted=True,
                                         after_segment=target, quoted_words=quoted))
        index = self._add(replace(base, place=Place.ASK, counted=True))
        target_words = self._said_line(target) if target else None
        message = (
            f"{base.ingredient}: did it belong earlier (after '{target_words}'), "
            "or is this the right time?" if target else
            f"{base.ingredient}: where does it usually go?"
        )
        self.timeline.findings.append(question(
            "move_needs_answer", base.segment_id, message, ingredient=base.ingredient,
            choices=(*self._steps_before(base.segment_id), base.segment_id),
            prefilled=target, blocking=True, variant="after_step" if target else "",
            words={"step": target_words},
        ))
        return index

    def _target(self, base: Placement, label: Label) -> str | None:
        """The step it belongs in: the step where the thing she names went in ("tel mein
        daalna tha"), or else, for "pehle", the step just before the current one."""
        own = set(self.view.trusted[base.segment_id].items[base.item].ingredient_words)
        keys = self.view.keys(base.segment_id)
        place_keys = {keys[p - 1] for p in (*label.time_tag_words, *label.vessel_words)
                      if p not in own}
        named = [self.placements[index] for index in self._counted_indexes()
                 if self.placements[index].name and self.placements[index].name & place_keys]
        if named:
            last = named[-1]
            return last.after_segment or last.segment_id
        if place_keys & words.EARLIER:
            steps = self._steps_before(base.segment_id)
            return steps[-2] if len(steps) >= 2 else None
        return None

    def _opinion(self, base: Placement, quoted: tuple[int, ...]) -> Answer:
        full_id = base.segment_id
        if full_id in self.recorded:
            try:
                answer = Answer(self.recorded[full_id])
            except ValueError:
                answer = Answer.UNSURE
        else:
            answer = safely_ask(self.opinion, self.view.segments[full_id].text,
                                self._said(full_id, quoted), base.ingredient)
        self.timeline.opinions[full_id] = answer.value
        return answer

    def _added_late(self, forgot: int, late_segment: str) -> None:
        placement = self.placements[forgot]
        self.placements[forgot] = replace(placement, same_as=late_segment)
        if placement.place is Place.MOVED:
            self.timeline.findings.append(note(
                "added_late", late_segment,
                f"She added the {placement.ingredient} late here and carried on.",
                ingredient=placement.ingredient,
            ))

    def _picked(self, base: Placement) -> Placement | None:
        target = step_she_picked(self.view, self.timeline.steps, base.segment_id, base.ingredient)
        return replace(base, place=Place.MOVED, counted=True, after_segment=target) if target else None

    def _at_her_step_or_ask(self, base: Placement, kind: str, message: str) -> int:
        picked = self._picked(base)
        if picked:
            return self._add(picked)
        self._ask_where(base, kind, message)
        return self._add(replace(base, place=Place.ASK, counted=True))

    def _ask_where(self, base: Placement, kind: str, message: str) -> None:
        self.timeline.findings.append(question(
            kind, base.segment_id, message, ingredient=base.ingredient,
            choices=tuple(self._steps_before(base.segment_id)), blocking=True,
        ))

    # A line with no items

    def _place_line(self, full_id: str, label: Label) -> None:
        """ "Chalo ab daal dete hain" after "jeera to pehle daalna tha" adds the jeera."""
        linked = self.view.link(full_id) if label.linked_segment else None
        late = next((index for index in self.forgotten
                     if self.placements[index].segment_id == linked), None)
        if late is not None and label.vessel_event is VesselEvent.ADD and is_step(label):
            self.forgotten.remove(late)
            forgot = self.placements[late]
            self._add(Placement(full_id, None, forgot.ingredient, forgot.name, Place.ADDED_LATE,
                                False, same_as=forgot.segment_id))
            self._added_late(late, full_id)
            return
        self._add(Placement(full_id, None, None, None, Place.NONE, False))

    # End of the recipe

    def _finish(self) -> None:
        findings = self.timeline.findings
        for index in self.waiting:
            placement = self.placements[index]
            findings.append(question(
                "prep_never_added", placement.segment_id,
                f"Did {placement.ingredient} go in? When?", ingredient=placement.ingredient,
                choices=tuple(self.timeline.steps), blocking=False,
            ))
        for index in self.promises:
            placement = self.placements[index]
            findings.append(question(
                "promise_kept", placement.segment_id, f"Did you add {placement.ingredient}?",
                ingredient=placement.ingredient, choices=("yes", "no"),
                blocking=is_risky(placement.name),
            ))
        pool = [(placement.name, index) for index, placement in enumerate(self.placements)
                if placement.name and placement.place in COUNTED_PLACES | {Place.MENTION}]
        for index in self.recaps:
            placement = self.placements[index]
            found = match(placement.name, pool)
            picked = self._picked(placement) if found is None else None
            if picked:
                self.placements[index] = picked
                continue
            if found is None:
                findings.append(question(
                    "recap_only", placement.segment_id,
                    f"When did {placement.ingredient} go in?", ingredient=placement.ingredient,
                    choices=tuple(self.timeline.steps), blocking=is_risky(placement.name),
                ))
                continue
            self.placements[index] = replace(
                placement, same_as=self.placements[found].segment_id)
        if self.recaps:
            first_recap = self.placements[self.recaps[0]].segment_id
            recap_pool = self._pool(self.recaps)
            for index in self._counted_indexes():
                placement = self.placements[index]
                if placement.name and match(placement.name, recap_pool) is None:
                    findings.append(note(
                        "missing_from_recap", first_recap,
                        f"{placement.ingredient} was added but is not in her recap.",
                        ingredient=placement.ingredient,
                    ))
        for placement in self.placements:
            if placement.place is Place.BEFORE_YOU_START:
                findings.append(note(
                    "before_you_start", placement.segment_id,
                    f"Before you start: {self.view.segments[placement.segment_id].text}",
                    ingredient=placement.ingredient,
                ))
        for index in self.forgotten:
            placement = self.placements[index]
            if placement.place is Place.MOVED:
                findings.append(note(
                    "forgotten_in_recording", placement.segment_id,
                    f"{placement.ingredient}: forgotten in this recording.",
                    ingredient=placement.ingredient,
                ))

    # Helpers

    def _add(self, placement: Placement) -> int:
        self.placements.append(placement)
        return len(self.placements) - 1

    def _pool(self, indexes: list[int]) -> list[tuple[frozenset[str], int]]:
        return [(self.placements[index].name, index) for index in indexes
                if self.placements[index].name]

    def _counted_indexes(self) -> list[int]:
        return [index for index, placement in enumerate(self.placements) if placement.counted]

    def _counted_pool(self) -> list[tuple[frozenset[str], int]]:
        return self._pool(self._counted_indexes())

    def _already_counted(self, name: frozenset[str] | None) -> bool:
        return match(name, self._counted_pool()) is not None

    def _steps_before(self, full_id: str) -> list[str]:
        return [step for step in self.timeline.steps if self.view.is_before(step, full_id)]

    def _said(self, full_id: str, positions: tuple[int, ...]) -> str:
        return " ".join(word.text for word in self.view.segments[full_id].words_at(positions))

    def _said_line(self, full_id: str) -> str:
        return self.view.segments[full_id].text
