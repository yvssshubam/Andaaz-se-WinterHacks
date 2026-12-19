"""Things said out of order (S07): the pulao as a real case, the design doc's worked
example, and each time tag."""

import pytest
from andaaz import labeller_rules
from andaaz.checker import CheckSettings, LabelledPart, check_recipe
from andaaz.checker.view import RecipeView
from andaaz.contracts import Label, from_plain
from andaaz.second_opinion import FixedAnswers
from andaaz.state import work_out
from andaaz.timeline import Place, place
from checker_helpers import clean_segments, part_of, parts_from, raw_labels

JEERA_LINE = "अरे जीरा तो पहले डालना था"


def pulao_by_rules():
    """The real Transcribe words, labelled by the rule labeller (what runs live)."""
    segments = clean_segments("labels_part01")[1]
    answer = labeller_rules.label_segments(segments)
    labels = tuple(from_plain(Label, label) for label in answer["labels"])
    return [LabelledPart(1, segments, labels)]


def pulao_by_hand():
    return parts_from("labels_part01", raw_labels("labels_part01"))


PULAO = [pytest.param(pulao_by_rules, id="rule labeller"),
         pytest.param(pulao_by_hand, id="hand labels")]


def placed(parts, answer="unsure", **settings):
    opinion = FixedAnswers(default=answer)
    view = RecipeView(parts, CheckSettings(**settings) if settings else None)
    return place(view, opinion), opinion


def at(timeline, segment_id, item=0):
    (found,) = [p for p in timeline.placements if p.segment_id == segment_id and p.item == item]
    return found


def counted(timeline, words):
    return [p.segment_id for p in timeline.placements if p.counted and p.ingredient == words]


def kinds(findings, level="question"):
    return {(f.kind, f.segment_id, f.blocking) for f in findings if f.level == level}


# The pulao

@pytest.mark.parametrize("pulao", PULAO)
def test_pulao_jeera_moves_to_the_oil_step_when_both_opinions_agree(pulao):
    timeline, opinion = placed(pulao(), "yes")
    jeera = at(timeline, "P1S9")
    assert jeera.place is Place.MOVED
    assert jeera.after_segment == "P1S5"  # "घी गरम होने दो", just before the onion step
    assert jeera.quoted_words == (4, 5, 6)  # पहले डालना था
    assert opinion.asked == [(JEERA_LINE, "पहले डालना था", "जीरा")]
    assert timeline.opinions == {"P1S9": "yes"}
    late = at(timeline, "P1S10", None)  # "चलो अब डाल देते हैं": the same jeera, added late
    assert (late.place, late.counted, late.same_as) == (Place.ADDED_LATE, False, "P1S9")
    assert counted(timeline, "जीरा") == ["P1S9"]
    assert ("added_late", "P1S10", False) in kinds(timeline.findings, "note")
    assert "move_needs_answer" not in {f.kind for f in timeline.findings}


@pytest.mark.parametrize("pulao", PULAO)
@pytest.mark.parametrize("answer", ["no", "unsure", "maybe", None])
def test_pulao_jeera_becomes_a_blocking_question_otherwise(pulao, answer):
    timeline, _ = placed(pulao(), answer)
    jeera = at(timeline, "P1S9")
    assert (jeera.place, jeera.counted, jeera.after_segment) == (Place.ASK, True, None)
    assert jeera.same_as == "P1S10"  # it stays where she added it until she answers
    (move,) = [f for f in timeline.findings if f.kind == "move_needs_answer"]
    assert (move.segment_id, move.blocking, move.prefilled) == ("P1S9", True, "P1S5")
    assert "घी गरम होने दो" in move.message
    assert move.choices[-1] == "P1S9"  # "or is this the right time?"
    assert counted(timeline, "जीरा") == ["P1S9"]


