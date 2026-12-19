"""Phases and steps in plain code (measuring doc, "How phases and steps are made").

Steps: every action she did, in the order she did it. Adds in a row into the same pan become one
step, up to four ingredients, when nothing at all was said between them that could be a wait. "Haan
ab ho gaya" is no action: it ends a cue, and is listed in `said_done`. The text is her own sentences;
titles stay empty until S11.

Phases: what she got ready forms the Ingredients phase. Cooking is grouped by pan, in the order the
pans were started; a pan started while another was still in use is "meanwhile". When something is
poured into a pan from one that was started after it, that pan's later steps are a new phase,
because they can only be done after the other pan's. A dish made in one pan is split by stage instead: a new phase starts
with the first add after a done cue was met. If she never said it was done, the boundary is marked
unclear. It is not asked about: there is no approved wording for that question yet.

Nothing is left out. A line that cannot stand anywhere yet (a forgotten item, a cue with no step)
is in `waiting` with its reason.
"""

from dataclasses import dataclass, field

from andaaz.contracts import (
    Label,
    LabelFlag,
    Line,
    Phase,
    PhaseKind,
    SegmentType,
    Step,
    TimeTag,
    VesselEvent,
    VesselRole,
)
from andaaz.done_moment import Verdict, classify
from andaaz.state import RecipeState
from andaaz.timeline import Place, is_step
from andaaz.view import RecipeView

# A guess: more ingredients than this in one step is hard to follow while cooking
MOST_INGREDIENTS_IN_A_STEP = 4
CUE_TYPES = frozenset({SegmentType.DONE_WHEN_CUE, SegmentType.TEXTURE_TARGET})
# Places whose ingredient is at home in another line, so this line must not show it again
SHOWN_ELSEWHERE = frozenset({Place.MOVED, Place.ADDED_LATE, Place.MENTION, Place.RECAP,
                             Place.PROMISE})


@dataclass(frozen=True)
class Waiting:
    segment_id: str
    why: str  # place_unknown, cue_without_step


@dataclass(frozen=True)
class Plan:
    phases: tuple[Phase, ...]
    steps: tuple[Step, ...]
    waiting: tuple[Waiting, ...]
    said_done: tuple[str, ...] = ()  # "haan ab ho gaya": the end of a cue, not a step


@dataclass
class _Draft:
    """A step while it is being built. The numbers come last."""

    segment_ids: list[str]
    pan: str | None
    preparing: bool = False
    cues: list[str] = field(default_factory=list)
    moved: list[str] = field(default_factory=list)

    @property
    def first(self) -> str:
        return self.segment_ids[0]


@dataclass
class _Group:
    """A phase while it is being built."""

    pan: str | None
    steps: list[_Draft]
    unclear: bool = False
    meanwhile_with: int | None = None


def is_listed(label: Label) -> bool:
    """ "Aaj humein chahiye: ...": an ingredient she names before cooking, not an add."""
    return (bool(label.items) and label.time_tag is TimeTag.NONE and not label.action_words
            and label.vessel_event is VesselEvent.NONE
            and label.type in {SegmentType.INGREDIENT_AMOUNT, SegmentType.STEP})


def is_prepared(state: RecipeState, full_id: str) -> bool:
    return any(placement.place in {Place.SIDE, Place.BEFORE_YOU_START}
               for placement in state.timeline.at(full_id))


def only_says_done(view: RecipeView, full_id: str) -> bool:
    return not view.trusted[full_id].items and classify(view.keys(full_id)) == Verdict.DONE


def poured_in(state: RecipeState, pan: str | None, full_ids: list[str]) -> bool:
    """Did something from another pan go into this pan in one of these lines?"""
    return any(event.pan == pan and event.source and event.segment_id in full_ids
               for event in state.kitchen.events)


def plan(view: RecipeView, state: RecipeState, lines: list[Line]) -> Plan:
    return _Planner(view, state, lines).run()


