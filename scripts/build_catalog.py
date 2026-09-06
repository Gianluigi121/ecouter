#!/usr/bin/env python3
"""Build the numbered InnerFrench episode catalog from the official RSS feed."""

from __future__ import annotations

import argparse
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from email.utils import parsedate_to_datetime
from pathlib import Path


CONTENT_NS = "http://purl.org/rss/1.0/modules/content/"
ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
NUMBERED_TITLE = re.compile(r"^E(\d{1,3})\s+(.+)$", re.DOTALL)
INNERFRENCH_URL = re.compile(
    r"https?://(?:www\.)?innerfrench\.com/[^\s\"'<>]+", re.IGNORECASE
)


@dataclass
class Episode:
    number: int
    title: str
    date: str
    durationSeconds: int
    audioUrl: str
    audioBytes: int
    pageUrl: str
    coverUrl: str = ""


def parse_duration(value: str) -> int:
    parts = [int(part) for part in value.strip().split(":") if part]
    if not parts:
        return 0
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[-3] * 3600 + parts[-2] * 60 + parts[-1]


def transcript_url(number: int, body: str) -> str:
    body = html.unescape(body)
    candidates = [url.rstrip(".,;)") for url in INNERFRENCH_URL.findall(body)]
    number_path = re.compile(rf"/(?:e)?0*{number}(?:-|/)", re.IGNORECASE)

    for candidate in candidates:
        parsed = urllib.parse.urlparse(candidate)
        if parsed.path.strip("/") and number_path.search(parsed.path):
            return urllib.parse.urlunparse(parsed._replace(query="", fragment=""))

    if number == 199:
        return "https://innerfrench.com/199-et-si-on-se-rencontrait/"
    raise ValueError(f"No transcript page found for episode {number}")


def read_feed(source: str) -> bytes:
    path = Path(source)
    if path.exists():
        return path.read_bytes()
    request = urllib.request.Request(source, headers={"User-Agent": "FrenchPodcast/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def build_catalog(feed: bytes) -> list[Episode]:
    root = ET.fromstring(feed)
    episodes: list[Episode] = []

    for item in root.findall("./channel/item"):
        raw_title = (item.findtext("title") or "").strip()
        match = NUMBERED_TITLE.match(raw_title)
        if not match:
            continue

        number = int(match.group(1))
        enclosure = item.find("enclosure")
        if enclosure is None or not enclosure.get("url"):
            raise ValueError(f"Episode {number} has no audio enclosure")

        duration = item.findtext(f"{{{ITUNES_NS}}}duration") or "0"
        encoded = item.findtext(f"{{{CONTENT_NS}}}encoded") or ""
        published = parsedate_to_datetime(item.findtext("pubDate") or "").date().isoformat()
        episodes.append(
            Episode(
                number=number,
                title=" ".join(match.group(2).split()),
                date=published,
                durationSeconds=parse_duration(duration),
                audioUrl=enclosure.get("url") or "",
                audioBytes=int(enclosure.get("length") or 0),
                pageUrl=transcript_url(number, encoded),
            )
        )

    episodes.sort(key=lambda episode: episode.number, reverse=True)
    numbers = {episode.number for episode in episodes}
    expected = set(range(1, 200))
    if numbers != expected:
        raise ValueError(
            f"Catalog mismatch: missing={sorted(expected - numbers)}, "
            f"unexpected={sorted(numbers - expected)}"
        )
    return episodes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--feed",
        default="https://feed.podbean.com/innerfrench/feed.xml",
        help="RSS URL or previously downloaded XML file",
    )
    parser.add_argument(
        "--output", default="data/episode-catalog-source.json", help="Output JSON path"
    )
    parser.add_argument(
        "--index",
        default="data/episode-index-source.json",
        help="Canonical page and cover index captured from the official episode listing",
    )
    args = parser.parse_args()

    episodes = build_catalog(read_feed(args.feed))
    index_path = Path(args.index)
    if index_path.exists():
        indexed = {
            episode["number"]: episode
            for episode in json.loads(index_path.read_text())["episodes"]
        }
        for episode in episodes:
            if episode.number in indexed:
                episode.title = indexed[episode.number]["title"]
                episode.pageUrl = indexed[episode.number]["pageUrl"]
                episode.coverUrl = indexed[episode.number]["coverUrl"]
    payload = {
        "source": "https://feed.podbean.com/innerfrench/feed.xml",
        "catalogSource": "https://innerfrench.com/podcast/",
        "episodeCount": len(episodes),
        "audioBytes": sum(episode.audioBytes for episode in episodes),
        "durationSeconds": sum(episode.durationSeconds for episode in episodes),
        "episodes": [asdict(episode) for episode in episodes],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {len(episodes)} episodes to {output}")


if __name__ == "__main__":
    main()
