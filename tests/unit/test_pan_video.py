"""S13: the video signal for pans. A model's vote is one signal; it never decides alone."""

from andaaz import pan_video
from andaaz.checker.view import CheckSettings, RecipeView
from andaaz.frames import Shot
from andaaz.pictures import Shelf
from andaaz.saved_parts import SavedRecipe, from_saved, to_saved
from andaaz.state import work_out
from andaaz.vessels import VideoVotes
from checker_helpers import part_of

ADD = {"type": "step", "time_tag": "now", "vessel_event": "add", "vessel_words": [], "action_words": [3],
       "items": [{"ingredient_words": [2], "amount_words": [], "prep_words": []}]}


def row(sentence, vessel=None, words=()):
    return (sentence, {**ADD, "vessel": vessel, "vessel_words": list(words)})


def shot(time):
    return Shot(time, f"frames/r/part-01/t{round(time * 1000):07d}.jpg", 100.0, 200.0)


def test_a_vote_is_read_only_for_a_candidate_pan_and_is_one_signal_beside_the_thread():
    votes = VideoVotes({"P1S3": "B", "P1S4": "Z"})
    assert votes.which_pan("P1S3", ("A", "B")) == "B"
    assert votes.which_pan("P1S3", ("A",)) is None  # not a pan she has open
    assert votes.which_pan("P1S4", ("A", "B")) is None and votes.which_pan("P1S9", ("A",)) is None


def test_votes_travel_with_the_saved_recipe_and_reach_the_tracker():
    recipe = SavedRecipe(parts=[], pan_votes={"P1S3": "A"})
    assert from_saved(to_saved(recipe)).pan_votes == {"P1S3": "A"}
    assert from_saved({**to_saved(recipe), "pan_votes": None or {}}).pan_votes == {}
    old = to_saved(recipe)
    del old["pan_votes"]
    assert from_saved(old).pan_votes == {}  # a file saved before S13
    part = part_of(row("kadhai mein ghee daalo", "A", [1]), row("isme jeera daalo"))
    view = RecipeView([part], CheckSettings(pan_votes={"P1S2": "A"}))
    state = work_out(view)
    assert "video" in state.kitchen.assignments["P1S2"].signals or state.kitchen.pan_of("P1S2") == "A"


class Model:
    def __init__(self, *numbers):
        self.numbers, self.questions = list(numbers), []

    def deadline(self, seconds):
        return 1e12

    def look(self, task, prompt, question, images, schema, tokens, deadline):
        self.questions.append((question, len(images)))
        return {"picture": self.numbers.pop(0), "reason": "same pan"}


def two_pans():
    part = part_of(row("chhoti kadhai mein ghee daalo", "A", [1, 2]), row("tawa pe kaju daalo", "B", [1, 2]),
                   row("isme jeera daalo"))
    view = RecipeView([part])
    return view, work_out(view).kitchen


def test_the_model_gets_the_frame_and_each_pans_last_picture_never_the_stove_position():
    view, kitchen = two_pans()
    shelf = Shelf(shots={1: [shot(10.3), shot(20.3), shot(30.0)]})
    assert set(pan_video.snapshots(view, kitchen, shelf, "P1S3")) == {"A", "B"}
    model = Model(2)
    letter = pan_video.vote(model, lambda key: b"x", view, kitchen, shelf, "P1S3")
    assert letter == "A" and model.questions[0][1] == 3
    assert "stove" not in model.questions[0][0].lower() and "burner" not in model.questions[0][0].lower()


def test_zero_or_a_missing_picture_is_no_vote_and_the_cook_is_asked():
    view, kitchen = two_pans()
    full = Shelf(shots={1: [shot(10.3), shot(20.3), shot(30.0)]})
    assert pan_video.vote(Model(0), lambda key: b"x", view, kitchen, full, "P1S3") is None
    no_snapshot_of_b = Shelf(shots={1: [shot(10.3), shot(30.0)]})
    model = Model(2)
    assert pan_video.vote(model, lambda key: b"x", view, kitchen, no_snapshot_of_b, "P1S3") is None
    assert model.questions == []  # nothing was sent: not enough to compare


def test_a_failing_model_ends_the_voting_and_the_requests_are_capped():
    from andaaz.model_client import ModelUnavailable
    view, kitchen = two_pans()
    shelf = Shelf(shots={1: [shot(10.3), shot(20.3), shot(30.0)]})

    class Down(Model):
        def look(self, *args):
            raise ModelUnavailable("limit")

    assert pan_video.votes_for(Down(), lambda key: b"x", view, kitchen, shelf, ["P1S3"]) == {}
    model = Model(2, 2, 2, 2, 2, 2)
    got = pan_video.votes_for(model, lambda key: b"x", view, kitchen, shelf, ["P1S3"] * 6)
    assert len(model.questions) == pan_video.MOST_VOTES_A_RECIPE and got == {"P1S3": "A"}