@pytest.mark.parametrize("pulao", PULAO)
def test_pulao_dhaniya_is_an_unkept_promise(pulao):
    timeline, _ = placed(pulao())
    dhaniya = at(timeline, "P1S19")
    assert (dhaniya.place, dhaniya.counted, dhaniya.same_as) == (Place.PROMISE, False, None)
    assert ("promise_kept", "P1S19", False) in kinds(timeline.findings)


@pytest.mark.parametrize("pulao", PULAO)
def test_pulao_recap_adds_nothing_and_matar_is_asked(pulao):
    timeline, _ = placed(pulao(), "yes")
    recap = [p for p in timeline.placements if p.place is Place.RECAP]
    assert [p.ingredient for p in recap] == ["घी", "प्याज", "जीरा", "हींग", "चावल", "मटर"]
    assert not any(p.counted for p in recap)
    assert [p.same_as is not None for p in recap] == [True] * 5 + [False]
    assert ("recap_only", "P1S26", False) in kinds(timeline.findings)
    for words in ("घी", "प्याज", "जीरा", "हींग"):
        assert len(counted(timeline, words)) == 1
    assert counted(timeline, "मटर") == []  # "आज हम मटर पुलाव बनाएंगे" adds nothing


@pytest.mark.parametrize("pulao", PULAO)
def test_pulao_soaked_rice_is_before_you_start_and_counted_once(pulao):
    timeline, _ = placed(pulao())
    soak = at(timeline, "P1S3")
    assert (soak.place, soak.counted, soak.same_as) == (Place.BEFORE_YOU_START, False, "P1S12")
    assert counted(timeline, "चावल") == ["P1S12"]
    assert ("before_you_start", "P1S3", False) in kinds(timeline.findings, "note")


@pytest.mark.parametrize("pulao", PULAO)
def test_pulao_chopped_tomato_is_never_added_so_she_is_asked_without_blocking(pulao):
    timeline, _ = placed(pulao())
    tomato = at(timeline, "P1S8")
    assert (tomato.place, tomato.waiting, tomato.counted) == (Place.SIDE, True, False)
    assert ("prep_never_added", "P1S8", False) in kinds(timeline.findings)


@pytest.mark.parametrize("pulao", PULAO)
def test_pulao_s07_questions_with_and_without_the_move(pulao):
    yes, _ = placed(pulao(), "yes")
    assert kinds(yes.findings) == {
        ("prep_never_added", "P1S8", False),
        ("promise_kept", "P1S19", False),
        ("recap_only", "P1S26", False),
    }
    unsure, _ = placed(pulao())
    assert kinds(unsure.findings) == kinds(yes.findings) | {("move_needs_answer", "P1S9", True)}


@pytest.mark.parametrize("pulao", PULAO)
def test_pulao_final_question_list(pulao):
    """Every question the checker hands on, with a recorded yes for the move."""
    report = check_recipe(pulao(), settings=CheckSettings(second_opinions={"P1S9": "yes"}))
    assert report.failures == ()
    assert {(q.rule, q.segment_id, q.blocking) for q in report.questions} == {
        ("misheard_amount", "P1S13", True),  # "35 कटोरी पानी": always blocks
        ("low_confidence_amount", "P1S15", True),  # a correction
        ("sensitive_amount", "P1S11", True),  # हींग: always sensitive (S08, D1)
        ("prep_never_added", "P1S8", False),  # टमाटर
        ("promise_kept", "P1S19", False),  # धनिया
        ("recap_only", "P1S26", False),  # मटर
        ("fill_not_said", "P1S4", False),  # S08: level or heaped, once for each utensil
        ("fill_not_said", "P1S12", False),
    }
    unsure = check_recipe(pulao())
    assert {(q.rule, q.segment_id, q.blocking) for q in unsure.questions} - {
        (q.rule, q.segment_id, q.blocking) for q in report.questions
    } == {("move_needs_answer", "P1S9", True)}


@pytest.mark.parametrize("pulao", PULAO)
def test_pulao_counts_every_ingredient_once(pulao):
    timeline, _ = placed(pulao(), "yes")
    names = [p.ingredient for p in timeline.placements if p.counted]
    assert names == ["घी", "प्याज", "जीरा", "हींग", "चावल", "पानी", "नमक", "हरी मिर्च"]


