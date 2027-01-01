"""Index dated news from a Guardian archive or India Today section pages."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urljoin
import argparse
import json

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


def index(day, item):
    url, topic = item
    try:
        article = page(url)
        stamp = article.select_one('meta[property="article:published_time"]')
        if not stamp or stamp["content"][:10] != day.isoformat():
            return None
        for block in article.select(".author-allsection, .author-section, aside, footer"):
            block.decompose()
        selector = ".description p" if "indiatoday.in" in url else "article p"
        paragraphs = [p.get_text(" ", strip=True) for p in article.select(selector)]
        body = " ".join(paragraphs)
        if len(body) < 250:
            return None
        title = article.select_one("h1").get_text(" ", strip=True)
        record = dict(title=title, url=url, topic=topic, published_date=day.isoformat(),
                      terms=dict(sorted(Counter(tokens(body)).items())), paragraphs=paragraphs)
        # Retain a small source sample for offline clue generation.
        record["paragraphs"] = list(passages(record))[1:4]
        return record
    except requests.RequestException as error:
        print(f"Skipping {url} ({error})")
        return None


def fetch(day, source="guardian", exclude=()):
    discover = india_links if source == "india" else links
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("day", type=date.fromisoformat)
    parser.add_argument("--source", choices=["guardian", "india"], default="guardian")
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
    path.write_text(json.dumps(stories, indent=2), encoding="utf8")
    print(f"Indexed {len(stories)} stories in {path.name}")
