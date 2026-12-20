"""The questions code chooses on its own. The breaking tests of the caps come with the guardrails."""

import pytest
from agent_fakes import (
    CHOICE,
    HING,
    HOW_LONG,
    HOW_MUCH,
    JEERA,
    TITLE,
    TOMATO,
    asks,
    keys,
    toolbox,
)
from andaaz.contracts import Question
from andaaz.question_plan import choose, is_amount, must_ask, nothing_to_decide
from andaaz.view import Priority


def asked(number, kind="which_pan", blocking=False, answer_to=None):
    return Question(number, kind, f"P1S{number}", "", blocking=blocking, answer_to=answer_to)


def test_safety_first_then_up_to_the_target_of_three():
    box = toolbox(*CHOICE)
    plan = box.code_plan()
    assert keys(plan) == [HING, JEERA, TOMATO] and plan.tips == (HOW_LONG, HOW_MUCH)
    assert not nothing_to_decide(box.open_questions, box.open_tips, plan)


# The order, so that what matters most is settled if she stops answering (user, 2026-12-20)

ORDER = ("कुकर में घी डालो", "प्याज काट लो", "दो तीन पाँच चम्मच धनिया पाउडर डालो", "अरे राई डालना भूल गई",
         "35 कटोरी चावल डालो", "एक चुटकी हींग डालो")


def test_safety_comes_first_then_amounts_of_main_ingredients_then_the_rest():
    """In the recipe they come the other way round: the hing is said last."""
    box = toolbox(*ORDER)
    asked = [(question.kind, question.segment_id, Priority(question.priority)) for question in box.draft.questions]
    assert asked[:2] == [("sensitive_amount", "P1S6", Priority.SAFETY),
                         ("misheard_amount", "P1S5", Priority.MAIN_AMOUNT)]
    rest = {segment for _, segment, _ in asked[2:]}
    assert {"P1S2", "P1S3", "P1S4"} <= rest  # the onion, the unclear spice and the forgotten rai
    assert keys(box.code_plan()) == [q.key for q in box.draft.questions if q.key in box.code_plan().asked]


def test_the_model_cannot_change_that_order():
    box = toolbox(*ORDER)
    must = [q.question_number for q in box.open_questions if q.key in box.must_ask]
    box.call("ask_cook", asks(*reversed(must)))
    assert keys(box.plan) == [q.key for q in box.open_questions if q.question_number in must]


@pytest.mark.parametrize("sentence, priority", [
    ("35 कटोरी चावल डालो", Priority.MAIN_AMOUNT),
    ("35 चम्मच तेल डालो", Priority.MAIN_AMOUNT),
    ("दो तीन पाँच कटोरी दाल डालो", Priority.MAIN_AMOUNT),  # unclear, and publishing does not wait for it
    ("दो तीन पाँच चम्मच धनिया पाउडर डालो", Priority.NORMAL),  # a spice: with the rest
    ("35 चम्मच नमक डालो", Priority.SAFETY),
])
def test_what_counts_as_a_main_amount(sentence, priority):
    asked = [q for q in toolbox("कुकर गरम करो", sentence).draft.questions if q.segment_id == "P1S2" and is_amount(q)]
    assert asked and {q.priority for q in asked} == {int(priority)}


def test_a_must_ask_question_keeps_its_place_when_amounts_fill_the_list():
    amounts = [asked(number, "unclear_amount", answer_to=f"P1S{number}/1") for number in range(1, 8)]
    last = asked(9, blocking=True)  # a forgotten step: later in the order, but it may not be left out
    plan = choose([*amounts, last], [])
    assert len(plan.cards) == 6 and keys(plan)[-1] == last.key
    assert must_ask([*amounts, last], plan) == {last.key}


def test_with_more_than_six_must_ask_questions_the_first_six_are_asked():
    questions = [asked(number, blocking=True) for number in range(1, 10)]
    plan = choose(questions, [])
    assert keys(plan) == [q.key for q in questions[:6]] and len(must_ask(questions, plan)) == 6


def test_blocking_questions_and_unclear_amounts_fill_up_to_six():
    blocking = [asked(number, blocking=True) for number in range(1, 5)]
    amounts = [asked(number, "unclear_amount", answer_to=f"P1S{number}/1") for number in range(5, 9)]
    plan = choose([*blocking, *amounts, asked(9)], [])
    assert keys(plan) == [q.key for q in (*blocking, *amounts[:2])]


def test_a_follow_up_of_the_same_question_takes_no_new_place():
    questions = [asked(number, blocking=True) for number in range(1, 8)]
    shown = [(question.key,) for question in questions[:6]]
    plan = choose(questions[:1] + questions[6:], [], cards_before=shown)
    assert keys(plan) == [questions[0].key]  # still open; the seventh finds no room


def test_a_shared_card_counts_once():
    questions = [asked(number, blocking=True) for number in range(1, 9)]
    shown = [tuple(question.key for question in questions[:3])]
    assert len(choose(questions[3:], [], cards_before=shown).cards) == 5


def test_skipped_questions_and_given_tips_are_not_asked_again():
    box = toolbox(*CHOICE)
    plan = choose(box.draft.questions, box.draft.tips, closed={HING, HOW_LONG})
    assert keys(plan) == [JEERA, TOMATO, TITLE] and plan.tips == (HOW_MUCH,)
