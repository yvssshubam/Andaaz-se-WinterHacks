"""Done moments (measuring doc, "Finding the done moment" and "Edge cases").

A cue stays open on its pan. Later lines about the same pan are visits, read from
her words with fixed tables (kitchen_words): not yet ("abhi nahi hua", "thoda aur",
"lagbhag"), done ("ho gaya", "tel chhod diya", "seeti aa gayi") or a check
("dekhte hain"). Lines about other pans never close it.

The done moment is the first of: her confirmation about this pan, her next action
on this pan, the end of the video. At the end of the video it is "not shown being
completed" and goes to review; the app never decides doneness.

A visit that names no pan belongs to the open cue only when exactly one cue is open.
"Pyaaz kat gaya" belongs to the meanwhile task. Durations are "in her recording",
never across a gap between parts, and never when she confirms within 30 seconds
(the cue was explained after it was done: one frame, no strip, no time).
"""

from dataclasses import dataclass, field
from itertools import pairwise

from andaaz.checker.view import RecipeView
from andaaz.contracts import SegmentType
from andaaz.findings import Finding, note, question
from andaaz.rules import kitchen_words as kitchen
from andaaz.rules import labeller_words as words
from andaaz.timeline import Place, Timeline, is_step
from andaaz.vessels import Kitchen

EXPLAINED_AFTER_S = 30.0


class Verdict:
    NOT_YET = "not_yet"
    DONE = "done"
    CHECK = "check"


@dataclass(frozen=True)
class Visit:
    segment_id: str
    verdict: str


@dataclass(frozen=True)
class DoneMoment:
    cue_segment: str
    pan: str | None
    start_segment: str  # the step the cue is on, or the cue itself
    start: float
    visits: tuple[Visit, ...]
    done_segment: str | None  # None at the end of the video
    done_at: float
    how: str  # confirmation, next_action, end_of_video
    explained_after: bool = False
    moved_on_early: bool = False
    duration: float | None = None  # seconds "in her recording"

    @property
    def shown(self) -> bool:
        return self.how != "end_of_video"


@dataclass
class _Open:
    cue: str
    pan: str | None
    start_segment: str
    visits: list[Visit] = field(default_factory=list)


def classify(keys: list[str]) -> str | None:
    """What a line says about a pan's progress, if anything."""
    if any(key in kitchen.NOT_A_VISIT or any(key.startswith(stem) for stem in words.FORGOT)
           for key in keys):
        return None
    pairs = list(pairwise(keys))
    negated_hua = bool(set(keys) & kitchen.NOT_WORDS) and bool(set(keys) & kitchen.HUA)
    if (set(keys) & kitchen.LAGBHAG or negated_hua
            or any(first in kitchen.THODA and second in kitchen.AUR for first, second in pairs)
            or any(first in words.NOW and second in kitchen.NOT_WORDS for first, second in pairs)):
        return Verdict.NOT_YET
    if any(first in kitchen.DONE_STEMS and second in kitchen.PAST_AUX for first, second in pairs):
        return Verdict.DONE
    if any(first in kitchen.READY and (second in words.COPULA or second in words.HO)
           for first, second in pairs):
        return Verdict.DONE
    if any(key.startswith(stem) for key in keys for stem in kitchen.CHECK_STEMS):
        return Verdict.CHECK
    return None


def find(view: RecipeView, timeline: Timeline, kitchen_state: Kitchen
         ) -> tuple[list[DoneMoment], list[Finding]]:
    return _Finder(view, timeline, kitchen_state).run()


