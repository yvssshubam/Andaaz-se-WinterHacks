"""The planted-error suite: every error must be caught, and nothing else may fail.

Cases live in tests/eval/planted_errors/. They start from a clean recipe, so each
case must produce exactly the failures it lists.
"""

import dataclasses
from fractions import Fraction

import pytest
from andaaz.card import CardAmount, card_amount
from andaaz.checker import (
    CheckSettings,
    Level,
    check_recipe,
    join_only_added_links,
    read_answer,
)
from andaaz.checker.grams import check_cards, check_grams
from andaaz.checker.recipe_info import check_saved_info
from andaaz.checker.time_tags import check_timeline
from andaaz.checker.vessels import check_done_moments, check_kitchen
from andaaz.checker.view import RecipeView
from andaaz.contracts import (
    AmountReading,
    Label,
    ReadingStatus,
    SizeState,
    UtensilSize,
    from_plain,
    to_plain,
)
from andaaz.grams import GramRange, GramsEngine
from andaaz.lines import ReplacedLine, build_lines, lines_for_card
from andaaz.numbers import read_amounts
from andaaz.recipe_info import recipe_info
from andaaz.servings import answered_servings
from andaaz.sizes import UtensilLink
from andaaz.state import work_out
from andaaz.timeline import Place
from andaaz.vessels import Item
from checker_helpers import (
    correct_lines,
    found,
    full_label,
    labelled_recipe,
    parts_from,
    raw_labels,
    read_json,
)


def cases(name):
    return [pytest.param(case, id=case["name"])
            for case in read_json(f"eval/planted_errors/{name}.json")]


def plant(labels, case):
    """Apply a case to clean labels. Returns a list, because labels may repeat."""
    changed = [(full_id, {**label, **case.get("set", {}).get(full_id, {})})
               for full_id, label in labels.items() if full_id not in case.get("drop", [])]
    changed += [(full_id, labels[full_id]) for full_id in case.get("repeat", [])]
    return changed


def planted_parts(recipe, labels):
    """parts_from takes one label per id, so repeated labels are added afterwards."""
    first = {}
    repeated = []
    for full_id, label in labels:
        if full_id in first:
            repeated.append(full_id)
        first.setdefault(full_id, label)
    parts = parts_from(recipe, first)
    for full_id in repeated:
        number = int(full_id[1])
        index = next(n for n, part in enumerate(parts) if part.part_number == number)
        part = parts[index]
        again = next(label for label in part.labels if part.full_id(label.segment_id) == full_id)
        parts[index] = dataclasses.replace(part, labels=(*part.labels, again))
    return parts


@pytest.mark.parametrize("case", cases("labels"))
def test_planted_label_errors(case):
    parts = planted_parts(case["recipe"], plant(raw_labels(case["recipe"]), case))
    assert found(check_recipe(parts).failures) == {tuple(pair) for pair in case["expect"]}


@pytest.mark.parametrize("case", cases("lines"))
def test_planted_line_errors(case):
    parts = parts_from(case["recipe"], raw_labels(case["recipe"]))
    lines = correct_lines(parts)
    index = next(n for n, line in enumerate(lines) if line.segment_id == case["segment"])
    line = dataclasses.replace(lines[index], **case.get("set", {}))
    if "amount_read_from" in case:
        words = case["amount_read_from"].split()
        (amount,) = read_amounts(words)
        line = dataclasses.replace(
            line, amount=amount, amount_text=" ".join(words[p - 1] for p in amount.positions)
        )
    if "amount_values" in case:
        low, high = map(Fraction, case["amount_values"])
        old = line.amount
        line = dataclasses.replace(line, amount=AmountReading(
            ReadingStatus.PARSED, old.positions, low, high, old.unit, old.unit_kind,
        ))
    if case.get("repeat"):
        lines.append(line)
    elif case.get("drop"):
        del lines[index]
    else:
        lines[index] = line
    segment_id = case.get("expect_segment", case["segment"])
    assert found(check_recipe(parts, lines).failures) == {
        (rule, segment_id) for rule in case["expect"]
    }


@pytest.mark.parametrize("case", cases("join"))
def test_planted_join_errors(case):
    recipe = "labels_two_parts"
    clean = raw_labels(recipe)
    before = {full_id: {**label, **case.get("before", {}).get(full_id, {})}
              for full_id, label in clean.items()}
    # The two links between parts are what the join is there to add
    for full_id in ("P2S1", "P2S3"):
        before[full_id] = {**before[full_id], "linked_segment": None}
    after = planted_parts(recipe, plant(clean, case))
    if "drop_part" in case:
        after = [part for part in after if part.part_number != case["drop_part"]]
    issues = join_only_added_links(parts_from(recipe, before), after)
    assert {issue.segment_id for issue in issues} == set(case["expect"])
    assert {(issue.rule, issue.level) for issue in issues} == {("join_only_links", Level.FAILED)}