class _Planner:
    def __init__(self, view: RecipeView, state: RecipeState, lines: list[Line]):
        self.view, self.state = view, state
        self.lines_of: dict[str, list[Line]] = {}
        for line in lines:
            self.lines_of.setdefault(line.segment_id, []).append(line)
        self.waiting: list[Waiting] = []
        self.said_done: list[str] = []

    def run(self) -> Plan:
        drafts = self._drafts()
        self._attach_cues(drafts)
        self._attach_moved(drafts)
        drafts = self._merge(drafts)
        preparing = [draft for draft in drafts if draft.preparing]
        groups = self._groups([draft for draft in drafts if not draft.preparing])
        return self._number(preparing, groups)

    # Steps

    def _drafts(self) -> list[_Draft]:
        drafts = []
        for full_id in self.view.ids:
            label = self.view.trusted.get(full_id)
            if label is None or is_listed(label):
                continue
            if is_prepared(self.state, full_id):
                drafts.append(_Draft([full_id], self.state.kitchen.pan_of(full_id), preparing=True))
            elif is_step(label) and only_says_done(self.view, full_id):
                self.said_done.append(full_id)
            elif is_step(label) and not self._says_nothing_new(full_id, label):
                drafts.append(_Draft([full_id], self.state.kitchen.pan_of(full_id)))
            elif any(p.place is Place.ASK for p in self.state.timeline.at(full_id)):
                self.waiting.append(Waiting(full_id, "place_unknown"))
        return drafts

    def _says_nothing_new(self, full_id: str, label: Label) -> bool:
        """The forgotten jeera was moved to its step, so "chalo ab daal dete hain" is not one."""
        placements = self.state.timeline.at(full_id)
        return bool(label.items) and all(
            placement.place in SHOWN_ELSEWHERE and self._is_moved(placement) for placement in placements)

    def _is_moved(self, placement) -> bool:
        return placement.place is not Place.ADDED_LATE or any(
            other.place is Place.MOVED for other in self.state.timeline.at(placement.same_as))

    def _attach_cues(self, drafts: list[_Draft]) -> None:
        by_segment = {full_id: draft for draft in drafts for full_id in draft.segment_ids}
        for full_id, _, label in self.view.labelled():
            if label.type not in CUE_TYPES or full_id in by_segment:
                continue
            draft = by_segment.get(self.view.link(full_id))
            if draft is None:
                self.waiting.append(Waiting(full_id, "cue_without_step"))
            else:
                draft.cues.append(full_id)
                draft.cues.sort(key=self.view.index)

    def _attach_moved(self, drafts: list[_Draft]) -> None:
        by_segment = {full_id: draft for draft in drafts for full_id in draft.segment_ids}
        for placement in self.state.timeline.placements:
            if placement.place is not Place.MOVED:
                continue
            draft = by_segment.get(placement.after_segment)
            if draft is None:
                self.waiting.append(Waiting(placement.segment_id, "place_unknown"))
            elif placement.segment_id not in draft.moved:
                draft.moved.append(placement.segment_id)

    def _merge(self, drafts: list[_Draft]) -> list[_Draft]:
        merged: list[_Draft] = []
        for draft in drafts:
            if merged and self._one_step(merged[-1], draft):
                merged[-1].segment_ids += draft.segment_ids
                merged[-1].cues += draft.cues
                merged[-1].moved += draft.moved
            else:
                merged.append(draft)
        return merged

    def _one_step(self, first: _Draft, second: _Draft) -> bool:
        """Two adds in a row into one pan. Not when something has to happen in between (a cue),
        or when one of them is done only sometimes."""
        if first.preparing or second.preparing or first.cues or first.pan != second.pan or \
                first.pan is None or self._may_wait_between(first, second):
            return False
        full_ids = [*first.segment_ids, *second.segment_ids]
        return (
            all(self._plain_add(full_id) for full_id in full_ids)
            and len({self.view.segments[full_id].part_number for full_id in full_ids}) == 1
            and sum(len(self.view.trusted[full_id].items) for full_id in full_ids)
            <= MOST_INGREDIENTS_IN_A_STEP
            and not poured_in(self.state, first.pan, full_ids)
        )

    def _may_wait_between(self, first: _Draft, second: _Draft) -> bool:
        """A cue said between two adds ("jab jeera chatakne lage"), or a line nobody understood,
        which may have been one."""
        between = range(self.view.index(first.segment_ids[-1]) + 1, self.view.index(second.first))
        labels = [self.view.trusted.get(self.view.ids[index]) for index in between]
        return any(label is None or label.type in CUE_TYPES for label in labels)

    def _plain_add(self, full_id: str) -> bool:
        label = self.view.trusted[full_id]
        return (label.vessel_event is VesselEvent.ADD and bool(label.items)
                and not any(line.only_if for line in self.lines_of.get(full_id, []))
                and LabelFlag.OPTIONAL not in label.flags)

    # Phases

    def _groups(self, drafts: list[_Draft]) -> list[_Group]:
        groups: list[_Group] = []
        current: dict[str, _Group] = {}  # the group each pan is in now
        by_stage = len({draft.pan for draft in drafts if draft.pan}) <= 1
        for draft in drafts:
            # A step whose pan is still a question stays with the step before it, marked unsure
            group = current.get(draft.pan) if draft.pan else (groups[-1] if groups else None)
            stage = self._stage_before(group, draft) if by_stage and group else None
            poured = group is not None and group is not groups[-1] and poured_in(
                self.state, draft.pan, draft.segment_ids)
            if group is None or stage or poured:
                group = _Group(draft.pan, [], unclear=stage == "unclear")
                groups.append(group)
            if draft.pan:
                group.pan = group.pan or draft.pan
                current[draft.pan] = group
            group.steps.append(draft)
        for number, group in enumerate(groups):
            group.meanwhile_with = next(
                (earlier for earlier in range(number - 1, -1, -1)
                 if self._goes_on_after(groups[earlier], group)), None)
        return groups

    def _goes_on_after(self, earlier: _Group, later: _Group) -> bool:
        return self.view.is_before(later.steps[0].first, earlier.steps[-1].first)

    def _stage_before(self, group: _Group, draft: _Draft) -> str | None:
        """ "Masala bhun gaya, ab sabzi daalo": clear when she said it was done, unclear when she
        only moved on."""
        cues = {cue for step in group.steps[-1:] for cue in step.cues} | \
            {full_id for step in group.steps[-1:] for full_id in step.segment_ids}
        adds = any(self.view.trusted[full_id].vessel_event is VesselEvent.ADD
                   for full_id in draft.segment_ids)
        if not adds:
            return None
        for moment in self.state.done_moments:
            if moment.cue_segment in cues and moment.shown:
                return "clear" if moment.how == "confirmation" else "unclear"
        return None

    # Numbers

    def _number(self, preparing: list[_Draft], groups: list[_Group]) -> Plan:
        phases, steps = [], []
        listed = tuple(number for full_id, _, label in self.view.labelled() if is_listed(label)
                       for number in self._line_numbers([full_id]))
        if preparing or listed:
            phases.append(Phase(1, PhaseKind.INGREDIENTS, line_numbers=listed))
            steps += [self._step(number, 1, draft) for number, draft in enumerate(preparing, start=1)]
        first = len(phases) + 1
        for index, group in enumerate(groups):
            number = first + index
            pan = self.state.kitchen.pans.get(group.pan) if group.pan else None
            phases.append(Phase(
                number, PhaseKind.COOKING, pan=group.pan,
                role=pan.role if pan else VesselRole.UNLABELLED,
                pan_words=pan.her_words if pan else None, boundary_unclear=group.unclear,
                meanwhile_with=None if group.meanwhile_with is None else first + group.meanwhile_with))
            for draft in group.steps:
                steps.append(self._step(len(steps) + 1, number, draft))
        return Plan(tuple(phases), tuple(steps), tuple(self.waiting), tuple(self.said_done))

    def _step(self, step_number: int, phase: int, draft: _Draft) -> Step:
        return Step(
            step_number=step_number, phase=phase, segment_ids=tuple(draft.segment_ids),
            sentences=tuple(self.view.segments[full_id].text for full_id in draft.segment_ids),
            line_numbers=self._line_numbers([*draft.segment_ids, *draft.moved]),
            cue_segments=tuple(draft.cues), moved_here=tuple(draft.moved),
            meanwhile=any(self.view.trusted[full_id].time_tag is TimeTag.MEANWHILE_PREP
                          for full_id in draft.segment_ids),
            pan_unsure=draft.pan is None and not draft.preparing,
        )

    def _line_numbers(self, full_ids: list[str]) -> tuple[int, ...]:
        """Her final amount stands where the ingredient was first said. An item that is at home
        in another step is left out here."""
        numbers = []
        for full_id in full_ids:
            at_home = {placement.item: placement for placement in self.state.timeline.at(full_id)}
            for index, line in enumerate(self.lines_of.get(full_id, [])):
                placement = at_home.get(index)
                elsewhere = placement is not None and placement.place in SHOWN_ELSEWHERE - {Place.MOVED}
                if not (elsewhere and self._is_moved(placement)):
                    numbers.append(line.replaced_by or line.line_number)
        return tuple(numbers)
