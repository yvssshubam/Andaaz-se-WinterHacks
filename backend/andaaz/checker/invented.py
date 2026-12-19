"""Nothing invented: everything in a label traces back to her words."""

from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView, bad_positions
from andaaz.contracts import (
    CueSense,
    Label,
    LabelFlag,
    ReadingStatus,
    SegmentType,
    VesselEvent,
)
from andaaz.corrections import first_version, is_correction
from andaaz.recipe_info import gives_recipe_info
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as table
from andaaz.rules.size_words import is_supposing
from andaaz.sizes import read_statement
from andaaz.text import match_key
from andaaz.view import pointed_words

# Words that are never an ingredient. Daal, paav and bel are also foods.
FOODS_TOO = frozenset(map(match_key, ("दाल", "daal", "पाव", "paav", "pav", "pao", "बेल", "bel")))
NOT_INGREDIENTS = (
    table.VERBS | table.PARTICLES | table.OPENERS | table.COOKWARE | frozenset(table.UNITS)
    | frozenset(table.CARDINALS) | frozenset(table.WHOLE_FRACTIONS)
) - FOODS_TOO
JAB = frozenset(match_key(word) for word in ("जब", "jab"))
TAB = frozenset(match_key(word) for word in ("तब", "tab"))


def positions_exist(view: RecipeView) -> Iterable[Issue]:
    for full_id, label in view.labels.items():
        segment = view.segments[full_id]
        for name, positions in bad_positions(segment, label):
            yield view.issue(
                "positions_exist", Level.FAILED, full_id,
                f"{name} is {list(positions)}, but the segment has words 1 to "
                f"{len(segment.words)}. Use each word once, in order.",
            )


def label_is_complete(view: RecipeView) -> Iterable[Issue]:
    """A label must carry what its own type promises."""
    for full_id, _, label in view.labelled():
        problem = _what_is_missing(label)
        if problem:
            yield view.issue("label_is_complete", Level.FAILED, full_id, problem)


def size_statements_are_read(view: RecipeView) -> Iterable[Issue]:
    """The label and code must agree on "ek katori matlab 200 gram". As an amount it would
    add rice she did not add; and a real add must not hide behind a size statement."""
    for full_id, _, label in view.labelled():
        says_a_size = read_statement(view.words(full_id)) is not None
        labelled_so = label.type is SegmentType.SIZE_STATEMENT
        if says_a_size and not labelled_so:
            problem = f"it says what her utensil holds, but type is {label.type.value}."
        elif labelled_so and not says_a_size:
            problem = "type is size_statement, but her words do not plainly give a size."
        elif labelled_so and (label.vessel_event is not VesselEvent.NONE
                              or any(positions for _, positions in pointed_words(label))):
            problem = "a size statement adds nothing: leave items and every word list empty."
        else:
            continue
        yield view.issue("size_statement_fits", Level.FAILED, full_id, problem)


def recipe_info_is_read(view: RecipeView) -> Iterable[Issue]:
    """The label and code must agree on the dish name and servings. Called anything else they
    would be lost; and an ingredient must not hide behind them."""
    for full_id, _, label in view.labelled():
        says_it = gives_recipe_info(view.words(full_id))
        labelled_so = label.type is SegmentType.RECIPE_INFO
        if says_it and not labelled_so:
            problem = f"it gives the dish name or the servings, but type is {label.type.value}."
        elif labelled_so and not says_it:
            problem = "type is recipe_info, but her words plainly give no dish name or servings."
        elif labelled_so and (label.vessel_event is not VesselEvent.NONE
                              or any(positions for _, positions in pointed_words(label))):
            problem = "recipe_info adds nothing: leave items and every word list empty."
        else:
            continue
        yield view.issue("recipe_info_fits", Level.FAILED, full_id, problem)


def _what_is_missing(label: Label) -> str | None:
    if label.type is SegmentType.INGREDIENT_AMOUNT and not label.items:
        return "type is ingredient_amount but items is empty."
    if label.type is SegmentType.NOT_ABOUT_RECIPE and label.items:
        return "type is not_about_recipe but items names an ingredient."
    if label.type is SegmentType.DONE_WHEN_CUE and label.cue_sense is CueSense.NONE:
        return "type is done_when_cue but cue_sense is none."
    needs_cue_words = label.type in {SegmentType.DONE_WHEN_CUE, SegmentType.TEXTURE_TARGET}
    if not label.cue_words and (needs_cue_words or label.cue_sense is not CueSense.NONE):
        return "the cue needs cue_words: point at the words that say it."
    return _flag_problem(label)


