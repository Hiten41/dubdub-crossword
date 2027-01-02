"""Index dated news and keep article bodies in the local cache."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urljoin
import argparse
import json
import hashlib

import requests
from bs4 import BeautifulSoup

from player import tokens
from clues import passages

SECTIONS = {
    "sports": ("sport", "football"),
    "entertainment": ("film", "music", "culture"),
    "current_affairs": ("world", "business", "technology"),
}


def page(url):
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    return BeautifulSoup(response.content.decode("utf8", "replace"), "html.parser")


def links(day, topic):
    path = day.strftime("/%Y/%b/%d/").lower()
    found = {}
    for section in SECTIONS[topic]:
        archive = page(f"https://www.theguardian.com/{section}{path}all")
        for anchor in archive.select("a.fc-item__link[href]"):
            url = anchor["href"]
            if path in url and not any(x in url for x in ("/live/", "/gallery/", "/video/", "/audio/")):
                found[url] = topic
    return list(found.items())[:10]


def india_links(day, topic):
    sections = {
        "sports": ("sports/cricket", "sports/football", "sports/tennis", "sports"),
        "entertainment": ("movies/bollywood", "movies/regional-cinema", "television", "movies"),
        "current_affairs": ("business", "world", "technology", "india"),
    }
    found = {}
    for section in sections[topic]:
        archive = page("https://www.indiatoday.in/" + section)
        for anchor in archive.select("a[href]"):
            url = urljoin("https://www.indiatoday.in", anchor["href"])
            if "/story/" in url and url.endswith(str(day)):
                found[url] = topic
    return list(found.items())


def express_links(day, topic):
    sections = {
        "sports": {"sports"},
        "entertainment": {"entertainment"},
        "current_affairs": {"business", "world", "political-pulse", "india", "technology"},
    }
    base = f"https://indianexpress.com/archive/{day:%Y/%m/%d}/"
    found = {}
    for number in range(1, 10):
        archive = page(base if number == 1 else f"{base}page/{number}/")
        for anchor in archive.select('a[href*="/article/"]'):
            url = urljoin(base, anchor["href"]).split("?")[0]
            section = url.split("/article/", 1)[1].split("/")[0]
            if section in sections[topic] and "live-" not in url:
                found[url] = topic
        if len(found) >= 12:
            break
    return list(found.items())


def index(day, item, *, normalize=True):
    url, topic = item
    try:
        article = page(url)
        stamp = article.select_one('meta[property="article:published_time"]')
        if not stamp or stamp["content"][:10] != day.isoformat():
            return None
        for block in article.select(".author-allsection, .author-section, aside, footer"):
            block.decompose()
        selector = ".description p" if "indiatoday.in" in url else "article p"
        if "indianexpress.com" in url:
            selector = "#pcl-full-content .translation-content-en p"
            for block in article.select(".story_details .ad-block, .story_details .also-read"):
                block.decompose()
        paragraphs = [p.get_text(" ", strip=True) for p in article.select(selector)]
        if normalize:
            paragraphs = [" ".join(p.split()) for p in paragraphs]
        body = " ".join(paragraphs)
        if len(body) < 250:
            return None
        title = article.select_one("h1").get_text(" ", strip=True)
        record = dict(title=title, url=url, topic=topic, published_date=day.isoformat(),
                      terms=dict(sorted(Counter(tokens(body)).items())), paragraphs=paragraphs, body=body)
        # Retain a small source sample for offline clue generation.
        record["paragraphs"] = list(passages(record))[1:4]
        return record
    except requests.RequestException as error:
        print(f"Skipping {url} ({error})")
        return None


def fetch(day, source="guardian", exclude=()):
    discover = {"india": india_links, "guardian": links, "express": express_links}[source]
    with ThreadPoolExecutor(6) as executor:
        groups = executor.map(lambda topic: discover(day, topic), SECTIONS)
        items = dict(item for group in groups for item in group)
        groups = {topic: [] for topic in SECTIONS}
        for url, topic in items.items():
            if url not in exclude and len(groups[topic]) < 12:
                groups[topic].append((url, topic))
        fresh = [item for group in groups.values() for item in group]
        records = executor.map(lambda item: index(day, item), fresh)
        return {str(i): record for i, record in enumerate(records) if record}


CACHE = Path(__file__).resolve().parent / ".articles"


def body_path(url):
    return CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".txt")


def cache_body(article):
    CACHE.mkdir(exist_ok=True)
    body = article.pop("body")
    body_path(article["url"]).write_text(body, encoding="utf8")
    article["body_sha256"] = hashlib.sha256(body.encode()).hexdigest()


def restore_body(article):
    path = body_path(article["url"])
    if path.is_file():
        body = path.read_text(encoding="utf8")
    else:
        day = date.fromisoformat(article["published_date"])
        result = index(day, (article["url"], article["topic"]), normalize=False)
        if result is None:
            raise RuntimeError(f"Source unavailable: {article['url']}")
        # Earlier snapshots retained the publisher's original spacing.
        body = result["body"]
        if hashlib.sha256(body.encode()).hexdigest() != article["body_sha256"]:
            body = " ".join(body.split())
            result["body"] = body
        cache_body(result)
    if hashlib.sha256(body.encode()).hexdigest() != article["body_sha256"]:
        print(f"Publisher has updated {article['url']}. Results may differ.", flush=True)
    article["body"] = body


def restore_articles(articles):
    with ThreadPoolExecutor(6) as executor:
        list(executor.map(restore_body, articles))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("day", type=date.fromisoformat)
    parser.add_argument("--source", choices=["guardian", "india", "express"], default="guardian")
    parser.add_argument("--exclude", action="append", default=[], help="Previously inspected URL")
    parser.add_argument("--exclude-index", type=Path, help="Skip stories in an earlier index")
    args = parser.parse_args()
    path = Path(__file__).resolve().parent / "news" / f"{args.day}.json"
    if path.exists():
        parser.error(f"{path.name} already exists")
    if args.exclude_index:
        earlier = json.loads(args.exclude_index.read_text(encoding="utf8"))
        args.exclude.extend(a["url"] for a in earlier.values())
    stories = fetch(args.day, args.source, args.exclude)
    if not stories:
        parser.error("No matching articles")
    for article in stories.values():
        cache_body(article)
    path.write_text(json.dumps(stories, indent=1), encoding="utf8", newline="\n")
    print(f"Indexed {len(stories)} stories in {path.name}")