@pytest.mark.parametrize("case", cases("answers"))
def test_planted_answer_errors(case):
    label = {**full_label("S1", {"type": "step"}), **case.get("set", {})}
    label.pop(case.get("remove"), None)
    labels, (issue,) = read_answer({"labels": [label]}, 1)
    assert labels == []
    assert (issue.rule, issue.level, issue.segment_id) == ("label_shape", Level.FAILED, "P1S1")
    assert case["message"] in issue.message


class FixedPans:
    def __init__(self, answers):
        self.answers = answers

    def which_pan(self, segment_id, candidates):
        return self.answers.get(segment_id)


def state_failures(view, state):
    return [*check_timeline(view, state.timeline), *check_kitchen(view, state.kitchen),
            *check_done_moments(view, state.kitchen, state.done_moments)]


def plant_state(state, plant):
    """Tamper with a worked-out recipe state the way a stored or edited one could be."""
    timeline, kitchen = state.timeline, state.kitchen
    if "opinions" in plant:
        timeline.opinions.update(plant["opinions"])
    if "placement" in plant:
        change = plant["placement"]
        index = next(n for n, p in enumerate(timeline.placements)
                     if p.segment_id == change["segment"] and p.item == change["item"])
        fields = dict(change["set"])
        if "place" in fields:
            fields["place"] = Place(fields["place"])
        if "quoted_words" in fields:
            fields["quoted_words"] = tuple(fields["quoted_words"])
        timeline.placements[index] = dataclasses.replace(timeline.placements[index], **fields)
    if "drop_question" in plant:
        timeline.findings = [f for f in timeline.findings if f.kind != plant["drop_question"]]
    if "event_twice" in plant:
        change = plant["event_twice"]
        event = kitchen.events[change["event"]]
        kitchen.events.append(dataclasses.replace(event, pan=change["pan"],
                                                  segment_id=change["segment"]))
        kitchen.pans[change["pan"]].contents.extend(event.items)
    if "jump" in plant:
        moved = kitchen.pans[plant["jump"]["from"]].contents[0]
        kitchen.pans[plant["jump"]["to"]].contents.append(Item(moved.name, moved.her_words,
                                                               moved.segment_id))
    if "assignment" in plant:
        change = plant["assignment"]
        kitchen.assignments[change["segment"]] = dataclasses.replace(
            kitchen.assignments[change["segment"]], pan=change["pan"],
            signals=tuple(change["signals"]),
            **{key: change[key] for key in ("assumed", "review") if key in change})
    if "done" in plant:
        change = plant["done"]
        index = next(n for n, m in enumerate(state.done_moments)
                     if m.cue_segment == change["cue"])
        state.done_moments[index] = dataclasses.replace(state.done_moments[index],
                                                        **change["set"])


@pytest.mark.parametrize("case", cases("state"))
def test_planted_state_errors(case):
    parts = parts_from(case["recipe"], raw_labels(case["recipe"]))
    view = RecipeView(parts, CheckSettings(second_opinions=case.get("opinions", {})))
    state = work_out(view, video=FixedPans(case.get("video", {})))
    assert state_failures(view, state) == []  # the clean state passes
    plant_state(state, case["plant"])
    assert found(state_failures(view, state)) == {tuple(pair) for pair in case["expect"]}


@pytest.mark.parametrize("case", cases("texture") + cases("sizes"))
def test_planted_one_line_errors(case):
    (part,) = labelled_recipe(case["sentence"])
    assert check_recipe([part]).failures == ()  # the clean label passes
    (label,) = part.labels
    wrong = from_plain(Label, {**to_plain(label), **case["set"]})
    report = check_recipe([dataclasses.replace(part, labels=(wrong,))])
    assert found(report.failures) == {(rule, "P1S1") for rule in case["expect"]}


# Test sizes only: the app never has a size she did not give or measure
GRAM_LINKS = {
    unit: UtensilLink(unit, UtensilSize(SizeState.APPROXIMATE, Fraction(low), Fraction(high),
                                        "ml", "ar_capture"), confirmed=True)
    for unit, low, high in (("katori", 170, 190), ("spoon", 4, 6))
}


@pytest.mark.parametrize("case", cases("grams"))
def test_planted_gram_errors(case):
    """Grams stored on a line that may not have them, or that do not add up."""
    parts = parts_from(case["recipe"], raw_labels(case["recipe"]))
    view = RecipeView(parts)
    engine = GramsEngine(view, work_out(view), check_recipe(parts).questions)
    lines = [line for line in correct_lines(parts) if line.amount]
    links = {line.line_number: GRAM_LINKS[line.amount.unit] for line in lines
             if line.amount.unit in GRAM_LINKS}
    if case.get("unconfirmed"):
        links = {number: dataclasses.replace(link, confirmed=False)
                 for number, link in links.items()}
    worked_out = {line.line_number: engine.for_line(line, links.get(line.line_number))
                  for line in lines}
    allowed = {number: grams for number, grams in worked_out.items()
               if isinstance(grams, GramRange)}
    assert check_grams(engine, lines, allowed, links) == []  # the clean grams pass
    line = next(line for line in lines if line.segment_id == case["segment"])
    low, high = map(Fraction, case["grams"])
    issues = check_grams(engine, lines, {**allowed, line.line_number: GramRange(low, high, "x")},
                         links)
    assert found(issues) == {("grams_are_backed", case["segment"])}
    assert case["because"] in issues[0].message


