"""Build an offline index from one Guardian archive day. Requires requests and bs4."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import argparse
import json

import requests
from bs4 import BeautifulSoup

from player import tokens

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


def index(day, item):
    url, topic = item
    try:
        article = page(url)
        stamp = article.select_one('meta[property="article:published_time"]')
        if not stamp or stamp["content"][:10] != day.isoformat():
            return None
        body = " ".join(p.get_text(" ", strip=True) for p in article.select("article p"))
        if len(body) < 250:
            return None
        title = article.select_one("h1").get_text(" ", strip=True)
        return dict(title=title, url=url, topic=topic, published_date=day.isoformat(),
                    terms=dict(sorted(Counter(tokens(body)).items())))
    except requests.RequestException as error:
        print(f"Skipping {url} ({error})")
        return None


def fetch(day):
    with ThreadPoolExecutor(6) as executor:
        groups = executor.map(lambda topic: links(day, topic), SECTIONS)
        items = dict(item for group in groups for item in group)
        records = executor.map(lambda item: index(day, item), items.items())
        return {str(i): record for i, record in enumerate(records) if record}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("day", type=date.fromisoformat)
    args = parser.parse_args()
    path = Path(__file__).resolve().parent / "news" / f"{args.day}.json"
    if path.exists():
        parser.error(f"{path.name} already exists")
    stories = fetch(args.day)
    if not stories:
        parser.error("No matching articles")
    path.write_text(json.dumps(stories, indent=2), encoding="utf8")
    print(f"Indexed {len(stories)} stories in {path.name}")