# The design doc's worked example: exactly two questions

WORKED = (
    ("tel garam karo", {"type": "step", "time_tag": "now", "action_words": [2, 3],
                        "items": [{"ingredient_words": [1]}]}),
    ("pyaaz daalo", {"type": "step", "time_tag": "now", "vessel_event": "add",
                     "action_words": [2], "items": [{"ingredient_words": [1]}]}),
    ("arre jeera to pehle daalna tha", {
        "type": "step", "time_tag": "forgot_says_where", "time_tag_words": [4, 5, 6],
        "vessel_event": "add", "action_words": [5], "items": [{"ingredient_words": [2]}]}),
    ("chalo ab daal do", {"type": "step", "time_tag": "now", "time_tag_words": [2],
                          "vessel_event": "add", "linked_segment": "S3", "action_words": [3, 4]}),
    ("baad mein dhaniya daalenge", {"type": "step", "time_tag": "later",
                                    "time_tag_words": [1, 2], "action_words": [4],
                                    "items": [{"ingredient_words": [3]}]}),
    ("toh humne daala", {"type": "step", "time_tag": "recap", "time_tag_words": [1, 2, 3]}),
    ("tel", {"type": "ingredient_amount", "time_tag": "recap", "items": [{"ingredient_words": [1]}]}),
    ("pyaaz", {"type": "ingredient_amount", "time_tag": "recap",
               "items": [{"ingredient_words": [1]}]}),
    ("jeera", {"type": "ingredient_amount", "time_tag": "recap",
               "items": [{"ingredient_words": [1]}]}),
    ("haldi", {"type": "ingredient_amount", "time_tag": "recap",
               "items": [{"ingredient_words": [1]}]}),
)


def with_items(rows):
    """Fill the item fields the helper does not default."""
    return tuple(
        (words, {**fields, "items": [{"amount_words": [], "prep_words": [], **item}
                                     for item in fields.get("items", [])]})
        for words, fields in rows
    )


def test_worked_example_asks_exactly_two_questions():
    parts = [part_of(*with_items(WORKED))]
    report = check_recipe(parts, settings=CheckSettings(second_opinions={"P1S3": "yes"}))
    assert report.failures == ()
    assert {(q.rule, q.segment_id) for q in report.questions} == {
        ("promise_kept", "P1S5"),  # dhaniya was promised and never added
        ("recap_only", "P1S10"),  # haldi appears only in the recap
    }
    timeline = work_out(RecipeView(parts, CheckSettings(second_opinions={"P1S3": "yes"}))).timeline
    jeera = at(timeline, "P1S3")
    assert (jeera.place, jeera.after_segment) == (Place.MOVED, "P1S1")  # the oil step


def test_worked_example_tel_garam_karo_puts_the_oil_in_with_a_note():
    state = work_out(RecipeView([part_of(*with_items(WORKED))]))
    assert at(state.timeline, "P1S1").counted
    assert ("in_pan_without_add", "P1S1", False) in kinds(state.kitchen.findings, "note")


# Each tag

def line(words, tag, item_words=(1,), event="add", time_words=(), **fields):
    return (words, {"type": "step", "time_tag": tag, "time_tag_words": list(time_words),
                    "vessel_event": event,
                    "items": [{"ingredient_words": list(item_words), "amount_words": [],
                               "prep_words": []}], **fields})


def test_earlier_after_the_add_is_only_a_mention():
    timeline, _ = placed([part_of(
        line("jeera daalo", "now"),
        line("haan jeera pehle daala tha", "earlier", (2,), time_words=(3, 4, 5)),
    )])
    mention = at(timeline, "P1S2")
    assert (mention.place, mention.counted, mention.same_as) == (Place.MENTION, False, "P1S1")
    assert timeline.findings == []


