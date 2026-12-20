"""How many made-up palm-ratio cases give a size, how many are refused, and how many ranges miss the
true size (must be 0). No phone, no photo, no AWS.

    python tests/eval/palm_synthetic_run.py [cases for each pose, default 250]
"""

import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests" / "unit")]

from palm_cases import POSES, run

FIRST_SEED = 100_000  # not the cases the allowances were set on
ANGLES = ((20, 40), (40, 65), (65, 88))
SIZES = (("small, under 8 cm", 0, 8), ("middle, 8 to 12 cm", 8, 12), ("big, over 12 cm", 12, 99))


def line(name: str, results: list) -> None:
    sized = [r for r in results if r.width]
    reasons = Counter(r.why_not for r in results if r.why_not)
    wide = statistics.median(r.width.high / r.width.low for r in sized) if sized else 0
    off = max((abs((r.width.low * r.width.high) ** 0.5 / r.width_cm - 1) for r in sized), default=0)
    print(f"{name:30} {len(results):5} {len(sized):5} {sum(r.other.palms is not None for r in results):6} "
          f"{len(results) - len(sized):7} {sum(r.missed for r in results):6}  {wide:5.2f}  {off:5.1%}  "
          + ", ".join(f"{why} {count}" for why, count in reasons.most_common()), flush=True)


def main(cases: int) -> int:
    head = (f"{'':30} {'cases':>5} {'sized':>5} {'ratio':>6} {'refused':>7} {'MISSED':>6}  hi/lo  "
            "middle off by at most, why refused")
    everything, seeds = [], range(FIRST_SEED, FIRST_SEED + cases)
    print("By pose, focal length not known\n" + head)
    for pose in POSES:
        results = [run(pose, seed) for seed in seeds]
        line(pose, results)
        everything += results
    line("ALL", everything)
    print("\nBy camera angle over the counter")
    for low, high in ANGLES:
        line(f"{low} to {high} degrees", [r for r in everything if low <= r.above < high])
    print("\nBy katori")
    for name, low, high in SIZES:
        line(name, [r for r in everything if low <= r.width_cm < high])
    print("\nFocal length known from the file")
    known = [run(pose, seed, says_focal=True) for pose in ("flat", "turned 20 to 55") for seed in seeds]
    line("flat, turned 20 to 55", known)
    print("\nHand model and rim finder worse than the allowances were made for")
    for worse in (1.5, 2, 3):
        line(f"{worse} times worse", [run(pose, seed, worse) for pose in ("flat", "turned 20 to 55")
                                      for seed in seeds])
    return sum(r.missed for r in everything + known)


if __name__ == "__main__":
    sys.exit(1 if main(int(sys.argv[1]) if len(sys.argv) > 1 else 250) else 0)
