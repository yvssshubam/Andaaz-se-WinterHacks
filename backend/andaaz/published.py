"""The published recipe, out/{recipe}/recipe.json: all the learner page and cook mode read.

It is public, so it holds only what the card shows. English first, her words beside it. Grams only
where card.py allows them, servings scaled here (servings.py) so the page does no arithmetic, and
every picture and clip named by its kept key. checker/card.py proves it before it is saved.

Cook mode walks `steps` in order. Words on screen ("about 40 s in her recording", the phase names)
are the page's: this file holds the facts.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction

from andaaz import sensitive, texture
from andaaz.card import CardAmount, shown_fits_the_card
from andaaz.contracts import (
    CueSense,
    LabelFlag,
    Line,
    PhaseKind,
    SegmentType,
    Step,
    TextureFamily,
)
from andaaz.draft import Draft, servings_to_plain
from andaaz.english import english_amount, english_line
from andaaz.kitchen_set import CONFIRMED_STATES, LinkState
from andaaz.lines import amount_for_card, amount_to_scale, lines_for_card
from andaaz.rules import english_words as table
from andaaz.servings import ADD_SLOWLY, factor_for, scaled
from andaaz.state import work_out
from andaaz.timeline import Place

VERSION = 1
MOST_SERVINGS_OFFERED = 12
WITHOUT_A_BASE = (1, 2)  # "make 2x": nothing more is honest
# A sure match by her hand names the utensil, and never gives grams. An assumed one shows units only
UTENSIL_SHOWN = CONFIRMED_STATES | {LinkState.BY_PALM}
AMOUNT_CLIP_PURPOSES = frozenset({"sensitive", "unclear_amount"})


@dataclass(frozen=True)
class Media:
    """What the earlier steps cut and kept (CLIP# items, the PICTURES item, her utensil pictures)."""

    loops: Sequence[dict] = ()  # {phase, part_number, start, end, key}
    clips: Sequence[dict] = ()  # {segment_id, purpose, key}
    pictures: dict = field(default_factory=dict)  # pictures.for_publishing
    utensil_photos: dict[str, str] = field(default_factory=dict)  # vessel id -> key


def build_card(draft: Draft, recipe_id: str, published_at: str, media: Media,
               english_title: str = "") -> dict:
    view = draft.view
    state = work_out(view)
    on_card = {line.line_number: line for line in lines_for_card(draft.lines) if line.ingredient}
    options = servings_options(draft)
    found = sensitive.find(view, state.timeline)
    amount_clips = {row["segment_id"]: row["key"] for row in media.clips
                    if row["purpose"] in AMOUNT_CLIP_PURPOSES}
    lines = {str(number): _line(draft, line, found, amount_clips, media, options)
             for number, line in on_card.items()}

    steps, waiting = [], [{"segment_id": one.segment_id, "why": one.why} for one in draft.plan.waiting]
    done_clips = {row["segment_id"]: row["key"] for row in media.clips
                  if row["purpose"] not in AMOUNT_CLIP_PURPOSES | {"aise"}}
    for step in draft.plan.steps:
        cues = []
        for full_id in step.cue_segments:
            cue = _cue(draft, state, full_id, done_clips, media)
            if cue is None:  # "aisa hona chahiye" with no picture and no answer: never a bare "like this"
                waiting.append({"segment_id": full_id, "why": "her_target_not_shown"})
            else:
                cues.append(cue)
        steps.append(_step(draft, step, lines, cues))

    return {
        "version": VERSION, "recipe_id": recipe_id, "published_at": published_at,
        "title": {"her_words": draft.title or "", "english": english_title},
        "servings": {"base": servings_to_plain(draft.servings), "options": options},
        "before_you_start": _before_you_start(view, state),
        "phases": _phases(draft, lines, media),
        "lines": lines,
        "steps": steps,
        "waiting": [{**one, "her_words": view.segments[one["segment_id"]].text} for one in waiting
                    if one["segment_id"] in view.segments],
        "not_understood": list(draft.not_understood),
        "missing_parts": list(draft.missing_parts),
        "cooks_tips": _cooks_tips(draft, steps),
        "unconfirmed": [{"key": question.key, "kind": question.kind, "segment_id": question.segment_id, "about": question.about}
                        for question in draft.questions],
    }


def servings_options(draft: Draft) -> list[dict]:
    """With her base number, "for 1" to "for 12" and twice hers. Without one, only 1x and 2x."""
    base = draft.servings
    if base is None or base.low != base.high or base.low.denominator != 1:
        return [{"factor": str(factor), "servings": None, "unit": None} for factor in WITHOUT_A_BASE]
    hers = int(base.low)
    wanted = sorted({*range(1, MOST_SERVINGS_OFFERED + 1), hers, 2 * hers})
    return [{"factor": str(factor_for(base, number)), "servings": number, "unit": base.unit}
            for number in wanted]


def _line(draft: Draft, line: Line, found: sensitive.Sensitive, amount_clips: dict, media: Media,
          options: list[dict]) -> dict:
    view = draft.view
    english = english_line(line, view.settings.aliases)
    amount = draft.card_amounts.get(line.line_number, CardAmount(None))
    name = view.ingredient_name(line.ingredient)
    reason = found.reason_for(name)
    # A correction has no clip of its own: the pinch is on screen where she first added it
    segments = [line.segment_id, *(old.segment_id for old in draft.lines
                                   if old.replaced_by == line.line_number)]
    clip = next((amount_clips[full_id] for full_id in reversed(segments) if full_id in amount_clips), None)
    grams = draft.grams.get(line.line_number) if amount.grams else None
    said = amount_for_card(line)
    heard = amount_to_scale(line)
    return {
        "number": line.line_number,
        "segment_id": line.segment_id,
        "her_words": view.segments[line.segment_id].text,
        "ingredient": {"english": english.name, "translated": english.translated,
                       "her_words": line.ingredient},
        "prep": {"english": [table.PARTICIPLES[one][0] for one in english.prep], "her_words": line.prep},
        "amount": {
            "english": _english_of(heard),
            "her_words": said,
            "with_fill": amount.words,
            "grams": None if grams is None else _grams(grams),
            "hint": amount.hint,
        },
        "utensil": _utensil(draft, line.line_number, media),
        "sensitive": None if reason is None else {
            "reason": reason, "note": ADD_SLOWLY, "her_answer": _her_sensitive_answer(view, name)},
        "her_clip": clip,
        "only_if": line.only_if,
        "optional": LabelFlag.OPTIONAL in line.flags,
        "unconfirmed": any(question.segment_id in segments for question in draft.questions),
        "scaled": {option["factor"]: _scaled(heard, said, Fraction(option["factor"]), grams, reason is not None)
                   for option in options},
    }


def _english_of(amount) -> str | None:
    said = english_amount(amount)
    return None if said is None else said.text


def _grams(grams) -> dict:
    low, high = grams.shown
    return {"text": grams.text, "low": low, "high": high, "source": grams.source}


def _scaled(heard, said: str | None, factor: Fraction, grams, is_sensitive: bool) -> dict:
    result = scaled(heard, said, factor, is_sensitive)
    english = None
    if result.low is not None:
        english = _english_of(replace(heard, low=result.low, high=result.high))
    grams_here = None if grams is None else _grams(grams.scaled(factor))
    if grams_here is not None and not shown_fits_the_card(grams_here["low"], grams_here["high"]):
        grams_here = None  # too wide once rounded: her units only at this scale
    return {"english": english, "her_words": result.her_words, "less_than_one": result.less_than_one,
            "grams": grams_here, "note": result.note}


def _utensil(draft: Draft, line_number: int, media: Media) -> dict | None:
    group = next((one for one in draft.utensils if line_number in one.line_numbers), None)
    if group is None or group.link.vessel is None or group.link.state not in UTENSIL_SHOWN:
        return None
    vessel = group.link.vessel
    return {"her_name": vessel.names[0] if vessel.names else group.name, "unit": vessel.unit,
            "photo": media.utensil_photos.get(vessel.vessel_id)}


def _her_sensitive_answer(view, name: frozenset[str]) -> str | None:
    return next((answer for word, answer in view.settings.sensitive_answers.items()
                 if view.ingredient_name(word) == name and answer.strip().lower() not in sensitive.NOT_A_YES),
                None)


def _step(draft: Draft, step: Step, lines: dict, cues: list[dict]) -> dict:
    view = draft.view
    row = draft.english.get(step.step_number, {})
    numbers = [number for number in step.line_numbers if str(number) in lines]
    return {
        "number": step.step_number,
        "phase": step.phase,
        "meanwhile": step.meanwhile,
        "pan_unsure": step.pan_unsure,
        "text": row.get("text"),
        "text_by": row.get("by"),
        # The sentence has her amounts in it: at another scale the page must say so
        "amounts_in_text": any(lines[str(number)]["amount"]["her_words"] for number in numbers),
        "segment_ids": list(step.segment_ids),
        "her_words": [view.segments[full_id].text for full_id in step.segment_ids],
        "line_numbers": numbers,
        "cues": cues,
    }


def _cue(draft: Draft, state, full_id: str, done_clips: dict, media: Media) -> dict | None:
    """None only for a texture target with nothing to show yet."""
    view = draft.view
    label = view.trusted[full_id]
    target = None
    if label.type is SegmentType.TEXTURE_TARGET:
        target = texture.texture_on_card(view, full_id, view.settings.texture_answers.get(full_id))
        if target is None and full_id not in media.pictures.get("aise", {}):
            return None
    moment = next((one for one in state.done_moments if one.cue_segment == full_id), None)
    picture = next((row for row in media.pictures.get("cues", ()) if row["cue_segment"] == full_id), None) \
        or media.pictures.get("aise", {}).get(full_id) or {}
    watch = picture.get("clip")
    if watch is None and moment and moment.how == "confirmation":
        watch = done_clips.get(moment.done_segment)
    return {
        "segment_id": full_id,
        "sense": None if label.cue_sense is CueSense.NONE else label.cue_sense.value,
        "her_words": view.segments[full_id].text,
        "target": target,
        "target_family": None if label.texture_family in {TextureFamily.NONE, TextureFamily.UNSURE}
        else label.texture_family.value,
        "seconds_in_her_recording": draft.durations.get(full_id),
        "evidence": picture.get("evidence"),
        "card_words": picture.get("card_words"),
        "start_frame": picture.get("start_frame"),
        "visit_frames": list(picture.get("visit_frames", ())),
        "done_frame": picture.get("done_frame"),
        "watch_clip": watch,
    }


def _before_you_start(view, state) -> list[dict]:
    found = dict.fromkeys(placement.segment_id for placement in state.timeline.placements
                          if placement.place is Place.BEFORE_YOU_START)
    return [{"segment_id": full_id, "her_words": view.segments[full_id].text} for full_id in found]


def _phases(draft: Draft, lines: dict, media: Media) -> list[dict]:
    phases = []
    for phase in draft.plan.phases:
        steps = [step for step in draft.plan.steps if step.phase == phase.phase_number]
        by_number = {line.line_number: line.replaced_by or line.line_number for line in draft.lines}
        numbers = dict.fromkeys(
            str(number) for number in
            [*(by_number[number] for number in phase.line_numbers),
             *(number for step in steps for number in step.line_numbers)])
        phases.append({
            "number": phase.phase_number,
            "kind": phase.kind.value,
            "role": phase.role.value,
            "pan_words": phase.pan_words,
            "meanwhile_with": phase.meanwhile_with,
            "boundary_unclear": phase.boundary_unclear,
            "loop": None if phase.kind is PhaseKind.INGREDIENTS else _loop(draft, phase.phase_number,
                                                                           steps, media.loops),
            "line_numbers": [int(number) for number in numbers if number in lines],
            "step_numbers": [step.step_number for step in steps],
        })
    return phases


def _loop(draft: Draft, phase_number: int, steps: list[Step], loops: Sequence[dict]) -> str | None:
    """The loops are cut once. Her later answers can renumber the phases, so a loop belongs to the
    phase whose own lines it shows, not to the one with its old number."""
    said = [draft.view.segments[full_id] for step in steps
            for full_id in (*step.segment_ids, *step.cue_segments)]
    best, most = None, 0.0
    for loop in sorted(loops, key=lambda one: one["phase"] != phase_number):
        times = [(one.start, one.end) for one in said if one.part_number == loop["part_number"]]
        if not times:
            continue
        overlap = min(loop["end"], max(end for _, end in times)) - max(loop["start"], min(s for s, _ in times))
        if overlap > most:
            best, most = loop["key"], overlap
    return best


def _cooks_tips(draft: Draft, steps: list[dict]) -> list[dict]:
    """Her answers, shown apart from what the recording showed, and never turned into a time."""
    step_of = {full_id: step["number"] for step in steps
               for full_id in (*step["segment_ids"], *(cue["segment_id"] for cue in step["cues"]))}
    tips = []
    for key, answer in draft.cooks_tips.items():
        kind, place, about = key.split("|")
        tips.append({"kind": kind, "about": about or None, "step_number": step_of.get(place),
                     "her_words": answer})
    return tips