@pytest.mark.parametrize("case", cases("card"))
def test_planted_card_errors(case):
    """Grams on a range that is too wide, a narrowed range, a middle value, a quiet guess."""
    parts = labelled_recipe("एक कटोरी मतलब 200 एमएल", "कुकर गरम करो", case["sentence"])
    view = RecipeView(parts)
    engine = GramsEngine(view, work_out(view), check_recipe(parts).questions)
    line = [line for line in correct_lines(parts) if line.amount][-1]
    clean = card_amount(engine, line, engine.for_line(line))
    assert check_cards(engine, [line], {line.line_number: clean}) == []
    issues = check_cards(engine, [line], {line.line_number: CardAmount(**case["card"])})
    assert found(issues) == {("card_shows_what_is_known", line.segment_id)}


@pytest.mark.parametrize("case", cases("replaced"))
def test_planted_replaced_amounts(case):
    """A corrected amount never reaches the card, even when its mark was lost on the way."""
    parts = labelled_recipe(*case["sentences"])
    view, lines = RecipeView(parts), correct_lines(parts)
    engine = GramsEngine(view, work_out(view), check_recipe(parts).questions)
    final = next(line for line in lines if line.segment_id == case["final"])
    shown = [line for line in lines_for_card(lines) if line.amount]
    clean = {line.line_number: card_amount(engine, line, engine.for_line(line)) for line in shown}
    assert [card.words for card in clean.values()] == case["shown"]
    assert check_recipe(parts, lines).failures == ()
    assert check_cards(engine, lines, clean) == []
    for full_id in case["replaced"]:
        marked = next(line for line in lines if line.segment_id == full_id)
        assert marked.replaced_by == final.line_number
        assert marked.amount_text  # still hers, in the "Her words" history
        unmarked = dataclasses.replace(marked, replaced_by=None)
        for line in (marked, unmarked):
            with pytest.raises(ReplacedLine):
                card_amount(engine, line, engine.for_line(line))
            planted = {**clean, line.line_number: CardAmount(line.amount_text)}
            everything = [line if other is marked else other for other in lines]
            assert found(check_cards(engine, everything, planted)) == {
                ("replaced_line_on_card", full_id)}
        tampered = [unmarked if line is marked else line for line in lines]
        assert found(check_recipe(parts, tampered).failures) == {
            ("replaced_line_is_marked", full_id)}


@pytest.mark.parametrize("case", cases("amount_answers"))
def test_planted_amount_answers(case):
    """An amount she said no to, or one she never gave, on the line or on the card."""
    parts = labelled_recipe(*case["sentences"])
    settings = CheckSettings(amount_answers=case["answers"])
    view, lines = RecipeView(parts, settings), build_lines(parts, settings)
    assert check_recipe(parts, lines, settings=settings).failures == ()
    index = next(n for n, line in enumerate(lines) if line.segment_id == case["segment"])
    planted = dataclasses.replace(lines[index], amount_answer=case["amount_answer"])
    tampered = [*lines[:index], planted, *lines[index + 1:]]
    assert found(check_recipe(parts, tampered, settings=settings).failures) == {
        ("her_answer_is_on_the_line", case["segment"])}
    engine = GramsEngine(view, work_out(view), ())
    wrong = {planted.line_number: CardAmount(case["amount_answer"] or planted.amount_text)}
    assert found(check_cards(engine, tampered, wrong)) == {
        ("card_shows_what_is_known", case["segment"])}


@pytest.mark.parametrize("case", cases("recipe_info"))
def test_planted_titles_and_servings(case):
    """A title or a number of people that she did not say, or that was picked for her."""
    view = RecipeView(labelled_recipe(*case["sentences"]))
    clean = recipe_info(view)
    assert check_saved_info(view, clean.title, clean.servings) == []
    title = case.get("title", clean.title)
    servings = clean.servings
    if "servings" in case:
        servings = answered_servings(case["servings"]) if case["servings"] else None
    assert [i.rule for i in check_saved_info(view, title, servings)] == case["expect"]


def test_the_suite_is_big_enough():
    names = [param.id for name in ("labels", "lines", "join", "answers", "state", "texture",
                                   "grams", "sizes", "card", "replaced",
                                   "recipe_info", "amount_answers")
             for param in cases(name)]
    assert len(names) == len(set(names)) >= 25
