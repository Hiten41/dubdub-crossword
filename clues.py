"""Extract candidates from news, independently of the player and its answers."""
from collections import Counter
import re

from creator import Entry
from player import STOP, tokens

COMMON = STOP | set("THEM SOME ONLY VERY SUCH HERE THERE WOULD COULD SHOULD MUST"
                   " MIGHT JUST WELL MUCH THEN EVEN ONCE EACH BOTH DURING SINCE"
                   " FIRST LAST OTHER EVERY STILL ALSO THAT THESE THOSE BEEN"
                   " MANY MORE MOST YOUR THEIR THEM SAID SAYS TOLD YEARS YEAR"
                   " BEING DOES MADE MAKE LIKE TAKE TAKES GETS WILL ABOUT"
                   " THROUGH WHERE WHILE AFTER BEFORE BECAUSE AGAIN ITS INTO"
                   " WHEN WHAT WHICH THAN WITH FROM WERE HAVE HAS HAD".split())


def passages(article):
    """Keep complete, short sentences with a named anchor for context."""
    yield article["title"]
    for paragraph in article["paragraphs"]:
        for line in re.split(r"(?<=[.!?])\s+", paragraph):
            line = " ".join(re.sub(r"[\u200b\u2060\ufeff]", "", line).split())
            if not 6 <= len(line.split()) <= 19 or len(line) > 118:
                continue
            if re.search(r"[�“”\"]|^(?:He|She|They|It|This|That|These|Those|We|I|But|And|However)\b", line):
                continue
            if not re.search(r"\s[A-Z][a-z]{2,}", line):
                continue
            if re.search(r"\b(?:you|your|we|our|my|me|I|this|these|those|latter|earlier|"
                         r"aforementioned|previous|newsletter|subscribe|read more|"
                         r"sign up|Guardian|magazine|link|click|spoiler|pictures|"
                         r"download|available to|watch now|episode guide)\b", line, re.I):
                continue
            if line.startswith(("His ", "Her ", "Their ", "As ", "For ", "If ", "Just ", "Until ")):
                continue
            if re.search(r"\b(?:he|she|his|her|they|their|them)\b", line, re.I):
                continue
            yield line.rstrip(".")


def extract(article, frequencies):
    title = set(tokens(article["title"]))
    best = {}
    for line in passages(article):
        if "�" in line or len(line) > 120 or len(line.split()) < 5 or "___" in line:
            continue
        if re.search(r"\b(?:sex|porn|nsfw|subscribe|download|newsletter|click)\b", line, re.I):
            continue
        for match in re.finditer(r"(?<![\w'’\-])[A-Za-z]{4,9}(?![\w'’\-])", line):
            answer = match.group().upper()
            if answer in COMMON or answer not in article["terms"]:
                continue
            if article["terms"][answer] < 2 or frequencies[answer] > 4:
                continue
            clue = line[:match.start()] + "___" + line[match.end():]
            if answer in re.sub("[^A-Z]", "", clue.upper()):
                continue
            context = set(tokens(clue)) - COMMON
            if len(context) < 3 or not context & title:
                continue
            proper = match.start() > 0 and match.group()[0].isupper()
            quality = (2 * proper + min(3, len(context & title)) +
                       min(4, article["terms"][answer]) / 4 - abs(len(answer) - 6) / 3)
            if line == article["title"]:
                quality -= 1
            if answer not in best or best[answer][0] < quality:
                best[answer] = (quality, Entry(answer, clue, article))
    return sorted(best.values(), key=lambda item: -item[0])


def generate(articles):
    frequencies = Counter(word for a in articles for word in a["terms"])
    pool = {}
    for article in articles:
        options = extract(article, frequencies)
        # Preserve both headline vocabulary and details only a specialist can read.
        title = set(tokens(article["title"]))
        for visible in (True, False):
            choices = [(score, e) for score, e in options if (e.answer in title) == visible]
            for score, entry in choices[:3]:
                if entry.answer not in pool or score > pool[entry.answer][0]:
                    pool[entry.answer] = (score, entry)
    return [entry for _, entry in pool.values()]
