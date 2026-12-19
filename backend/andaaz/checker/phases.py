"""Phases and steps, before they are saved: nothing dropped, nothing twice, nothing made up.

These are rules of their own, not a second run of the builder, so a mistake in phases.py shows.
"""

from collections import Counter
from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import Line, PhaseKind, VesselEvent
from andaaz.lines import lines_for_card
from andaaz.phases import (
    CUE_TYPES,
    MOST_INGREDIENTS_IN_A_STEP,
    Plan,
    is_prepared,
    only_says_done,
)
from andaaz.state import RecipeState
from andaaz.text import match_key
from andaaz.timeline import Place


def check_phases(
    view: RecipeView, state: RecipeState, lines: Iterable[Line], plan: Plan
) -> list[Issue]:
    return _Checker(view, state, list(lines), plan).run()


class _Checker:
    def __init__(self, view: RecipeView, state: RecipeState, lines: list[Line], plan: Plan):
        self.view, self.state, self.lines, self.plan = view, state, lines, plan
        self.issues: list[Issue] = []
        self.phases = {phase.phase_number: phase for phase in plan.phases}

    def run(self) -> list[Issue]:
        self._numbers_and_order()
        if any(full_id not in self.view.segments for step in self.plan.steps
               for full_id in (*step.segment_ids, *step.cue_segments, *step.moved_here)):
            self._failed("step_is_hers", None, "a step points at no line of hers.")
            return self.issues  # the rules below read her words
        for step in self.plan.steps:
            self._her_words(step)
            self._one_pan(step)
            self._fits_in_one_step(step)
        self._every_action_once()
        self._every_cue_once()
        self._every_ingredient_once()
        self._poured_after_it_was_made()
        self._nothing_made_up()
        return self.issues

    def _failed(self, rule: str, full_id: str | None, message: str) -> None:
        if full_id in self.view.segments:
            self.issues.append(self.view.issue(rule, Level.FAILED, full_id, message))
        else:
            self.issues.append(Issue(rule, Level.FAILED, message, full_id))

    def _numbers_and_order(self) -> None:
        if [step.step_number for step in self.plan.steps] != list(range(1, len(self.plan.steps) + 1)):
            self._failed("steps_in_order", None, "steps are not numbered 1, 2, 3.")
        if [phase.phase_number for phase in self.plan.phases] != list(range(1, len(self.plan.phases) + 1)):
            self._failed("steps_in_order", None, "phases are not numbered 1, 2, 3.")
        order = [step.phase for step in self.plan.steps]
        if order != sorted(order) or not set(order) <= set(self.phases):
            self._failed("steps_in_order", None, "steps do not follow their phases.")
        for phase in self.plan.phases:
            firsts = [self.view.index(step.segment_ids[0]) for step in self.plan.steps
                      if step.phase == phase.phase_number and step.segment_ids
                      and step.segment_ids[0] in self.view.segments]
            if firsts != sorted(firsts):
                self._failed("steps_in_order", None,
                             f"phase {phase.phase_number} is not in the order she cooked.")
            if not firsts and not phase.line_numbers:
                self._failed("steps_in_order", None, f"phase {phase.phase_number} is empty.")

    def _her_words(self, step) -> None:
        first = step.segment_ids[0] if step.segment_ids else None
        said = tuple(self.view.segments[full_id].text for full_id in step.segment_ids)
        if not said or step.sentences != said:
            self._failed("step_is_hers", first, f"step {step.step_number} is not in her words.")
            return
        shown = Counter(match_key(word) for sentence in step.sentences for word in sentence.split())
        for full_id in step.segment_ids:
            keys = self.view.keys(full_id)
            verbs = [keys[p - 1] for p in self.view.trusted[full_id].action_words] \
                if full_id in self.view.trusted else []
            if any(not shown[verb] for verb in verbs):
                self._failed("step_keeps_her_verb", full_id,
                             f"step {step.step_number} lost an action she said.")

    def _one_pan(self, step) -> None:
        phase = self.phases.get(step.phase)
        if phase is None or phase.kind is PhaseKind.INGREDIENTS:
            return
        for full_id in step.segment_ids:
            pan = self.state.kitchen.pan_of(full_id)
            if pan != phase.pan and not (pan is None and step.pan_unsure):
                self._failed("step_on_its_pan", full_id,
                             f"step {step.step_number} is on pan {pan}, its phase on {phase.pan}.")

    def _fits_in_one_step(self, step) -> None:
        if len(step.segment_ids) < 2:
            return
        labels = [self.view.trusted.get(full_id) for full_id in step.segment_ids]
        if any(label is None or label.vessel_event is not VesselEvent.ADD for label in labels) or \
                sum(len(label.items) for label in labels) > MOST_INGREDIENTS_IN_A_STEP:
            self._failed("step_is_one_action", step.segment_ids[0],
                         f"step {step.step_number} joins more than a few adds in a row.")
        between = self.view.ids[self.view.index(step.segment_ids[0]):
                                self.view.index(step.segment_ids[-1])]
        labels = [self.view.trusted.get(full_id) for full_id in between]
        if any(label is None or label.type in CUE_TYPES for label in labels):
            self._failed("step_is_one_action", step.segment_ids[0],
                         f"step {step.step_number} hides a moment she waited for.")

    def _every_action_once(self) -> None:
        shown = Counter(full_id for step in self.plan.steps for full_id in step.segment_ids)
        waiting = {row.segment_id for row in self.plan.waiting}
        for full_id, times in shown.items():
            if times > 1:
                self._failed("step_counted_once", full_id, "this action is in two steps.")
        moved = {placement.segment_id for placement in self.state.timeline.placements
                 if placement.place is Place.MOVED}
        listed = {line.segment_id for line in self.lines if self._in_the_list(line)}
        needed = set(self.state.timeline.steps) | {
            full_id for full_id in self.view.trusted if is_prepared(self.state, full_id)}
        said_done = {full_id for full_id in self.plan.said_done if full_id in self.view.trusted
                     and only_says_done(self.view, full_id)}
        for full_id in sorted(needed - set(shown) - waiting - listed - said_done, key=self.view.index):
            placements = self.state.timeline.at(full_id)
            late_for_a_move = placements and all(
                placement.place is Place.ADDED_LATE and placement.same_as in moved
                for placement in placements)
            if not late_for_a_move:
                self._failed("every_action_has_a_step", full_id, "she did this, but no step shows it.")

    def _in_the_list(self, line: Line) -> bool:
        return any((line.replaced_by or line.line_number) in phase.line_numbers
                   for phase in self.plan.phases)

    def _every_cue_once(self) -> None:
        shown = Counter(full_id for step in self.plan.steps
                        for full_id in (*step.cue_segments, *step.segment_ids))
        waiting = {row.segment_id for row in self.plan.waiting}
        for full_id, _, label in self.view.labelled():
            if label.type in CUE_TYPES and shown[full_id] + (full_id in waiting) != 1:
                self._failed("every_cue_has_a_step", full_id, "this cue is in no step, or in two.")
        for step in self.plan.steps:
            for cue in step.cue_segments:
                if self.view.link(cue) not in step.segment_ids:
                    self._failed("every_cue_has_a_step", cue,
                                 f"this cue does not belong to step {step.step_number}.")

    def _every_ingredient_once(self) -> None:
        on_card = {line.line_number: line for line in lines_for_card(self.lines)}
        shown = Counter(number for step in self.plan.steps for number in step.line_numbers)
        for number in shown:
            if number not in on_card:
                self._failed("step_shows_her_amount", None,
                             f"line {number} does not exist, or she corrected it.")
            elif shown[number] > 1:
                self._failed("step_counted_once", on_card[number].segment_id,
                             f"line {number} is in two steps.")
        by_segment: dict[str, list[Line]] = {}
        for line in self.lines:
            by_segment.setdefault(line.segment_id, []).append(line)
        waiting = {row.segment_id for row in self.plan.waiting}
        for placement in self.state.timeline.placements:
            found = by_segment.get(placement.segment_id, [])
            if not placement.counted or placement.item is None or placement.item >= len(found) or \
                    placement.segment_id in waiting:
                continue
            line = found[placement.item]
            number = line.replaced_by or line.line_number
            if not shown[number] and not self._in_the_list(line):
                self._failed("every_ingredient_in_a_step", placement.segment_id,
                             f"line {number} goes into the dish, but no step shows it.")

    def _poured_after_it_was_made(self) -> None:
        """The tadka is made before the step that pours it."""
        step_of = {full_id: step.step_number for step in self.plan.steps for full_id in step.segment_ids}
        for event in self.state.kitchen.events:
            if not event.source or event.segment_id not in step_of:
                continue
            for item in event.items:
                if step_of.get(item.segment_id, 0) > step_of[event.segment_id]:
                    self._failed("steps_in_order", event.segment_id,
                                 "something is poured in before the step that makes it.")

    def _nothing_made_up(self) -> None:
        for phase in self.plan.phases:
            pan = self.state.kitchen.pans.get(phase.pan) if phase.pan else None
            if phase.title or phase.pan_words != (pan.her_words if pan else None):
                self._failed("phase_name_is_hers", None,
                             f"phase {phase.phase_number} has a name she never gave.")
            if phase.meanwhile_with is not None and not self._overlap(phase):
                self._failed("meanwhile_is_real", None,
                             f"phase {phase.phase_number} does not overlap the other one.")
        for step in self.plan.steps:
            if step.title:
                self._failed("phase_name_is_hers", None, f"step {step.step_number} has a made-up title.")

    def _overlap(self, phase) -> bool:
        first = [self.view.index(step.segment_ids[0]) for step in self.plan.steps
                 if step.phase == phase.phase_number]
        other = [self.view.index(step.segment_ids[0]) for step in self.plan.steps
                 if step.phase == phase.meanwhile_with]
        return bool(first and other) and other[0] < first[0] < other[-1]
