"""Local semantic passage retrieval for the crossword reader."""
import hashlib
import json
from pathlib import Path
import re
from difflib import SequenceMatcher
from math import sqrt
from urllib.request import Request, urlopen

MODEL = "nomic-embed-text:latest"
ENDPOINT = "http://127.0.0.1:11434/api/embed"
CACHE = Path(__file__).resolve().parent / ".vectors"
_VECTORS, _DOCUMENTS, _RANKS = {}, {}, {}


def cache_path(key):
    return CACHE / (hashlib.sha256((MODEL + key).encode()).hexdigest() + ".json")



def embed(texts, prefix):
    keys = [prefix + text for text in texts]
    CACHE.mkdir(exist_ok=True)
    missing = []
    for key in dict.fromkeys(keys):
        if key in _VECTORS:
            continue
        path = cache_path(key)
        if path.exists():
            _VECTORS[key] = tuple(json.loads(path.read_text(encoding="utf8")))
        else:
            missing.append(key)
    for start in range(0, len(missing), 32):
        batch = missing[start:start + 32]
        data = json.dumps({"model": MODEL, "input": batch}).encode("utf-8")
        request = Request(ENDPOINT, data=data, headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=300) as response:
                vectors = json.load(response)["embeddings"]
        except Exception as exc:
            raise RuntimeError("Start local Ollama with nomic-embed-text") from exc
        if len(vectors) != len(batch):
            raise RuntimeError("Incomplete embedding batch")
        for key, vector in zip(batch, vectors):
            norm = sqrt(sum(value * value for value in vector)) or 1.0
            _VECTORS[key] = tuple(value / norm for value in vector)
            path = cache_path(key)
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(_VECTORS[key]), encoding="utf8")
            temp.replace(path)
    return [_VECTORS[key] for key in keys]


def read(articles, persona):
    passages = []
    for article in articles:
        passages.append(article["title"])
        if article["topic"] + "_fan" == persona:
            passages.extend(re.split(r"(?<=[.!?])\s+", article["body"]))
    passages = tuple(dict.fromkeys(p.strip()[:500] for p in passages if p.strip()))
    if passages not in _DOCUMENTS:
        _DOCUMENTS[passages] = tuple(zip(passages, embed(passages, "search_document: ")))
    return _DOCUMENTS[passages]


def candidates(clue, length, documents):
    from player import STOP, tokens
    key = (clue, length, id(documents))
    if key in _RANKS:
        return _RANKS[key]
    query = embed([clue.replace("___", "")], "search_query: ")[0]
    ranked = sorted(((sum(a*b for a, b in zip(query, v)), p) for p, v in documents), reverse=True)[:20]
    query_words = set(tokens(clue))
    scores = {}
    for similarity, passage in ranked:
        for match in re.finditer(r"[A-Za-z]+", passage):
            word = match.group().upper()
            if len(word) != length or word in STOP or word in query_words:
                continue
            masked = passage[:match.start()] + "___" + passage[match.end():]
            fit = SequenceMatcher(None, clue.casefold(), masked.casefold(), autojunk=False).ratio()
            value = 4 * similarity + 4 * fit
            scores[word] = max(value, scores.get(word, 0))
    _RANKS[key] = sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
    return _RANKS[key]
