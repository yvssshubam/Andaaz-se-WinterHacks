"""The agent's tools on one recipe. Each takes and returns plain data, as in schemas/agent_tools.json.

The model is offered two of them in its first run (get_segment, ask_cook) and one in a reply run
(match_replies). Everything else is called by our own code: each call by the model costs a request,
and the free limit is 100 a day. The picture tools (S13) work on the frames the clips step cut;
measure_frame (S14) has the palm container measure one of them again at its original size.

No tool gives the model a number to pass on, and none lets it answer for her: ask_cook picks question
numbers, match_replies only suggests, and publish needs her tap.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import cache

from andaaz import answers as her
from andaaz import question_plan
from andaaz.contracts import Question
from andaaz.cook_memory import EMPTY, CookMemory
from andaaz.draft import Draft, DraftFailedItsCheck, build_draft
from andaaz.kitchen_set import (
    KitchenVessel,
    LinkState,
    VesselLink,
    name_key,
)
from andaaz.model_client import BACKEND, shape_problem
from andaaz.palm import PalmRatio, Range
from andaaz.palm_frames import frame_place
from andaaz.palm_input import NotAFrame, frame_from_plain
from andaaz.picture_tools import PictureBox, PictureRefused
from andaaz.question_plan import PlanRefused, QuestionPlan
from andaaz.saved_parts import SavedRecipe
from andaaz.sensitive import dish_context
from andaaz.sizes import size_text
from andaaz.state import work_out
from andaaz.utensil_links import Held

FIRST_RUN, REPLY_RUN, CODE, LATER = "first_run", "reply_run", "code", "later"
MOST_LINES_AT_ONCE = 10
LINES_AROUND = 2
MOST_TOOL_CALLS = 20  # in one run, refused ones included


class ToolRefused(ValueError):
    """The call cannot be done. The message goes back to the caller and never holds her words."""


class TooManyToolCalls(ToolRefused):
    """The run ends here. What the code chose stands."""


class NotBuiltYet(NotImplementedError):
    """A tool, or part of one, that comes in a later session. It never returns made-up data."""


@cache
def specs() -> dict[str, dict]:
    path = BACKEND / "schemas" / "agent_tools.json"
    return {tool["name"]: tool for tool in json.loads(path.read_text(encoding="utf-8"))["tools"]}


def offered_in(run: str) -> list[dict]:
    return [spec for spec in specs().values() if spec["offered"] == run]


@dataclass
class RecipeNow:
    """Everything one run works on. The saved labels and her answers; the draft follows from them."""

    recipe: SavedRecipe
    recipe_id: str = ""
    edited: bool = False
    tapped_servings: int | None = None
    memory: CookMemory = EMPTY
    answers: dict[str, her.HerAnswer] = field(default_factory=dict)  # by question key
    cards: tuple[tuple[str, ...], ...] = ()  # every card she was shown: the question keys on it
    tips_asked: tuple[str, ...] = ()
    left_out: frozenset[str] = frozenset()  # questions she was not asked, so they count as skipped
    held: tuple[Held, ...] = ()  # her utensils measured against her hand (the palm step, S14)

    def build(self) -> Draft:
        return build_draft(self.recipe, self.edited, self.tapped_servings, self.answers.values(),
                           self.memory, self.recipe_id, self.held)

    @property
    def closed(self) -> set[str]:
        """Skipped questions, and tips she gave. The checker decides about the rest: it stops raising
        a question once it is settled, and goes on after "nahi", until she says the amount."""
        return {key for key, given in self.answers.items()
                if given.skipped or given.kind in her.TIP_KINDS} | self.left_out


def _ratio(row: Mapping) -> PalmRatio:
    try:
        ratio = PalmRatio(Range(row["low"], row["high"]), row["shape_doubt"], row["usual_grip"])
    except ValueError:
        raise ToolRefused("a palm ratio is a range, low and high, never one number") from None
    if not 0 <= ratio.shape_doubt < ratio.error:
        raise ToolRefused("the part from her palm's shape is inside the range")
    return ratio


class Toolbox:
    def __init__(self, now: RecipeNow, draft: Draft | None = None,
                 publisher: Callable[[Draft], None] | None = None, pictures: PictureBox | None = None,
                 measurer: Callable[[str], dict] | None = None):
        self.now = now
        self.measurer = measurer  # the palm container, for this recipe. None where it is not wired up
        self.pictures = pictures  # the frames the clips step cut. None for audio only or no pictures
        self.draft = draft or now.build()
        self.publisher = publisher  # saves the published recipe. None until it is wired up
        self.plan: QuestionPlan | None = None  # set when ask_cook is accepted
        self.replies: tuple[Question, ...] = ()  # the questions of a reply run, numbered as shown
        self.calls: list[str] = []

    def call(self, name: str, arguments: Mapping) -> dict:
        """Any tool, by name. Raises ToolRefused or NotBuiltYet."""
        spec = specs().get(name)
        if spec is None:
            raise ToolRefused("there is no such tool")
        if len(self.calls) >= MOST_TOOL_CALLS:
            raise TooManyToolCalls(f"this run has used its {MOST_TOOL_CALLS} tool calls")
        self.calls.append(name)
        problem = shape_problem(dict(arguments), spec["parameters"])
        if problem:
            raise ToolRefused(f"the arguments do not fit: {problem}")
        if spec["offered"] == LATER:
            raise NotBuiltYet(f"{name} is not built yet (session {spec['built_in']})")
        return getattr(self, name)(**arguments)

    @property
    def dish_kind(self) -> str:
        return dish_context(self.draft.view).kind

    # Looking

    def get_open_issues(self) -> dict:
        return {"questions": [self._shown(question) for question in self.open_questions],
                "tips": [self._shown(tip) for tip in self.open_tips]}

    @property
    def open_questions(self) -> list[Question]:
        return [q for q in self.draft.questions if q.key not in self.now.closed]

    @property
    def open_tips(self) -> list[Question]:
        return [tip for tip in self.draft.tips if tip.key not in self.now.closed]

    def _shown(self, question: Question) -> dict:
        return {
            "number": question.question_number, "type": question.kind, "line": question.segment_id,
            "asks": question.text, "must_be_asked": question.key in self.must_ask,
            "choices": list(question.choices), "guess": question.prefilled,
            "buttons": [button.text for button in question.buttons],
        }

    def get_segment(self, lines: list[str]) -> dict:
        view = self.draft.view
        if not 1 <= len(lines) <= MOST_LINES_AT_ONCE:
            raise ToolRefused(f"ask for 1 to {MOST_LINES_AT_ONCE} lines")
        unknown = [line for line in lines if line not in view.segments]
        if unknown:
            raise ToolRefused(f"{len(unknown)} of these lines do not exist")
        wanted = sorted({near for line in lines for near in range(
            max(0, view.index(line) - LINES_AROUND),
            min(len(view.ids), view.index(line) + LINES_AROUND + 1))})
        return {"lines": [self._line(view.ids[index]) for index in wanted]}

    def _line(self, full_id: str) -> dict:
        segment, label = self.draft.view.segments[full_id], self.draft.view.trusted.get(full_id)
        step = next((step.step_number for step in self.draft.plan.steps
                     if full_id in (*step.segment_ids, *step.cue_segments)), None)
        return {"line": full_id, "her_words": segment.text, "step": step,
                "read_as": label.type.value if label else "not understood",
                "clip": {"part": segment.part_number, "start": segment.start, "end": segment.end}}

    def get_kitchen_set(self) -> dict:
        return {"utensils": [self._utensil(vessel) for vessel in self.now.memory.kitchen]}

    @staticmethod
    def _utensil(vessel: KitchenVessel) -> dict:
        known = vessel.size.low is not None
        return {"id": vessel.vessel_id, "unit": vessel.unit, "her_names": list(vessel.names),
                "size_state": vessel.size.state.value, "size": size_text(vessel.size) if known else None}

    def get_dictionary(self) -> dict:
        return {"words": [{"her_word": word, "means": name}
                          for word, name in self.now.memory.aliases.items()]}

    def group_vessels_in_recipe(self) -> dict:
        return {"groups": [{"her_words": group.name, "lines": list(group.line_numbers),
                            **self._link(group.link)} for group in self.draft.utensils],
                "by": "her words"}

    def compare_to_kitchen_set(self, name: str, palm_ratio: Mapping | None) -> dict:
        """palm_ratio: one more clip of it, as a range. Without it, what the recipe knows already."""
        group = next((group for group in self.draft.utensils
                      if name_key(group.name) == name_key(name)), None)
        if group is None:
            raise ToolRefused("no line of this recipe names such a utensil")
        if palm_ratio is not None:
            held = (*self.now.held, Held(group.line_numbers[0], _ratio(palm_ratio)))
            group = next(one for one in replace(self.now, held=held).build().utensils
                         if one.line_numbers == group.line_numbers)
        hand = group.palm
        return {**self._link(group.link), "her_hand": hand.result.value if hand else None,
                "could_be": list(hand.could_be) if hand else []}

    @staticmethod
    def _link(link: VesselLink) -> dict:
        """counts_for_grams is true only after her confirmation or with a name that is its own. Never
        for a match by palm ratio, however sure."""
        return {"utensil": link.vessel.vessel_id if link.vessel else None, "link": link.state.value,
                "counts_for_grams": link.confirmed and link.state is not LinkState.ASSUMED}

    # Pictures (S13)

    def _picture_box(self) -> PictureBox:
        if self.pictures is None:
            raise ToolRefused("no pictures were cut for this recipe (audio only, or not cut)")
        return self.pictures

    def find_frames(self, line: str, seconds_before: float, seconds_after: float, most: int) -> dict:
        try:
            return self._picture_box().find_frames(self.draft.view, line, seconds_before, seconds_after, most)
        except PictureRefused as error:
            raise ToolRefused(str(error)) from None

    def look_at_frame(self, frame: str) -> dict:
        try:
            return self._picture_box().look_at_frame(frame)
        except PictureRefused as error:
            raise ToolRefused(str(error)) from None

    def compare_frames(self, cue_line: str, frames: list[str]) -> dict:
        try:
            return self._picture_box().compare_frames(
                self.draft.view, work_out(self.draft.view).done_moments, cue_line, frames)
        except PictureRefused as error:
            raise ToolRefused(str(error)) from None

    def measure_frame(self, frame: str) -> dict:
        """Raw positions of one frame, exactly as docs/palm-input.md says: her hand's points and the rim
        oval, never a width, a ratio or a size. palm.py turns them into a range; nothing else may."""
        if self.measurer is None:
            raise ToolRefused("hand measuring is not available for this recipe")
        try:
            part, _ = frame_place(frame)
        except ValueError:
            raise ToolRefused("there is no such frame") from None
        if part not in {segment.part_number for segment in self.draft.view.segments.values()}:
            raise ToolRefused("there is no such frame")
        try:
            record = self.measurer(frame)
            frame_from_plain(record)
        except NotAFrame:
            raise ToolRefused("the measurement did not come back as a frame record") from None
        except ValueError as error:
            raise ToolRefused(str(error)) from None
        return record

    # Asking

    def code_plan(self) -> QuestionPlan:
        return question_plan.choose(self.draft.questions, self.draft.tips, self.now.closed,
                                    self.now.cards, self.now.tips_asked)

    @property
    def must_ask(self) -> frozenset[str]:
        return question_plan.must_ask(self.open_questions, self.code_plan())

    def ask_cook(self, questions: list[dict], tips: list[int], note: str) -> dict:
        if self.plan is not None:
            raise ToolRefused("the questions are already chosen")
        try:
            plan = question_plan.read_plan({"questions": questions, "tips": tips, "note": note},
                                           self.open_questions, self.open_tips, self.must_ask)
        except PlanRefused as error:
            raise ToolRefused(str(error)) from None
        self.plan = plan
        return {"accepted": True, "questions": len(plan.cards), "tips": len(plan.tips)}

    def match_replies(self, matches: list[dict]) -> dict:
        """A suggestion beside what she typed. Her typed words stay her answer until she taps."""
        found: dict[str, str] = {}
        for row in matches:
            if not 1 <= row["reply"] <= len(self.replies):
                raise ToolRefused(f"there is no reply {row['reply']}")
            question = self.replies[row["reply"] - 1]
            if question.key in found:
                raise ToolRefused(f"reply {row['reply']} is matched twice")
            if row["choice"] is None:
                continue
            if row["choice"] not in question.choices:
                raise ToolRefused(f"the choice for reply {row['reply']} is not one of its choices")
            found[question.key] = row["choice"]
        for key, choice in found.items():
            self.now.answers[key] = replace(self.now.answers[key], suggestion=choice)
        return {"accepted": True, "matched": len(found)}

    # Changing, checking, publishing

    def apply_answer(self, question: str, tapped: str | None, typed: str | None, skipped: bool) -> dict:
        """Her answer, never the model's. If the recipe no longer passes with it, the answer is not
        kept and the draft stays as it was."""
        asked = next((q for q in (*self.draft.questions, *self.draft.tips) if q.key == question), None)
        before = self.now.answers.get(question)
        if asked is None:
            if before is None or skipped or not (tapped or typed):
                raise ToolRefused("this question is not open")
            asked = her.asked_again(before)  # she changes an answer she gave earlier
        if skipped and (tapped is not None or typed is not None):
            raise ToolRefused("a skip has no answer")
        try:
            given = her.skip(asked, before) if skipped else her.answer(asked, tapped, typed)
        except her.NotAnAnswer as error:
            raise ToolRefused(str(error)) from None
        return self.keep(given)

    def keep(self, given: her.HerAnswer) -> dict:
        """One answer of hers into the recipe, or ToolRefused and nothing changes."""
        changed = replace(self.now, answers={**self.now.answers, given.key: given})
        try:
            draft = changed.build()
        except DraftFailedItsCheck:
            raise ToolRefused("the recipe does not pass its checks with this answer") from None
        self.now, self.draft = changed, draft
        return self._state()

    def run_checker(self) -> dict:
        """From the saved words again, so nothing that was changed in memory can pass."""
        try:
            self.draft = self.now.build()
        except DraftFailedItsCheck as error:
            return {"passed": False, "failed": str(error).split("; "), "waiting_for_her": []}
        return self._state()

    def _state(self) -> dict:
        """Waiting: blocking questions she was asked, or that there is still room to ask."""
        asked = {key for card in self.now.cards for key in card} | set(self.code_plan().asked)
        return {"passed": True, "failed": [],
                "waiting_for_her": [q.question_number for q in self.open_questions
                                    if q.blocking and q.key in asked]}

    def publish(self, her_tap: bool) -> dict:
        """Her tap, every check passed, and no blocking question open that she was asked. Those she
        skipped, or was never asked, are published in her words and marked unconfirmed."""
        if not her_tap:
            return {"published": False, "why": ["only she can publish"]}
        state = self.run_checker()
        if not state["passed"]:
            return {"published": False, "why": state["failed"]}
        if state["waiting_for_her"]:
            return {"published": False, "why": ["a question is still open"]}
        if self.publisher is None:
            raise NotBuiltYet("saving a published recipe is not built yet")
        self.publisher(self.draft)
        return {"published": True, "why": []}
