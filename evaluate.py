"""Paired comparison on the same three dates with five additional search seeds."""
from run import FINAL, Policy, round_trip, scores, train


def target_hits(policy, suffix):
    hits = 0
    for day in FINAL:
        puzzle, _, _ = round_trip(day, policy, "evaluation", suffix)
        hits += sum(score in (5, 6) for score in scores(puzzle).values())
    return hits


if __name__ == "__main__":
    print("Seed suffix | Initial | Learned (out of nine)")
    for seed in range(1, 6):
        suffix = str(seed)
        learned, _ = train(suffix)
        print(seed, target_hits(Policy(), suffix), target_hits(learned, suffix), flush=True)
