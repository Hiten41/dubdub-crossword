"""Generate connected grids and fit a difficulty model from player feedback."""
from collections import Counter
from dataclasses import dataclass
from random import Random

from player import LIMITS, candidates, read
from semantic import embed


@dataclass(frozen=True)
class Entry:
    answer: str
    clue: str
    article: dict

    @property
    def topic(self):
        return self.article["topic"]


def difficulty(entry, documents):
    """Track which letters would rule out stronger alternatives."""
    options = candidates(entry.clue, len(entry.answer), documents)
    rivals = []
    for word, _ in options:
        if word == entry.answer:
            return rivals
        rivals.append({i for i, letter in enumerate(word) if letter != entry.answer[i]})
    return None


def band(rivals, crossings):
    if rivals is None:
        return "obscure"
    remaining = sum(not (diff & crossings) for diff in rivals)
    if remaining == 0:
        return "clear"
    return "close" if remaining <= 2 else "obscure"


class Policy:
    def __init__(self):
        # One virtual hit and miss per band give an initial probability of 1/2.
        self.counts = {p: {b: [1, 1] for b in ("clear", "close", "obscure")} for p in LIMITS}

    def predict(self, persona, band):
        hits, misses = self.counts[persona][band]
        return hits / (hits + misses)

    def update(self, entries, plays, bands):
        changes = {}
        for play in plays:
            persona = play["persona"]
            before = {b: self.predict(persona, b) for b in self.counts[persona]}
            for attempt in play["attempts"]:
                entry = entries[attempt["word"]]
                band = bands[entry.answer][persona]
                missed = attempt["guess"] != entry.answer
                self.counts[persona][band][int(missed)] += 1
            changes[persona] = {
                b: dict(before=round(before[b], 3), after=round(self.predict(persona, b), 3))
                for b in before
            }
        return changes


def cells(row, col, direction, length):
    dr, dc = direction
    return tuple((row + i*dr, col + i*dc) for i in range(length))


def placements(board, entry):
    """Each occupied cell stores a letter and the direction of its first word."""
    word = entry.answer
    if not board:
        for row in (3, 4, 5):
            for col in range(10 - len(word)):
                yield (0, 1), cells(row, col, (0, 1), len(word))
        return
    for (r, c), (letter, old_direction) in board.items():
        if old_direction is None:
            continue
        dr, dc = old_direction[::-1]
        for i, char in enumerate(word):
            if char != letter:
                continue
            row, col = r - dr*i, c - dc*i
            path = cells(row, col, (dr, dc), len(word))
            if min(path[0]) < 0 or max(path[-1]) >= 9:
                continue
            if (row-dr, col-dc) in board or (row+dr*len(word), col+dc*len(word)) in board:
                continue
            for (y, x), ch in zip(path, word):
                if (y, x) in board:
                    if board[y, x] != (ch, old_direction):
                        break
                elif (y+dc, x+dr) in board or (y-dc, x-dr) in board:
                    break
            else:
                yield (dr, dc), path


def build(pool, rng, topic_limit):
    board = {}
    layout = []
    remaining = list(pool)
    counts = Counter()
    used_sources = set()
    while len(layout) < 8:
        rng.shuffle(remaining)
        if not layout:
            remaining.sort(key=lambda e: -min(7, len(e.answer)))
        for entry in remaining:
            if counts[entry.topic] == topic_limit or entry.article["url"] in used_sources:
                continue
            choices = list(placements(board, entry))
            if choices:
                direction, path = rng.choice(choices)
                for cell, letter in zip(path, entry.answer):
                    board[cell] = (letter, None if cell in board else direction)
                layout.append((entry, direction, path))
                counts[entry.topic] += 1
                used_sources.add(entry.article["url"])
                remaining.remove(entry)
                break
        else:
            return None
    return layout


def create(pool, policy, day, articles, suffix=""):
    rng = Random(day + suffix)
    # Batch the same query embeddings used in candidate retrieval.
    embed([entry.clue.replace("___", "") for entry in pool], "search_query: ")
    documents = {p: read(articles, p) for p in LIMITS}
    evidence = {e.answer: {p: difficulty(e, docs) for p, docs in documents.items()} for e in pool}
    best = None
    best_cost = float("inf")
    available = Counter(topic for _, topic in {(e.article["url"], e.topic) for e in pool})
    if sum(min(n, 4) for n in available.values()) < 8:
        raise ValueError(f"Too few distinct stories across topics for {day}")
    topic_limit = 3 if sum(min(n, 3) for n in available.values()) >= 8 else 4
    for _ in range(800):
        layout = build(pool, rng, topic_limit)
        if not layout:
            continue
        visits = Counter(cell for _, _, path in layout for cell in path)
        bands = {}
        totals = Counter()
        for p in LIMITS:
            # Three passes approximate the propagation of letters from easy entries.
            known = set()
            for _ in range(3):
                for entry, _, path in layout:
                    exposed = {i for i, cell in enumerate(path) if cell in known}
                    if band(evidence[entry.answer][p], exposed) == "clear":
                        known.update(path)
            for entry, _, path in layout:
                crossings = {i for i, cell in enumerate(path) if cell in known}
                level = band(evidence[entry.answer][p], crossings)
                bands.setdefault(entry.answer, {})[p] = level
                totals[p] += policy.predict(p, level)
        cost = sum((total - 5.35)**2 for total in totals.values())
        cost -= 0.05 * sum(n == 2 for n in visits.values())
        if cost < best_cost:
            best_cost, best, best_bands = cost, layout, bands
    if best is None:
        raise ValueError(f"No connected layout for {day}")
    return best, best_bands


def serialize(layout):
    grid = [["#"]*9 for _ in range(9)]
    words, entries, slots = [], {}, {}
    starts = sorted({path[0] for _, _, path in layout})
    for entry, direction, path in sorted(layout, key=lambda item: item[2][0]):
        for (r, c), letter in zip(path, entry.answer):
            grid[r][c] = letter
        row, col = path[0]
        name = "across" if direction == (0, 1) else "down"
        key = str(starts.index(path[0])+1) + name[0].upper()
        source = {k: entry.article[k] for k in ("title", "url", "published_date")}
        words.append(dict(id=key, row=row+1, col=col+1, direction=name, answer=entry.answer,
                          clue=entry.clue, topic=entry.topic, source=source))
        entries[key] = entry
        slots[key] = (entry.clue, path)
    return ["".join(row) for row in grid], words, entries, slots
