"""On made-up kitchen sets: how often the palm ratio picks the right katori, picks a wrong one (must
be 0), or is not sure, so that she is asked. No phone, no photo, no AWS.

    python tests/eval/palm_identify_run.py [cooks for each size step, default 100]
"""

import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests" / "unit")]

from palm_kitchens import HELD, cook, hold, hold_a_stranger, verdict, without

APART = (0.30, 0.20, 0.10, 0.05)
ANSWERS = ("right", "WRONG", "unsure", "none of hers", "no reading")
FIRST_SEED = 100_000


def table(title: str, rows: dict[str, Counter]) -> int:
    print(f"\n{title}\n{'':34}{'videos':>7}" + "".join(f"{name:>14}" for name in ANSWERS))
    for name, found in rows.items():
        total = sum(found.values())
        shown = "".join(f"{found[answer]:>7} {found[answer] / total:>5.0%} " for answer in ANSWERS)
        print(f"{name:34}{total:>7}{shown}", flush=True)
    return sum(found["WRONG"] for found in rows.values())


def main(cooks: int) -> int:
    wrong = 0
    seeds = range(FIRST_SEED, FIRST_SEED + cooks)
    seen, sized, poses, worse = (defaultdict(Counter) for _ in range(4))
    strangers = defaultdict(Counter)
    for apart in APART:
        row = f"{apart:.0%} apart"
        for seed in seeds:
            hers = cook(apart, seed)
            for pose in HELD:
                truth, reading = hold(hers, seed, pose)
                seen[row][verdict(reading, hers.seen, truth)] += 1
                sized[row][verdict(reading, hers.sized, truth)] += 1
                poses[f"{row}, {pose}"[:34]][verdict(reading, hers.seen, truth)] += 1
                # The katori in her hand is one she never set up, as much wider as the step
                strangers[f"{row} from her others"][
                    verdict(reading, without(hers.seen, truth), None)] += 1
    wrong += table("Three katoris, each seen once when she said which it was", seen)
    wrong += table("The same, by how she holds it", poses)
    wrong += table("Three katoris sized by AR, only one ever seen in her hand", sized)
    for apart in (0.30, 0.20):
        for seed in seeds[:cooks // 2]:
            hers = cook(apart, seed, times_worse=2)
            for pose in HELD:
                truth, reading = hold(hers, seed, pose, 2)
                worse[f"{apart:.0%} apart"][verdict(reading, hers.seen, truth)] += 1
    table("Hand model twice as wrong as the allowances were made for", worse)
    table("NOT IN HER SET: the katori she holds was never set up", strangers)
    for wider in (1.0, 1.05, 1.1):
        for seed in seeds[:cooks // 2]:
            hers = cook(0.30, seed)
            strangers[f"stranger {wider:.2f} x her middle one"][
                verdict(hold_a_stranger(hers, seed, wider), hers.seen, None)] += 1
    table("NOT IN HER SET, about as wide as one that is (30% set, flat)",
          {name: found for name, found in strangers.items() if name.startswith("stranger")})
    print(f"\nWrong picks of a katori in her set: {wrong}")
    return wrong


if __name__ == "__main__":
    sys.exit(1 if main(int(sys.argv[1]) if len(sys.argv) > 1 else 100) else 0)
