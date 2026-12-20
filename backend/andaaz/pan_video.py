"""The video signal for pans (measuring doc, "Identity: which pan is isme?", signal 3).

At a line where words and thread did not settle the pan, a picture model gets the frame of that moment
and the latest picture of each candidate pan (taken at the last add into it) and says which pan it is,
or that it cannot tell. The vote is saved (SavedRecipe.pan_votes) and read back by the pan tracker as
one signal beside words and thread: agreeing signals assign the pan and show "tap to change",
disagreeing ones become a question. A vote alone never decides more than the thread alone would.
Position on the stove is never sent: she may have moved the pans.
"""

from collections.abc import Callable, Sequence

from andaaz import model_client
from andaaz.frames import Shot
from andaaz.pictures import MOST_IMAGES, Shelf, nearest
from andaaz.vessels import Kitchen
from andaaz.view import RecipeView

MOST_VOTES_A_RECIPE = 4
TOKENS = 100
WAIT_SECONDS = 25.0


def lines_to_check(kitchen: Kitchen) -> list[str]:
    """Lines whose pan the words did not settle: assumed, shown for her tap, or waiting for her."""
    return [full_id for full_id, one in kitchen.assignments.items()
            if "words" not in one.signals and (one.pan is None or one.review or one.assumed)]


def snapshots(view: RecipeView, kitchen: Kitchen, shelf: Shelf, line: str) -> dict[str, Shot]:
    """Each pan's latest picture before the line: the frame nearest its last add."""
    found: dict[str, Shot] = {}
    for event in kitchen.events:
        if event.kind not in {"add", "implied_add"} or not view.is_before(event.segment_id, line):
            continue
        segment = view.segments[event.segment_id]
        shot = nearest(shelf.shots.get(segment.part_number, ()), segment.end, 4.0)
        if shot is not None:
            found[event.pan] = shot  # events are in order: the last one wins
    return found


def vote(client, read_picture: Callable[[str], bytes], view: RecipeView, kitchen: Kitchen,
         shelf: Shelf, line: str) -> str | None:
    """The pan letter the model names, or None (unsure, or fewer than two pans with a picture, or
    more than the 2 a request can hold beside the frame)."""
    now_segment = view.segments[line]
    now = nearest(shelf.shots.get(now_segment.part_number, ()), now_segment.start, 3.0)
    pans = snapshots(view, kitchen, shelf, line)
    if now is None or len(pans) != MOST_IMAGES - 1:
        return None
    letters = sorted(pans)
    question = ("Picture 1 is the pan she is cooking in now. " + " ".join(
        f"Picture {number} is pan {letter} as it was earlier." for number, letter in enumerate(letters, 2))
        + " Which of them is picture 1? Answer 0 if you cannot tell.")
    answer = client.look("pan_video", model_client.read_prompt("frames"), question,
                         [read_picture(now.key), *(read_picture(pans[letter].key) for letter in letters)],
                         model_client.read_schema("frame_choice"), TOKENS, client.deadline(WAIT_SECONDS))
    number = answer["picture"]
    return letters[number - 2] if 2 <= number < 2 + len(letters) else None


def votes_for(client, read_picture, view: RecipeView, kitchen: Kitchen, shelf: Shelf,
              lines: Sequence[str] | None = None) -> dict[str, str]:
    """Votes for the lines that need one, at most MOST_VOTES_A_RECIPE requests. A model that fails
    ends the voting: what was voted stands, the rest stay unsure."""
    votes: dict[str, str] = {}
    for line in (lines if lines is not None else lines_to_check(kitchen))[:MOST_VOTES_A_RECIPE]:
        try:
            letter = vote(client, read_picture, view, kitchen, shelf, line)
        except model_client.ModelError:
            break
        if letter:
            votes[line] = letter
    return votes
