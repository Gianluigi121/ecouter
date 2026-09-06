#!/usr/bin/env python3
"""Cache every original InnerFrench cover through its WordPress image CDN."""

from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


def cdn_url(source: str) -> str:
    parsed = urllib.parse.urlparse(source)
    return f"https://i0.wp.com/innerfrench.com{parsed.path}"


def extension(source: str) -> str:
    suffix = Path(urllib.parse.urlparse(source).path).suffix.lower()
    return suffix if suffix in {".jpg", ".jpeg", ".png", ".webp"} else ".jpg"


def download(episode: dict, output: Path) -> tuple[int, str]:
    suffix = extension(episode["coverUrl"])
    destination = output / f"episode-{episode['number']}{suffix}"
    if destination.exists() and destination.stat().st_size > 1_000:
        return episode["number"], f"/covers/{destination.name}"

    request = urllib.request.Request(
        cdn_url(episode["coverUrl"]),
        headers={"User-Agent": "FrenchPodcast/1.0"},
    )
    temporary = destination.with_suffix(destination.suffix + ".part")
    with urllib.request.urlopen(request, timeout=90) as response:
        temporary.write_bytes(response.read())
    if temporary.stat().st_size <= 1_000:
        temporary.unlink(missing_ok=True)
        raise ValueError(f"Cover for episode {episode['number']} is unexpectedly small")
    temporary.replace(destination)
    return episode["number"], f"/covers/{destination.name}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", default="data/episode-catalog-source.json")
    parser.add_argument("--output", default="public/covers")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    catalog_path = Path(args.catalog)
    catalog = json.loads(catalog_path.read_text())
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    local_covers: dict[int, str] = {}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(download, episode, output): episode
            for episode in catalog["episodes"]
        }
        for completed, future in enumerate(as_completed(futures), start=1):
            episode = futures[future]
            try:
                number, path = future.result()
                local_covers[number] = path
                print(f"[{completed:03d}/199] episode {number:03d}", flush=True)
            except Exception as error:
                print(f"[{completed:03d}/199] episode {episode['number']:03d}: {error}", flush=True)

    for episode in catalog["episodes"]:
        if episode["number"] in local_covers:
            episode["localCover"] = local_covers[episode["number"]]
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    print(f"Cached {len(local_covers)} original covers", flush=True)


if __name__ == "__main__":
    main()