def test_earlier_without_an_add_is_a_question():
    timeline, _ = placed([part_of(
        line("kadhai mein tel daalo", "now", (3,), vessel="A", vessel_words=[1, 2]),
        line("haan jeera pehle daala tha", "earlier", (2,), time_words=(3, 4, 5)),
    )])
    assert at(timeline, "P1S2").place is Place.ASK
    assert kinds(timeline.findings) == {("when_added", "P1S2", True)}


def test_forgot_without_saying_where_is_one_question_with_the_earlier_steps():
    timeline, opinion = placed([part_of(
        line("kadhai mein tel daalo", "now", (3,), vessel="A", vessel_words=[1, 2]),
        line("pyaaz daalo", "now"),
        line("sorry main jeera daalna bhool gayi", "forgot_not_where", (3,),
             time_words=(4, 5, 6)),
    )], "yes")
    (question,) = timeline.findings
    assert (question.kind, question.blocking, question.prefilled) == ("forgot_where", True, None)
    assert question.choices == ("P1S1", "P1S2")
    assert at(timeline, "P1S3").place is Place.ASK
    assert opinion.asked == []  # nothing to move, so no second opinion


def test_tel_mein_daalna_tha_targets_the_oil_step():
    timeline, _ = placed([part_of(
        line("kadhai mein tel daalo", "now", (3,), vessel="A", vessel_words=[1, 2]),
        line("pyaaz daalo", "now"),
        line("tamatar daalo", "now"),
        line("jeera tel mein daalna tha", "forgot_says_where", time_words=(2, 3, 4, 5)),
    )], "yes")
    assert (at(timeline, "P1S4").place, at(timeline, "P1S4").after_segment) == (
        Place.MOVED, "P1S1")


def test_pehle_with_no_earlier_step_is_asked_without_a_second_opinion():
    timeline, opinion = placed([part_of(
        line("pyaaz daalo", "now"),
        line("arre jeera to pehle daalna tha", "forgot_says_where", (2,), time_words=(4, 5, 6)),
    )], "yes")
    assert at(timeline, "P1S2").place is Place.ASK
    (question,) = timeline.findings
    assert (question.kind, question.prefilled, question.blocking) == (
        "move_needs_answer", None, True)
    assert opinion.asked == []


def test_a_kept_promise_is_counted_at_the_add():
    timeline, _ = placed([part_of(
        line("baad mein dhaniya daalenge", "later", (3,), event="none", time_words=(1, 2)),
        line("pyaaz daalo", "now"),
        line("ab hara dhaniya daalo", "now", (2, 3)),
    )])
    assert at(timeline, "P1S1").same_as == "P1S3"
    assert timeline.findings == []


def test_a_promise_about_salt_blocks():
    timeline, _ = placed([part_of(
        line("baad mein namak daalenge", "later", (3,), event="none", time_words=(1, 2)),
    )])
    assert kinds(timeline.findings) == {("promise_kept", "P1S1", True)}


def test_recap_matches_a_shorter_name_only_when_it_is_unique():
    timeline, _ = placed([part_of(
        line("hari mirch daalo", "now", (1, 2)),
        line("toh humne mirch daali", "recap", (3,), event="none", time_words=(1, 2)),
    )])
    assert at(timeline, "P1S2").same_as == "P1S1"
    two, _ = placed([part_of(
        line("hari mirch daalo", "now", (1, 2)),
        line("laal mirch daalo", "now", (1, 2)),
        line("toh humne mirch daali", "recap", (3,), event="none", time_words=(1, 2)),
    )])
    assert kinds(two.findings) == {("recap_only", "P1S3", True)}  # mirch is a risky line


def test_meanwhile_prep_joins_the_recipe_when_she_adds_it():
    timeline, _ = placed([part_of(
        line("tab tak tamatar kaat lete hain", "meanwhile_prep", (3,), event="prep",
             time_words=(1, 2)),
        line("ab tamatar daalo", "now", (2,)),
    )])
    assert at(timeline, "P1S1").same_as == "P1S2"
    assert counted(timeline, "tamatar") == ["P1S2"]
    assert timeline.findings == []
