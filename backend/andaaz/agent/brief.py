"""What the model is told at the start of a run: everything it needs, so that one request is enough.

Our code has already called the looking tools. The text stays small enough for one request under the
free limit of 8,000 tokens a minute, together with the prompt, the tools and the answer.
"""

from collections.abc import Sequence

from andaaz.agent.tools import Toolbox
from andaaz.contracts import Question
from andaaz.question_plan import is_amount

# Measured on live run 1 with the model's tokenizer: 2.3 characters to a token, so this is about
# 3,000 tokens. A long recipe says how many questions were left out.
MOST_CHARACTERS = 7000
MOST_CHOICES = 8  # of a long list of steps, the last ones before her line and the app's guess


def first_run_text(toolbox: Toolbox) -> str:
    questions, tips = toolbox.open_questions, toolbox.open_tips
    sections: list[str] = []
    must = toolbox.must_ask
    spare = [question for question in questions if question.key not in must]
    for count in range(len(spare), -1, -1):  # the last ones matter least
        listed = must | {question.key for question in spare[:count]}
        sections = _sections(toolbox, [q for q in questions if q.key in listed], tips, len(spare) - count)
        if len("\n\n".join(sections)) <= MOST_CHARACTERS:
            break
    return "\n\n".join(sections)


def _sections(toolbox: Toolbox, questions: Sequence[Question], tips: Sequence[Question],
              left_out: int) -> list[str]:
    view = toolbox.draft.view
    near: set[str] = set()
    for question in (*questions, *tips[:MOST_CHOICES]):
        if question.segment_id:
            index = view.index(question.segment_id)
            near |= set(view.ids[max(0, index - 1):index + 2])
        near |= {choice for choice in shown_choices(question) if choice in view.segments}
    must = toolbox.must_ask
    rows = [_question_row(question, question.key in must) for question in questions]
    if left_out:
        rows.append(f"({left_out} less important questions are not listed. Code decides about them.)")
    utensils = [f"{u['id']} | {u['unit']} | {', '.join(u['her_names'])}"
                for u in toolbox.get_kitchen_set()["utensils"]]
    words = [f"{row['her_word']} = {row['means']}" for row in toolbox.get_dictionary()["words"]]
    return [
        "QUESTIONS (number | type | asked | line | about | choices | the app's guess)\n" + _list(rows),
        "TIPS (number | type | line)\n" + _list(
            [f"{tip.question_number} | {tip.kind} | {tip.segment_id}" for tip in tips[:MOST_CHOICES]]),
        "LINES (her exact words)\n" + _list(
            [f"{full_id}: {view.segments[full_id].text}" for full_id in view.ids if full_id in near]),
        "HER UTENSILS\n" + _list(utensils),
        "HER DICTIONARY\n" + _list(words),
    ]


def _question_row(question: Question, must_be_asked: bool) -> str:
    must = "must" if must_be_asked else "amount" if is_amount(question) else "-"
    choices = ", ".join(shown_choices(question)) or "she types"
    return (f"{question.question_number} | {question.kind} | {must} | {question.segment_id or '-'} | "
            f"{question.about or '-'} | {choices} | {question.prefilled or '-'}")


def shown_choices(question: Question) -> tuple[str, ...]:
    choices = question.choices
    if len(choices) <= MOST_CHOICES:
        return choices
    last = choices[-MOST_CHOICES:]
    guess = question.prefilled
    return (guess, *last) if guess in choices and guess not in last else last


def _list(rows: list[str]) -> str:
    return "\n".join(rows) or "none"


def reply_run_text(toolbox: Toolbox, typed: Sequence[str]) -> str:
    """typed: what she wrote for each of toolbox.replies, in the same order."""
    view, rows, near = toolbox.draft.view, [], set()
    for number, (question, words) in enumerate(zip(toolbox.replies, typed, strict=True), start=1):
        choices = question.choices
        rows.append(f"{number} | {question.kind} | {question.about or '-'} | {question.segment_id} | "
                    f"{', '.join(choices)} | {words}")
        near |= {question.segment_id, *choices} & set(view.segments)
    return "\n\n".join([
        "REPLIES (number | question type | about | her line | choices | what she typed)\n" + _list(rows),
        "LINES (her exact words)\n" + _list(
            [f"{full_id}: {view.segments[full_id].text}" for full_id in view.ids if full_id in near]),
    ])