class _Finder:
    def __init__(self, view: RecipeView, timeline: Timeline, kitchen_state: Kitchen):
        self.view = view
        self.timeline = timeline
        self.kitchen = kitchen_state
        self.open: list[_Open] = []
        self.moments: list[DoneMoment] = []
        self.findings: list[Finding] = []
        self.side_names = [placement.name for placement in timeline.placements
                           if placement.name and placement.place in
                           {Place.SIDE, Place.BEFORE_YOU_START}]

    def run(self) -> tuple[list[DoneMoment], list[Finding]]:
        for full_id in self.view.ids:
            label = self.view.trusted.get(full_id)
            if label is not None and label.type is SegmentType.DONE_WHEN_CUE:
                self._open_cue(full_id)
                continue
            verdict = classify(self.view.keys(full_id))
            if verdict:
                self._visit(full_id, verdict)
            elif label is not None:
                for pan in self._acted_on(full_id, label):
                    self._close_all(pan, full_id, "next_action")
        last = self.view.segments[self.view.ids[-1]] if self.view.ids else None
        for cue in list(self.open):
            self._close(cue, None, "end_of_video", last.end if last else 0.0)
        return self.moments, self.findings

    def _open_cue(self, full_id: str) -> None:
        linked = self.view.link(full_id)
        start = linked if linked and self.view.is_before(linked, full_id) else full_id
        self.open.append(_Open(full_id, self.kitchen.pan_of(full_id), start))

    def _visit(self, full_id: str, verdict: str) -> None:
        if verdict == Verdict.DONE and self._about_prep(full_id):
            return  # "pyaaz kat gaya": the meanwhile task, not the pan
        assignment = self.kitchen.assignments.get(full_id)
        if assignment and assignment.pan and "words" in assignment.signals:
            cues = [cue for cue in self.open if cue.pan == assignment.pan]
        elif len(self.open) == 1:
            cues = list(self.open)
        else:
            cues = []  # no anchor: she picks the frame on review
        for cue in cues:
            cue.visits.append(Visit(full_id, verdict))
            if verdict == Verdict.DONE:
                self._close(cue, full_id, "confirmation")

    def _about_prep(self, full_id: str) -> bool:
        keys = self.view.keys(full_id)
        prep = any(key.startswith(stem) for key in keys
                   for stem in words.PREP_STEMS | words.PARTICIPLE_STEMS)
        return prep or any(name & set(keys) for name in self.side_names)

    def _acted_on(self, full_id: str, label) -> set[str]:
        """Pans this line does something to: its own pan, and a pan poured out of."""
        pans = {event.source for event in self.kitchen.events
                if event.segment_id == full_id and event.source}
        physical = any(placement.place in {Place.STEP, Place.ADDED_LATE}
                       for placement in self.timeline.at(full_id))
        if physical or (is_step(label) and not label.items):
            pan = self.kitchen.pan_of(full_id)
            if pan:
                pans.add(pan)
        return pans

    def _close_all(self, pan: str, full_id: str, how: str) -> None:
        for cue in [cue for cue in self.open if cue.pan == pan]:
            self._close(cue, full_id, how)

    def _close(self, cue: _Open, done_segment: str | None, how: str,
               done_at: float | None = None) -> None:
        self.open.remove(cue)
        start = self.view.segments[cue.start_segment].start
        if done_at is None:
            done_at = self.view.segments[done_segment].start
        same_part = done_segment is not None and (
            self.view.segments[done_segment].part_number
            == self.view.segments[cue.start_segment].part_number)
        # Times restart in every part, so "within 30 s" only compares inside one part
        explained_after = how == "confirmation" and same_part and \
            done_at - start <= EXPLAINED_AFTER_S
        duration = done_at - start if same_part and not explained_after and how != \
            "end_of_video" else None
        moved_on = how == "next_action" and bool(cue.visits) and \
            cue.visits[-1].verdict == Verdict.NOT_YET
        moment = DoneMoment(cue.cue, cue.pan, cue.start_segment, start, tuple(cue.visits),
                            done_segment, done_at, how, explained_after, moved_on, duration)
        self.moments.append(moment)
        cue_text = self.view.segments[cue.cue].text
        if how == "end_of_video" and cue.pan is not None:
            # A cue with no step yet is already asked about (cue_has_a_step)
            self.findings.append(question(
                "done_not_shown", cue.cue,
                f"When was it ready ('{cue_text}')? Not shown being completed.",
                blocking=False,
            ))
        if moved_on:
            self.findings.append(note(
                "moved_on_early", done_segment,
                f"She moved on before the cue was met ('{cue_text}').",
            ))
