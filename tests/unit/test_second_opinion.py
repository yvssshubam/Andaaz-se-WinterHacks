import pytest
from andaaz import second_opinion
from andaaz.second_opinion import (
    AlwaysUnsure,
    Answer,
    BedrockOpinion,
    FixedAnswers,
    RuleOpinion,
    from_setting,
    safely_ask,
)


class Broken:
    def ask(self, sentence, quoted_words, ingredient):
        raise TimeoutError("Bedrock did not answer")


class Says:
    def __init__(self, reply):
        self.reply = reply

    def ask(self, sentence, quoted_words, ingredient):
        return self.reply


@pytest.mark.parametrize("opinion, expected", [
    (Says("yes"), Answer.YES),
    (Says(" YES "), Answer.YES),
    (Says("no"), Answer.NO),
    (Says("maybe"), Answer.UNSURE),
    (Says(None), Answer.UNSURE),
    (Broken(), Answer.UNSURE),
    (BedrockOpinion(), Answer.UNSURE),
    (AlwaysUnsure(), Answer.UNSURE),
])
def test_anything_but_a_clear_answer_is_unsure(opinion, expected):
    assert safely_ask(opinion, "अरे जीरा तो पहले डालना था", "पहले डालना था", "जीरा") is expected


@pytest.mark.parametrize("sentence, expected", [
    ("अरे जीरा तो पहले डालना था", "yes"),
    ("sorry main jeera daalna bhool gayi", "yes"),
    ("जीरा पहले डालनी थी", "yes"),
    ("अभी हम इसमें जीरा डालेंगे", "no"),  # adds it now; nothing was forgotten
    ("चलो अब जीरा भी डाल देते हैं", "unsure"),  # a person could not tell
    ("जीरा पहले नहीं डालना था", "unsure"),  # negation
    ("अब पहले डालना था", "unsure"),
])
def test_the_rule_opinion(sentence, expected):
    assert RuleOpinion().ask(sentence, "", "जीरा") == expected


def test_fixed_answers_record_what_was_asked():
    opinion = FixedAnswers({"a b": "yes"}, default="no")
    assert opinion.ask("a b", "b", "x") == "yes"
    assert opinion.ask("c", "c", "x") == "no"
    assert opinion.asked == [("a b", "b", "x"), ("c", "c", "x")]


def test_the_setting_defaults_to_unsure(monkeypatch):
    monkeypatch.delenv(second_opinion.SETTING, raising=False)
    assert isinstance(from_setting(), AlwaysUnsure)
    monkeypatch.setenv(second_opinion.SETTING, "rules")
    assert isinstance(from_setting(), RuleOpinion)
    monkeypatch.setenv(second_opinion.SETTING, "bedrock")
    with pytest.raises(NotImplementedError):
        from_setting().ask("a", "a", "a")
    monkeypatch.setenv(second_opinion.SETTING, "claude")
    with pytest.raises(ValueError):
        from_setting()


def test_the_question_names_the_ingredient():
    assert second_opinion.question("जीरा") == "Does this mean she forgot to add जीरा earlier?"
