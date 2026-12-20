"""Pan and done-moment rules (measuring doc, "Pans: identity, role and contents").

Label rules run on every part. The state rules replay a worked-out kitchen: every
ingredient is in one pan at a time, contents never jump without an event, no pan is
chosen without evidence (never by position alone), and a done moment comes from its
own pan, with no duration across a part gap or for a cue explained after the fact.
"""

from collections import Counter
from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import VesselEvent, question_key
from andaaz.done_moment import DoneMoment
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.vessels import Kitchen

ENOUGH_ALONE = frozenset({"words", "only_pan", "linked_step", "her_answer"})


def pan_letters_agree(view: RecipeView) -> Iterable[Issue]:
    """Inside one part, one letter is one pan: one cookware word per letter, and the same
    pan name ("chhoti kadhai") never gets a second letter unless she says "dusri"."""
    for part in view.parts:
        kinds_by_letter: dict[str, set[str]] = {}
        letters_by_name: dict[tuple[str, ...], set[str]] = {}
        for full_id in view.ids:
            label = view.trusted.get(full_id)
            if label is None or not label.vessel or \
                    view.segments[full_id].part_number != part.part_number:
                continue
            keys = view.keys(full_id)
            cookware = [p for p in label.vessel_words if keys[p - 1] in numbers.COOKWARE]
            if not cookware:
                continue
            first = cookware[0]
            size = (keys[first - 2],) if first > 1 and keys[first - 2] in numbers.UNIT_SIZES \
                else ()
            name = (*size, keys[first - 1])
            another = any(keys[p - 1] in words.SECOND_PAN for p in label.vessel_words)
            kinds = kinds_by_letter.setdefault(label.vessel, set())
            kinds.add(keys[first - 1])
            letters = letters_by_name.setdefault(name, set())
            clash = bool(letters - {label.vessel}) and not another
            letters.add(label.vessel)
            if len(kinds) > 1 or clash:
                yield view.issue(
                    "pan_letters_agree", Level.FAILED, full_id,
                    f"pan {label.vessel} is also another pan in this part. Use one letter "
                    "per pan she names.",
                )


def transfers_name_what_moves(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        if label.vessel_event is VesselEvent.TRANSFER and not any(
            item.ingredient_words for item in label.items
        ):
            yield view.issue("transfer_names_source", Level.FAILED, full_id,
                             "a transfer must point at her words for what moves (the tadka, "
                             "the dal, the pan).")


def check_kitchen(view: RecipeView, kitchen: Kitchen) -> list[Issue]:
    issues: list[Issue] = []
    contents: dict[str, list] = {letter: [] for letter in kitchen.pans}

    def failed(rule: str, full_id: str, message: str) -> None:
        issues.append(view.issue(rule, Level.FAILED, full_id, message))

    for event in kitchen.events:
        if event.pan not in contents or (event.source and event.source not in contents):
            failed("contents_need_an_event", event.segment_id, "an event names no known pan.")
            continue
        if event.kind == "transfer":
            source = contents[event.source]
            if event.portion is None:
                for item in event.items:
                    if item in source:
                        source.remove(item)
                    else:
                        failed("contents_need_an_event", event.segment_id,
                               f"{item.her_words} moves out of pan {event.source}, "
                               "where it never was.")
            contents[event.pan].extend(event.items)
            continue
        for item in event.items:
            # The same added item (her line and name), not just the same name: salt may go
            # into two pans as two adds
            elsewhere = [letter for letter, held in contents.items()
                         if letter != event.pan and any(
                             (other.name, other.segment_id) == (item.name, item.segment_id)
                             and not other.split for other in held)]
            if elsewhere and not item.split:
                failed("one_pan_at_a_time", event.segment_id,
                       f"{item.her_words} is already in pan {elsewhere[0]}: it needs a transfer.")
            contents[event.pan].append(item)

    split_sources = {event.source for event in kitchen.events if event.portion is not None}
    for letter, pan in kitchen.pans.items():
        if letter in split_sources:
            continue  # the replay keeps split parts; the kitchen empties the source at a whole
        if Counter((item.name, item.segment_id) for item in contents[letter]) != \
                Counter((item.name, item.segment_id) for item in pan.contents):
            last = [a.segment_id for a in kitchen.assignments.values() if a.pan == letter]
            failed("contents_need_an_event", last[-1] if last else view.ids[-1],
                   f"pan {letter} holds something no add or transfer put there.")

    for assignment in kitchen.assignments.values():
        if assignment.pan is None:
            continue
        signals = set(assignment.signals)
        if "her_answer" in signals and not _she_picked(view, assignment):
            failed("assignment_has_evidence", assignment.segment_id,
                   f"pan {assignment.pan} is marked as her answer, but she gave none.")
        # The thread alone is allowed only as an assumption shown for her to change
        assumed = signals == {"thread"} and assignment.assumed and assignment.review
        enough = signals & ENOUGH_ALONE or {"thread", "video"} <= signals or assumed
        if not enough:
            alone = "position alone" if signals <= {"position"} else "one signal"
            failed("assignment_has_evidence", assignment.segment_id,
                   f"pan {assignment.pan} was chosen on {alone}; she must be asked.")
    return issues


def _she_picked(view: RecipeView, assignment) -> bool:
    asked = question_key("which_pan", assignment.segment_id)
    return any(key.startswith(asked) and answer == assignment.pan
               for key, answer in view.settings.her_answers.items())


def check_done_moments(view: RecipeView, kitchen: Kitchen,
                       moments: Iterable[DoneMoment]) -> list[Issue]:
    issues: list[Issue] = []
    for moment in moments:
        def failed(rule: str, message: str, moment=moment) -> None:
            issues.append(view.issue(rule, Level.FAILED, moment.cue_segment, message))

        done = moment.done_segment
        if done is not None and done not in view.segments:
            failed("done_on_its_pan", "the done moment is not a line of her recording.")
            continue
        if done is not None:
            done_pan = kitchen.pan_of(done)
            poured_out = {event.source for event in kitchen.events if event.segment_id == done}
            if done_pan not in (None, moment.pan) and moment.pan not in poured_out:
                failed("done_on_its_pan",
                       f"the done moment {done} is about pan {done_pan}, not pan {moment.pan}.")
            if not view.is_before(moment.cue_segment, done):
                failed("done_on_its_pan", "the done moment comes before the cue.")
        if moment.duration is not None:
            if done is None or view.segments[done].part_number != \
                    view.segments[moment.start_segment].part_number:
                failed("duration_in_one_part",
                       "a duration is never measured across a gap between parts.")
            elif moment.explained_after:
                failed("duration_in_one_part",
                       "a cue confirmed within 30 seconds has no duration.")
    return issues
