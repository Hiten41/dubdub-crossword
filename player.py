"""A stateless reader. Its only puzzle inputs are public clues and feedback."""
from collections import Counter
from math import log
import re
import unicodedata

LIMITS = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
STOP = set("THE AND FOR WHO WITH WHAT FROM THAT THIS ABOUT HIS HER ITS HAS WAS ARE HAD "
           "NOT CAN HOW WILL HAVE AFTER BEFORE OVER INTO OFF OUT NEW ONE TWO ALL BEEN "
           "THEIR MORE THAN WERE SAID THEY WOULD THEIR WHEN WHICH ALSO YOU OUR".split())


def tokens(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.findall("[A-Z]+", text.upper())


def read(articles, persona):
    documents = []
    for article in articles:
        headline = Counter(tokens(article["title"]))
        body = article["terms"] if article["topic"] + "_fan" == persona else {}
        documents.append((headline, body))
    return documents


def candidates(clue, length, documents):
    query = set(tokens(clue)) - STOP
    scores = {}
    for headline, body in documents:
        overlap = sum(2 if word in headline else 1 for word in query
                      if len(word) >= 3 and (word in headline or word in body))
        if not overlap:
            continue
        for word in set(headline) | body.keys():
            if len(word) != length or word in STOP or word in query:
                continue
            value = overlap + 2 * (word in headline) + log(1 + body.get(word, 0))
            scores[word] = max(value, scores.get(word, 0))
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


def play(persona, slots, articles, check_guess):
    documents = read(articles, persona)
    options = {key: candidates(clue, len(cells), documents)
               for key, (clue, cells) in slots.items()}
    pending = list(slots)
    known = {}
    attempts = []
    streak = solved = 0
    while pending and streak < LIMITS[persona]:
        choices = []
        for key in pending:
            cells = slots[key][1]
            matches = [(word, score) for word, score in options[key]
                       if all(known.get(cell, letter) == letter
                              for cell, letter in zip(cells, word))]
            if not matches:
                choices.append((-1, key, ""))
                continue
            word, score = matches[0]
            margin = score - (matches[1][1] if len(matches) > 1 else 0)
            crossings = sum(cell in known for cell in cells)
            confidence = score + margin + 2 * crossings
            choices.append((confidence, key, word if confidence >= 4 else ""))
        _, key, guess = max(choices, key=lambda entry: entry[0])
        pending.remove(key)
        attempts.append({"word": key, "guess": guess})
        if check_guess(key, guess):
            known.update(zip(slots[key][1], guess))
            solved += 1
            streak = 0
        else:
            streak += 1
    return dict(persona=persona, attempts=attempts, gave_up=streak == LIMITS[persona],
                words_solved=solved)
