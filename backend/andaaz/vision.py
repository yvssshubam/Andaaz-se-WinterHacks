"""The model that looks at frames. Off unless VISION=model. It only ever picks or describes a
picture: it cannot move the done moment, say a dish is done, or add anything to the recipe.

Her frames leave AWS Sydney for Groq when this is on (stills of her kitchen, never sound). The site's
privacy notice must say so before this is turned on (open issue 54).
"""

import logging
import os
from collections.abc import Callable, Sequence

from andaaz import model_client
from andaaz.frames import Shot
from andaaz.pictures import Choice, Chooser

log = logging.getLogger()

OFF, ON = "off", "model"
CHOOSE_TOKENS, LOOK_TOKENS = 120, 120
WAIT_SECONDS = 25.0  # all the waiting one comparison may do for a free-tier limit
MAX_REASON_CHARS = 120


def setting() -> str:
    value = os.environ.get("VISION", OFF).strip().lower()
    if value not in {OFF, ON}:
        raise ValueError(f"VISION is {value!r}; it must be off or model")
    return value


def question_for(cue_words: str, count: int) -> str:
    return (f"The cook said: \"{cue_words}\". Which of these {count} pictures of her pan shows it "
            "most clearly? Answer 0 if none is clear.")


def chooser(client, read_picture: Callable[[str], bytes]) -> Chooser:
    """A Chooser that asks the model (compare_frames). read_picture gives the JPEG of a frame key."""
    prompt = model_client.read_prompt("frames")
    schema = model_client.read_schema("frame_choice")

    def choose(cue_words: str, shots: Sequence[Shot]) -> Choice:
        pictures = [read_picture(shot.key) for shot in shots]
        answer = client.look("frame_choice", prompt, question_for(cue_words, len(pictures)), pictures,
                             schema, CHOOSE_TOKENS, client.deadline(WAIT_SECONDS))
        number = answer["picture"]
        reason = " ".join(str(answer["reason"]).split())[:MAX_REASON_CHARS]
        if not 0 <= number <= len(shots):
            raise model_client.BadAnswer("the picture number is not one that was shown")
        return Choice(number - 1 if number else None, reason or "no reason given")

    return choose


def look(client, picture: bytes) -> dict:
    """look_at_frame: what is in view, for the agent only."""
    answer = client.look("frame_look", model_client.read_prompt("frames"),
                         "Describe this one picture of a pan.", [picture],
                         model_client.read_schema("frame_look"), LOOK_TOKENS,
                         client.deadline(WAIT_SECONDS))
    return {"pan_visible": answer["pan_visible"], "blocked_by": answer["blocked_by"],
            "sees": " ".join(str(answer["sees"]).split())[:MAX_REASON_CHARS]}
