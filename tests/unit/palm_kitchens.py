"""Made-up kitchen sets: several katoris of one cook, filmed on different days, and a new video in
which she holds one of them. Which one does palm_match.py say it is?

Every video is drawn on its own (another phone position, other mistakes, her palm's shape learned
again), as it would be in two recipes a week apart.
"""

import random
from dataclasses import dataclass, replace

from andaaz.palm import ClipReading, Range, learn_shape, read_clip
from andaaz.palm_input import frame_from_plain
from andaaz.palm_match import KnownKatori, Matched, match
from palm_cases import _mistakes, _poses
from palm_synthetic import HandMade, Held, Phone, film

HELD = ("flat", "turned 20 to 55", "flat and turned mixed", "turned and tipped a little",
        "fingers below the rim", "resting in her palm")
RIGHT, WRONG, UNSURE, NONE_OF_HERS, NO_READING = "right", "WRONG", "unsure", "none of hers", "no reading"


@dataclass(frozen=True)
class Cook:
    """Her hand, her phone, and the katoris she set up, smallest first."""

    hand: HandMade
    focal: float
    widths: tuple[float, ...]
    seen: tuple[KnownKatori, ...]  # each one seen once, when she said which it was
    sized: tuple[KnownKatori, ...]  # all sized by AR, and only one ever seen in her hand


def cook(apart: float, seed: int, how_many: int = 3, times_worse: float = 1.0) -> Cook:
    """apart: each katori is this share wider than the one before it."""
    chance = random.Random(f"cook {apart} {how_many} {seed}")
    bias = 0.02 * times_worse
    hand = HandMade(chance.uniform(6, 10), chance.uniform(0.95, 1.3), chance.uniform(0.05, 0.3),
                    chance.uniform(0, 0.2),
                    tuple((chance.uniform(-bias, bias), chance.uniform(-bias, bias)) for _ in range(3)))
    focal, smallest = chance.uniform(0.67, 1.0), chance.uniform(6, 11)
    widths = tuple(smallest * (1 + apart) ** number for number in range(how_many))
    # She said which one it was, in a video good enough to read. Until there is one, nothing is learned
    ratios = [_until_read(chance, hand, width, focal, times_worse).ratio for width in widths]
    seen = tuple(KnownKatori(f"V{n}", (ratio,) if ratio else ()) for n, ratio in enumerate(ratios))
    tracking = chance.uniform(-0.04, 0.04)  # AR gets a centimetre wrong the same way every time
    measured = [width * (1 + tracking + chance.uniform(-0.01, 0.01)) for width in widths]
    known = chance.randrange(how_many)
    sized = tuple(KnownKatori(one.vessel_id, one.seen if n == known else (),
                              Range(measured[n] * 0.95, measured[n] * 1.055))
                  for n, one in enumerate(seen))
    return Cook(hand, focal, widths, seen, sized)


def _until_read(chance, hand, width, focal, times_worse) -> ClipReading:
    for _ in range(6):
        found = video(chance, hand, width, focal, "flat and turned mixed", times_worse)
        if found.ratio:
            return found
    return found


def video(chance: random.Random, hand: HandMade, width: float, focal: float, pose: str,
          times_worse: float = 1.0) -> ClipReading:
    """One clip of one katori, with the rest of that day's video to learn her palm's shape from."""
    phone = Phone(chance.uniform(35, 90), chance.uniform(20, 88), chance.uniform(0, 360),
                  chance.choice([0, 90, 180, chance.uniform(-40, 40)]),
                  (chance.uniform(-0.3, 0.3), chance.uniform(-0.3, 0.3)), focal_share=focal)
    mistakes = _mistakes(chance, times_worse)
    free = [Held(chance.uniform(-70, 70), chance.uniform(-50, 50), chance.uniform(0, 360))
            for _ in range(6)] + [Held(chance.uniform(-10, 10), chance.uniform(-8, 8)) for _ in range(6)]
    clip, rest = ([frame_from_plain(row) for row in film(hand, wide, phone, poses, mistakes,
                                                        chance.random(), name=name)]
                  for wide, poses, name in ((width, _poses(chance, pose), "held"), (None, free, "free")))
    return read_clip(clip, learn_shape([*clip, *rest]))


def verdict(reading: ClipReading, katoris: tuple[KnownKatori, ...], truth: str | None) -> str:
    """truth: the one she holds, or None for a katori that is not in her set."""
    if reading.ratio is None:
        return NO_READING
    found = match([reading.ratio], katoris)
    if found.result is Matched.SURE:
        return RIGHT if found.vessel_id == truth else WRONG
    return UNSURE if found.result is Matched.UNSURE else NONE_OF_HERS


def without(katoris: tuple[KnownKatori, ...], name: str) -> tuple[KnownKatori, ...]:
    """Her set as if she had never set this one up."""
    return tuple(one for one in katoris if one.vessel_id != name)


def hold(one: Cook, seed: int, pose: str, times_worse: float = 1.0) -> tuple[str, ClipReading]:
    chance = random.Random(f"hold {pose} {seed} {one.widths}")
    which = chance.randrange(len(one.widths))
    return f"V{which}", video(chance, one.hand, one.widths[which], one.focal, pose, times_worse)


def hold_a_stranger(one: Cook, seed: int, times_wider: float) -> ClipReading:
    """A katori she never set up, this much wider than her middle one."""
    chance = random.Random(f"stranger {times_wider} {seed}")
    width = one.widths[len(one.widths) // 2] * times_wider
    return video(chance, one.hand, width, one.focal, "flat")


__all__ = ["HELD", "cook", "hold", "hold_a_stranger", "replace", "verdict", "video", "without"]
