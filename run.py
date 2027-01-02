import argparse
from pathlib import Path
import json

from creator import Policy, create, serialize
from clues import generate
from newsroom import restore_articles
from player import LIMITS, play

ROOT = Path(__file__).resolve().parent
TRAIN = ("2026-12-24", "2026-12-26", "2026-12-27", "2026-12-28", "2026-12-29")
FINAL = ("2026-12-16", "2026-12-17", "2027-01-01")


def load(day):
    path = ROOT / "news" / f"{day}.json"
    stories = list(json.loads(path.read_text(encoding="utf-8")).values())
    if any(story["published_date"] != day for story in stories):
        raise ValueError(f"Mixed publication dates in {path}")
    restore_articles(stories)
    return generate(stories), stories


def round_trip(day, policy, name, suffix=""):
    pool, articles = load(day)
    layout, bands = create(pool, policy, day, articles, suffix)
    grid, words, entries, slots = serialize(layout)

    def check_guess(key, guess):
        return guess == entries[key].answer

    plays = [play(persona, slots, articles, check_guess) for persona in LIMITS]
    puzzle = dict(puzzle_id=name, news_date=day, grid=grid, words=words, plays=plays)
    if (ROOT / "check_puzzle.py").is_file():
        from check_puzzle import check
        errors = check(puzzle)
        if errors:
            raise ValueError(errors)
    return puzzle, entries, bands


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="\n")


def scores(puzzle):
    return {play["persona"]: play["words_solved"] for play in puzzle["plays"]}


def train(suffix=""):
    policy = Policy()
    log = []
    for i, day in enumerate(TRAIN, 1):
        print(f"Training round {i} on {day}", flush=True)
        puzzle, entries, bands = round_trip(day, policy, f"round-{i}", suffix)
        changes = policy.update(entries, puzzle["plays"], bands)
        log.append(dict(round=i, news_date=day, solved=scores(puzzle),
                        solve_probability_by_band=changes))
    return policy, log


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--day", help="Additional indexed day to play with the frozen policy")
    args = parser.parse_args()
    output = ROOT / "submission"
    output.mkdir(exist_ok=True)
    if set(TRAIN) & set(FINAL) or len(set(FINAL)) != 3:
        raise ValueError("The three final dates must be distinct from training dates")
    policy, log = train()
    print("Date        Sports, entertainment, current affairs")
    for row in log:
        print(row["news_date"], list(row["solved"].values()), flush=True)
    if args.day:
        puzzle, _, _ = round_trip(args.day, policy, "demo")
        save(ROOT / "demo.json", puzzle)
        print(args.day, scores(puzzle))
        return
    save(output / "improvement-log.json", log)
    comparisons = []
    for i, day in enumerate(FINAL, 1):
        name = f"final-{i}"
        puzzle, _, _ = round_trip(day, policy, name)
        save(output / f"{name}.json", puzzle)
        baseline, _, _ = round_trip(day, Policy(), name)
        comparisons.append(dict(day=day, baseline=scores(baseline), trained=scores(puzzle)))
        print(day, "baseline", list(scores(baseline).values()),
              "trained", list(scores(puzzle).values()), flush=True)
    save(ROOT / "evaluation.json", comparisons)


if __name__ == "__main__":
    main()