def _flag_problem(label: Label) -> str | None:
    """A flag says what was inferred. It must not hide a claim her words do not back."""
    if LabelFlag.VERB_ELIDED in label.flags and (
        label.action_words or label.vessel_event is not VesselEvent.ADD
    ):
        return "verb_elided is only for an add with no verb in her words (action_words empty)."
    if LabelFlag.CUE_SENSE_GUESSED in label.flags and (
        label.type is not SegmentType.DONE_WHEN_CUE or not label.unsure
    ):
        return "cue_sense_guessed is only for a done_when_cue marked unsure."
    if LabelFlag.OPTIONAL in label.flags and (
        label.cue_sense is not CueSense.TASTE or not label.cue_words
    ):
        return "optional needs cue_sense taste and cue_words pointing at her condition."
    return None


def amounts_come_from_the_parser(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        used: set[int] = set()
        for number, item in enumerate(label.items, start=1):
            reading = view.amount(full_id, item.amount_words)
            if reading is None:
                continue
            named = f"item {number} amount_words {list(item.amount_words)}"
            if reading.reason == "several_numbers_here":
                yield view.issue(
                    "amount_from_parser", Level.FAILED, full_id,
                    f"{named} covers more than one amount. Point at one.", reading.positions,
                )
            elif reading.status is ReadingStatus.NOT_AMOUNT:
                yield view.issue(
                    "amount_from_parser", Level.FAILED, full_id,
                    f"{named} is not an amount here ({reading.reason}).", reading.positions,
                )
            elif reading.status is ReadingStatus.PARSED and not reading.is_ingredient_amount:
                yield view.issue(
                    "amount_from_parser", Level.FAILED, full_id,
                    f"{named} is {reading.unit_kind.value}, not an ingredient amount.",
                    reading.positions,
                )
            elif used & set(reading.positions):
                yield view.issue(
                    "amount_shared", Level.QUESTION, full_id,
                    "Two ingredients share one amount. Is it for each, or for both together?",
                    reading.positions, words={"amount": view.said(full_id, reading.positions)},
                )
            used |= set(reading.positions)


def ingredients_are_her_words(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        keys = view.keys(full_id)
        for number, item in enumerate(label.items, start=1):
            if not item.ingredient_words:
                # "Sorry, dedh chammach" does not name the ingredient again
                if label.type is not SegmentType.CORRECTION:
                    yield view.issue(
                        "ingredient_in_her_words", Level.FAILED, full_id,
                        f"item {number} has no ingredient_words.",
                    )
                continue
            named = [keys[position - 1] for position in item.ingredient_words]
            reading = view.amount(full_id, item.amount_words)
            taken = set(reading.positions if reading else item.amount_words)
            said = [view.words(full_id)[position - 1] for position in item.ingredient_words]
            no_food = all(key in NOT_INGREDIENTS or table.is_command(key) for key in named) or \
                any(is_supposing(word) for word in said)  # "maan lo 200 gram"
            if no_food or taken & set(item.ingredient_words):
                yield view.issue(
                    "ingredient_in_her_words", Level.FAILED, full_id,
                    f"item {number} ingredient_words {list(item.ingredient_words)} "
                    "do not name an ingredient.", item.ingredient_words,
                )


def prep_words_describe(view: RecipeView) -> Iterable[Issue]:
    """ "Kate tamatar": prep_words are her participle, right before the ingredient words,
    and never share a word with the ingredient or the amount."""
    for full_id, segment, label in view.labelled():
        keys = view.keys(full_id)
        for number, item in enumerate(label.items, start=1):
            prep = list(item.prep_words)
            if not prep or any(not 1 <= position <= len(segment.words) for position in prep):
                continue  # none, or positions_exist already reports it
            problem = _prep_problem(view, full_id, item, prep, keys)
            if problem:
                yield view.issue("prep_words_describe", Level.FAILED, full_id,
                                 f"item {number} prep_words {prep} {problem}", tuple(prep))


def _prep_problem(view: RecipeView, full_id: str, item, prep: list[int], keys) -> str | None:
    if not item.ingredient_words:
        return "need ingredient_words: prep words describe an ingredient."
    reading = view.amount(full_id, item.amount_words)
    amount = set(reading.positions if reading else item.amount_words)
    if set(prep) & (set(item.ingredient_words) | amount):
        return "share a word with the ingredient or the amount."
    if prep != list(range(prep[0], min(item.ingredient_words))):
        return "must be the words right before the ingredient words."
    if not all(words.is_participle(keys[p - 1]) or keys[p - 1] in table.HUI for p in prep):
        return "are not a participle in her words (kate, uble, kata hua)."
    return None


def amounts_sit_by_their_ingredient(view: RecipeView) -> Iterable[Issue]:
    """In "2 katori chawal 1 chammach namak" the salt never gets the 2 katori."""
    for full_id, _, label in view.labelled():
        spans = [(item.ingredient_words, item.amount_words) for item in label.items]
        for number, (ingredient, amount) in enumerate(spans, start=1):
            if not ingredient or not amount:
                continue
            own = {*ingredient, *amount}
            between = set(range(min(own), max(own))) - own
            for other, (other_ingredient, other_amount) in enumerate(spans, start=1):
                if other == number or not between & {*other_ingredient, *other_amount}:
                    continue
                # Two names said together ("namak aur mirch 1 chammach") are not a crossing
                if set(other_amount) & between or set(amount) != set(other_amount):
                    yield view.issue(
                        "amount_by_its_ingredient", Level.FAILED, full_id,
                        f"item {number} joins an ingredient and an amount with item {other} "
                        "between them.", tuple(sorted(own)),
                    )
                    break


def links_exist(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        if label.linked_segment is None:
            continue
        target = view.link(full_id)
        if target is None or target == full_id:
            yield view.issue(
                "link_exists", Level.FAILED, full_id,
                f"linked_segment {label.linked_segment} is not another segment.",
            )


def cues_follow_their_step(view: RecipeView, whole_recipe: bool) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        if label.type is not SegmentType.DONE_WHEN_CUE:
            continue
        target = view.link(full_id)
        if target is None:
            # "Sunehra hone tak bhuno" names its own step
            if whole_recipe and label.linked_segment is None and not label.action_words:
                yield view.issue("cue_has_a_step", Level.QUESTION, full_id,
                                 "Which step does this cue belong to?", label.cue_words,
                                 words={"her_words": view.segments[full_id].text})
            continue
        step = view.labels.get(target)
        if target == full_id or step is None:
            continue
        if view.is_before(full_id, target) and not _jab_tab(view, full_id, target):
            yield view.issue(
                "cue_after_its_step", Level.FAILED, full_id,
                f"the cue is linked to {label.linked_segment}, which comes later. Link it to the "
                "step before it.",
            )
        elif not _is_a_step(step):
            yield view.issue(
                "cue_after_its_step", Level.FAILED, full_id,
                f"the cue is linked to {label.linked_segment}, which is {step.type.value}, "
                "not a step.",
            )
        elif _on_different_pans(view, full_id, target):
            yield view.issue(
                "cue_on_its_pan", Level.FAILED, full_id,
                f"the cue is on pan {label.vessel} but {label.linked_segment} is on pan "
                f"{step.vessel}.",
            )


def _is_a_step(label: Label) -> bool:
    if label.type is SegmentType.DONE_WHEN_CUE:
        return bool(label.action_words)
    return label.type in {
        SegmentType.STEP, SegmentType.INGREDIENT_AMOUNT, SegmentType.MEANWHILE_PREP,
    }


def _on_different_pans(view: RecipeView, first: str, second: str) -> bool:
    """Pan letters only compare inside one part. Across parts, S07 decides."""
    if view.segments[first].part_number != view.segments[second].part_number:
        return False
    pans = {view.labels[first].vessel, view.labels[second].vessel} - {None}
    return len(pans) == 2


def _jab_tab(view: RecipeView, cue: str, target: str) -> bool:
    """ "Jab jeera chatakne lage, tab pyaaz daalo": the cue may point to the tab step."""
    cue_keys = view.keys(cue)
    jab = next((n for n, key in enumerate(cue_keys) if key in JAB), None)
    if jab is None:
        return False
    start = view.index(cue)
    if any(key in TAB for key in cue_keys[jab:]):
        return view.index(target) == start + 1
    for full_id in view.ids[start + 1:]:
        if any(key in TAB for key in view.keys(full_id)):
            return full_id == target
    return False


def corrections_replace_the_same_ingredient(
    view: RecipeView, whole_recipe: bool
) -> Iterable[Issue]:
    with_amounts = []
    for full_id in view.ids:
        label = view.trusted.get(full_id)
        if label and label.type is SegmentType.CORRECTION:
            issue = _check_correction(view, full_id, label, with_amounts, whole_recipe)
            if issue:
                yield issue
        if _has_an_amount(view, full_id):
            with_amounts.append(full_id)


def _has_an_amount(view: RecipeView, full_id: str) -> bool:
    """Judged by her words first, so a broken label does not hide the amount."""
    label = view.trusted.get(full_id)
    return any(item.amount_words for item in (label.items if label else ())) or any(
        reading.is_ingredient_amount
        or reading.status in {ReadingStatus.SUSPECT, ReadingStatus.UNPARSED}
        for reading in view.readings(full_id)
    )


def _check_correction(view, full_id, label, with_amounts, whole_recipe) -> Issue | None:
    amounts = [view.said(full_id, item.amount_words) for item in label.items if item.amount_words]
    hers = {"her_words": view.segments[full_id].text, "amount": ", ".join(amounts)}
    if not any(item.amount_words for item in label.items):
        return view.issue("correction_target", Level.QUESTION, full_id,
                          "What should this correction change?", words=hers)
    if label.linked_segment is None:
        if not whole_recipe:
            return None  # the join pass may still find it in an earlier part
        return view.issue("correction_target", Level.QUESTION, full_id,
                          "Which amount does this correction replace?",
                          variant="which_amount", words=hers)
    target = view.link(full_id)
    if target is None or target == full_id:
        return None  # links_exist reports it
    if target in view.trusted and view.trusted[target].type is SegmentType.SIZE_STATEMENT:
        return view.issue("correction_target", Level.QUESTION, full_id,
                          "Does this correct the size of your utensil, or an amount in the recipe?",
                          variant="size_or_amount", words=hers)
    if target not in with_amounts:
        return view.issue(
            "correction_target", Level.FAILED, full_id,
            f"linked_segment {label.linked_segment} is not an earlier segment with an amount.",
        )
    if target not in view.trusted:
        # The link may be right: it is the other line's label that is broken
        if not whole_recipe:
            return None
        return view.issue("correction_target", Level.QUESTION, full_id,
                          "The line this corrects was not understood.", words=hers)
    named = [view.ingredient(full_id, item.ingredient_words)
             for item in label.items if item.ingredient_words]
    if not named:
        # With no ingredient named, she is correcting the amount she just said
        if first_version(view, target) != first_version(view, with_amounts[-1]):
            return view.issue(
                "correction_target", Level.FAILED, full_id,
                f"the correction names no ingredient, so it replaces the last amount before it, "
                f"not {label.linked_segment}.",
            )
        if len(view.labels[target].items) > 1:
            return view.issue("correction_target", Level.QUESTION, full_id,
                              "Which of these amounts does the correction replace?",
                              variant="which_amount", words=hers)
        return None
    for name in named:
        if not _same_ingredient(view, name, target, with_amounts):
            return view.issue(
                "correction_target", Level.FAILED, full_id,
                f"the correction names {' '.join(sorted(name))}, which is not the ingredient in "
                f"{label.linked_segment}.",
            )
    return None


def ingredients_corrected(view: RecipeView, full_id: str) -> list[frozenset[str]]:
    """Ingredients a line is about. A correction inherits them from its first version."""
    if full_id not in view.trusted:
        return []
    own = [view.ingredient(full_id, item.ingredient_words)
           for item in view.trusted[full_id].items if item.ingredient_words]
    if own or not is_correction(view, full_id):
        return own
    first = first_version(view, full_id)
    if first not in view.trusted:
        return []
    return [view.ingredient(first, item.ingredient_words)
            for item in view.trusted[first].items if item.ingredient_words]


def _same_ingredient(view, name, target, with_amounts) -> bool:
    """The same name, or a shorter form of it ("mirch" for "hari mirch") when no
    earlier line has exactly the name she used."""
    if name in ingredients_corrected(view, target):
        return True
    if any(name in ingredients_corrected(view, earlier) for earlier in with_amounts):
        return False
    return any(name <= other or other <= name for other in ingredients_corrected(view, target))


def adds_are_not_hidden_in_a_cue(view: RecipeView) -> Iterable[Issue]:
    """ "2 katori paani daalo" labelled as a cue would lose the amount."""
    for full_id, _, label in view.labelled():
        if label.vessel_event is not VesselEvent.ADD:
            continue
        for reading in view.readings(full_id):
            in_item = any(set(reading.positions) & set(item.amount_words) for item in label.items)
            in_cue = set(reading.positions) & set(label.cue_words)
            if reading.is_ingredient_amount and in_cue and not in_item:
                yield view.issue(
                    "number_is_used", Level.FAILED, full_id,
                    f"words {list(reading.positions)} are an amount she adds, not a cue.",
                    reading.positions,
                )
