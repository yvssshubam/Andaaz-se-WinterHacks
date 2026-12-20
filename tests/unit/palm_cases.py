"""Made-up videos for the palm ratio: one hand, a katori of hers whose width is known, and another
one to be sized. Draws with palm_synthetic.py, measures with palm.py, and compares with the truth.

How wrong the made-up hand model is (MISTAKES) is Claude's guess. Only the P6 photos can say how
wrong MediaPipe really is, so a result here proves the maths, not the accuracy in her kitchen.
"""

import random
from dataclasses import dataclass, replace

from andaaz.palm import ClipReading, Range, learn_shape, read_clip, width_from_known
from andaaz.palm_input import frame_from_plain
from palm_synthetic import HandMade, Held, Mistakes, Phone, film

FRAMES = 8
# (turned, tipped) in degrees, as seen from the phone
POSES = {
    "flat": ((0, 12), (0, 8)),
    "turned 20 to 55": ((20, 55), (0, 8)),
    "flat and turned mixed": ((0, 60), (0, 8)),
    "turned and tipped a little": ((20, 45), (8, 18)),
    "turned 70 to 85": ((70, 85), (0, 8)),
    "tipped 35 to 60": ((0, 12), (35, 60)),
    "resting in her palm": ((0, 12), (0, 8)),
    "fingers below the rim": ((0, 12), (0, 8)),
    "hand never face-on": ((25, 55), (0, 8)),
}
MUST_BE_REFUSED = {"turned 70 to 85", "tipped 35 to 60", "hand never face-on"}


@dataclass(frozen=True)
class Result:
    pose: str
    above: float  # the phone, degrees over the counter
    palms: float  # the true ratio
    width_cm: float  # the true width
    known: ClipReading
    other: ClipReading
    width: Range | None

    @property
    def why_not(self) -> str | None:
        if self.width:
            return None
        held = self.known.usual_grip and self.other.usual_grip
        return self.known.problem or self.other.problem or ("width_too_wide" if held else "not_usual_grip")

    @property
    def missed(self) -> bool:
        """Any range given, in palms or in cm, that does not hold the truth."""
        return bool((self.other.palms and not self.other.palms.holds(self.palms))
                    or (self.width and not self.width.holds(self.width_cm)))


def run(pose: str, seed: int, times_worse: float = 1.0, above: tuple = (20, 88),
        says_focal: bool = False) -> Result:
    chance = random.Random(f"{pose} {seed}")
    bias = 0.02 * times_worse
    hand = HandMade(chance.uniform(6, 10), chance.uniform(0.95, 1.3), chance.uniform(0.05, 0.3),
                    chance.uniform(0, 0.2),
                    tuple((chance.uniform(-bias, bias), chance.uniform(-bias, bias)) for _ in range(3)))
    known_cm, other_cm = chance.uniform(6, 14), chance.uniform(5, 20)
    focal = chance.uniform(0.67, 1.0)
    phones = [Phone(chance.uniform(30, 90), chance.uniform(*above), chance.uniform(0, 360),
                    chance.choice([0, 90, 180, chance.uniform(-40, 40)]),
                    (chance.uniform(-0.5, 0.5), chance.uniform(-0.5, 0.5)), focal_share=focal)
              for _ in range(2)]
    never_flat = pose == "hand never face-on"
    frames = []
    for phone, width, clip_pose in ((phones[0], known_cm, pose if never_flat else "flat"),
                                    (phones[1], other_cm, pose)):
        mistakes = _mistakes(chance, times_worse)
        frames.append(film(hand, width, phone, _poses(chance, clip_pose), mistakes, chance.random(),
                           name=clip_pose + str(width), says_focal=says_focal))
        # The rest of the video: her hand doing other things, now and then facing the phone
        free = [Held(chance.uniform(-70, 70), chance.uniform(-50, 50), chance.uniform(0, 360))
                for _ in range(12)]
        if not never_flat:
            free += [Held(chance.uniform(-10, 10), chance.uniform(-8, 8)) for _ in range(4)]
            frames.append(film(hand, None, phone, free, mistakes, chance.random(), name=f"free{width}",
                               says_focal=says_focal))
    clips = [[frame_from_plain(row) for row in clip] for clip in frames]
    her = learn_shape([frame for clip in clips for frame in clip])
    other_clip = clips[1] if never_flat else clips[2]
    known, other = read_clip(clips[0], her), read_clip(other_clip, her)
    measured = known_cm * (1 + chance.uniform(-0.05, 0.05))  # as AR would give it, 5 percent each way
    width = known.palms and other.palms and width_from_known(
        Range(measured * 0.95, measured * 1.06), known, other)
    return Result(pose, phones[1].above, other_cm / hand.palm, other_cm, known, other, width or None)


def _poses(chance: random.Random, pose: str) -> list[Held]:
    """She holds it one way for the clip and moves a little. "mixed" turns all through it."""
    turns, tips = POSES[pose]
    side, way = chance.choice([-1, 1]), chance.choice([-1, 1])
    in_palm = pose == "resting in her palm"
    above = chance.uniform(-0.9, -0.3) if in_palm else chance.uniform(0.2, 0.75)
    # On the wall under the rim, where the picture cannot tell them from tips on the rim
    past = {"resting in her palm": chance.uniform(0, 0.8) * -above,
            "fingers below the rim": chance.uniform(0.1, 0.4)}.get(pose, 0.0)
    usual = Held(chance.uniform(*turns) * side, chance.uniform(*tips) * way, chance.uniform(0, 360),
                 above,
                 (chance.uniform(-0.35, 0.35), chance.uniform(-0.35, 0.35)),
                 chance.uniform(0, 360), chance.uniform(155, 205), past, in_palm)
    return [replace(usual,
                    turned=side * chance.uniform(*turns) if "mixed" in pose
                    else usual.turned + chance.uniform(-3, 3),
                    tipped=usual.tipped + chance.uniform(-3, 3),
                    heading=usual.heading + chance.uniform(-4, 4),
                    above_rim=usual.above_rim + chance.uniform(-0.05, 0.05))
            for _ in range(FRAMES)]


def _mistakes(chance: random.Random, times_worse: float) -> Mistakes:
    """Points 1 percent of a palm (up to 3) and shaky, the rim 0.7 percent (up to 2), the 3D points
    turned by up to 5 degrees about each axis. The worst mistakes are several at once."""
    return Mistakes(0.01 * times_worse, 0.007 * times_worse,
                    chance.uniform(-0.015, 0.015) * times_worse,
                    tuple(chance.uniform(-5, 5) * times_worse for _ in range(3)), 1.5 * times_worse)
