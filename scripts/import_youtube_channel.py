#!/usr/bin/env python3
"""Refresh one configured YouTube channel and its bilingual lesson files.

Video binaries are never downloaded. Public French captions are cached locally,
then converted to the synchronized lesson schema used by the shared player.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from align_bilingual_library import write_atomic
from apply_reviewed_youtube_fixes import apply_reviewed_fixes
from import_youtube_prototype import (
    DEFAULT_MODEL,
    imported_document,
    load_translation_runtime,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = PROJECT_ROOT / "data" / "youtube-catalog-source.json"


@dataclass(frozen=True)
class ChannelConfig:
    """Stable display metadata plus the channel-specific inclusion rule."""

    id: str
    slug: str
    youtube_channel_id: str
    name: str
    handle: str
    url: str
    description: str
    category: str
    cover_video_id: str
    min_duration_seconds: int = 0

    def public_record(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "slug": self.slug,
            "youtubeChannelId": self.youtube_channel_id,
            "name": self.name,
            "handle": self.handle,
            "url": self.url,
            "description": self.description,
            "category": self.category,
            "coverUrl": f"https://i.ytimg.com/vi/{self.cover_video_id}/hqdefault.jpg",
            "minDurationSeconds": self.min_duration_seconds,
        }


# Adding a channel requires one configuration entry. Inventory, captions,
# translation, word alignment, auditing, and publishing remain shared.
CHANNELS: dict[str, ChannelConfig] = {
    "leo": ChannelConfig(
        id="leo-french-teacher",
        slug="leo",
        youtube_channel_id="UCuZ4Np7Sg_Tu6Geq71JaeeA",
        name="Leo French Teacher",
        handle="@LeoFrenchTeacher",
        url="https://www.youtube.com/@LeoFrenchTeacher",
        description="Comprehensible French for real-life listening.",
        category="Comprehensible French",
        # This outdoor portrait reads as a channel image better than the
        # text-heavy thumbnail that previously represented Leo.
        cover_video_id="iDLP6Hs3FMw",
    ),
    "adeline": ChannelConfig(
        id="adeline-talks",
        slug="adeline",
        youtube_channel_id="UCVPtefCRdBWnqTftTsORUvA",
        name="Adeline Talks",
        handle="@AdelineTalks",
        url="https://www.youtube.com/@AdelineTalks",
        description="Slow French vlogs, books, travel, and everyday life.",
        category="Slow French vlogs",
        cover_video_id="Y6F-366sqtw",
        min_duration_seconds=600,
    ),
    "gaspard": ChannelConfig(
        id="gaspard-francais",
        slug="gaspard",
        youtube_channel_id="UC_QFBm2uiTOwTwxRJLUjfZQ",
        name="Gaspard Français",
        handle="@GaspardFrançais",
        url="https://www.youtube.com/@GaspardFran%C3%A7ais",
        description="Natural spoken French through stories, vlogs, and lessons.",
        category="Natural spoken French",
        cover_video_id="tsdU1kkA8N0",
    ),
}


def yt_dlp(*arguments: str) -> subprocess.CompletedProcess[str]:
    """Run yt-dlp as a child process without hiding a recoverable failure."""
    return subprocess.run(
        [sys.executable, "-m", "yt_dlp", *arguments],
        check=False,
        capture_output=True,
        text=True,
    )


def normalized_date(entry: dict[str, Any]) -> str:
    compact = str(entry.get("upload_date") or "")
    if len(compact) == 8 and compact.isdigit():
        return f"{compact[:4]}-{compact[4:6]}-{compact[6:]}"
    timestamp = entry.get("timestamp")
    if isinstance(timestamp, (int, float)):
        return dt.datetime.fromtimestamp(timestamp, tz=dt.timezone.utc).date().isoformat()
    return ""


def public_video(
    entry: dict[str, Any],
    position: int,
    channel: ChannelConfig,
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize one remote/cached video into the catalog shape used by React."""
    video_id = str(entry.get("id") or "").strip()
    if not video_id:
        raise RuntimeError(f"channel entry {position} has no video id")
    previous = previous or {}
    duration = previous.get("durationSeconds") or entry.get("duration")
    duration_seconds = int(float(duration)) if isinstance(duration, (int, float)) else 0
    result = {
        "id": video_id,
        "channelId": channel.id,
        "title": str(previous.get("title") or entry.get("title") or video_id).strip(),
        "uploadDate": str(previous.get("uploadDate") or normalized_date(entry)),
        "durationSeconds": duration_seconds,
        "thumbnailUrl": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "dataPath": f"/data/youtube/{channel.slug}/{video_id}.json",
        "status": str(previous.get("status") or "pending"),
        "captionLanguage": str(previous.get("captionLanguage") or "fr"),
        "captionKind": str(previous.get("captionKind") or "auto"),
        "position": position,
    }
    if previous.get("unavailableReason"):
        result["unavailableReason"] = str(previous["unavailableReason"])
    return result


def remote_inventory(
    channel: ChannelConfig,
    previous: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Read newest-first channel order and apply its duration policy."""
    result = yt_dlp(
        "--flat-playlist",
        "--dump-single-json",
        "--no-warnings",
        f"{channel.url}/videos",
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "yt-dlp channel inventory failed")
    payload = json.loads(result.stdout)
    entries = [entry for entry in payload.get("entries", []) if entry]
    videos = [
        public_video(entry, index, channel, previous.get(str(entry.get("id"))))
        for index, entry in enumerate(entries, 1)
    ]
    if channel.min_duration_seconds:
        # An unknown flat-playlist duration is retained and checked again after
        # the full metadata request. Known short videos never enter the pipeline.
        videos = [
            video
            for video in videos
            if not video["durationSeconds"]
            or video["durationSeconds"] > channel.min_duration_seconds
        ]
    for position, video in enumerate(videos, 1):
        video["position"] = position
    return videos


def catalog_document(catalog_path: Path) -> dict[str, Any]:
    """Load schema v2, upgrading the original Leo-only catalog in memory."""
    if not catalog_path.exists():
        return {"schemaVersion": 2, "channels": []}
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    if isinstance(payload.get("channels"), list):
        return payload
    if payload.get("channel"):
        return {
            "schemaVersion": 2,
            "channels": [
                {
                    **payload["channel"],
                    "slug": "leo",
                    "category": CHANNELS["leo"].category,
                    "coverUrl": CHANNELS["leo"].public_record()["coverUrl"],
                    "minDurationSeconds": 0,
                    "videos": payload.get("videos", []),
                }
            ],
        }
    return {"schemaVersion": 2, "channels": []}


def cached_inventory(catalog_path: Path, channel_id: str) -> list[dict[str, Any]]:
    payload = catalog_document(catalog_path)
    channel = next(
        (entry for entry in payload.get("channels", []) if entry.get("id") == channel_id),
        None,
    )
    return [dict(video) for video in (channel or {}).get("videos", [])]


def fetch_caption(
    video_id: str,
    cache_dir: Path,
    refresh: bool,
) -> tuple[Path | None, dict[str, Any] | None, str | None]:
    """Cache public French captions and metadata, never the video binary."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{video_id}.fr.json3"
    info_path = cache_dir / f"{video_id}.info.json"
    if path.exists() and not refresh:
        info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else None
        return path, info, None

    with tempfile.TemporaryDirectory(prefix=f"youtube-{video_id}-", dir=cache_dir) as directory:
        template = str(Path(directory) / "%(id)s.%(ext)s")
        result = yt_dlp(
            "--skip-download",
            "--write-subs",
            "--write-auto-subs",
            "--sub-langs",
            "fr.*",
            "--sub-format",
            "json3",
            "--write-info-json",
            "--retries",
            "5",
            "--sleep-requests",
            "0.5",
            "--output",
            template,
            "--no-warnings",
            f"https://www.youtube.com/watch?v={video_id}",
        )
        caption_candidates = sorted(
            Path(directory).glob(f"{video_id}.fr*.json3"),
            key=lambda candidate: (
                candidate.name != f"{video_id}.fr.json3",
                len(candidate.name),
            ),
        )
        candidate = caption_candidates[0] if caption_candidates else None
        info_candidate = Path(directory) / f"{video_id}.info.json"
        if result.returncode or candidate is None:
            return None, None, (result.stderr.strip() or "French captions unavailable")[-500:]
        payload = json.loads(candidate.read_text(encoding="utf-8"))
        if not any(event.get("segs") for event in payload.get("events", [])):
            return None, None, "French caption track contains no spoken cues"
        write_atomic(path, payload)
        if info_candidate.exists():
            write_atomic(info_path, json.loads(info_candidate.read_text(encoding="utf-8")))
    info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else None
    return path, info, None


def apply_exact_metadata(video: dict[str, Any], info: dict[str, Any] | None) -> None:
    if not info:
        return
    video["title"] = str(info.get("title") or video["title"]).strip()
    exact_date = normalized_date(info)
    if exact_date:
        video["uploadDate"] = exact_date
    duration = info.get("duration")
    if isinstance(duration, (int, float)) and duration > 0:
        video["durationSeconds"] = int(float(duration))
    subtitles = info.get("subtitles") or {}
    video["captionKind"] = "manual" if any(
        str(language).startswith("fr") for language in subtitles
    ) else "auto"


def ready_output(path: Path, video_id: str) -> bool:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return False
    return payload.get("video", {}).get("id") == video_id and bool(payload.get("segments"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", choices=sorted(CHANNELS), default="leo")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--catalog-output", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--captions-cache", type=Path)
    parser.add_argument("--offline-catalog", type=Path)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--retry-unavailable", action="store_true")
    args = parser.parse_args()

    channel = CHANNELS[args.channel]
    output_dir = args.output_dir or (
        PROJECT_ROOT / "public" / "data" / "youtube" / channel.slug
    )
    captions_cache = args.captions_cache or (
        PROJECT_ROOT / ".cache" / "youtube" / channel.slug
    )
    prior_path = args.offline_catalog or args.catalog_output
    previous_videos = cached_inventory(prior_path, channel.id)
    previous = {video["id"]: video for video in previous_videos}
    videos = previous_videos if args.offline_catalog else remote_inventory(channel, previous)
    output_dir.mkdir(parents=True, exist_ok=True)
    runtime = None
    counts = {"ready": 0, "unavailable": 0, "error": 0}
    included_videos: list[dict[str, Any]] = []

    for position, video in enumerate(videos, 1):
        video["position"] = position
        video["channelId"] = channel.id
        output = output_dir / f"{video['id']}.json"
        if ready_output(output, video["id"]) and not args.refresh:
            video["status"] = "ready"
            video.pop("unavailableReason", None)
            counts["ready"] += 1
            included_videos.append(video)
            print(f"[{position}/{len(videos)}] cached {video['id']}")
            continue
        if video.get("status") == "unavailable" and not args.retry_unavailable and not args.refresh:
            counts["unavailable"] += 1
            included_videos.append(video)
            continue

        caption_path, info, error = fetch_caption(video["id"], captions_cache, args.refresh)
        if caption_path is None:
            video["status"] = "unavailable"
            video["unavailableReason"] = error or "French captions unavailable"
            counts["unavailable"] += 1
            included_videos.append(video)
            print(
                f"[{position}/{len(videos)}] unavailable {video['id']}: "
                f"{video['unavailableReason']}"
            )
            continue

        apply_exact_metadata(video, info)
        if (
            channel.min_duration_seconds
            and video["durationSeconds"] <= channel.min_duration_seconds
        ):
            print(
                f"[{position}/{len(videos)}] skipped {video['id']}: "
                f"{video['durationSeconds']}s is not over "
                f"{channel.min_duration_seconds}s"
            )
            continue

        try:
            if runtime is None:
                runtime = load_translation_runtime(args.model)
            captions = json.loads(caption_path.read_text(encoding="utf-8"))
            metadata = {
                **video,
                "channel": channel.name,
                "captionSource": (
                    "YouTube French captions"
                    if video["captionKind"] == "manual"
                    else "YouTube French auto-generated captions"
                ),
            }
            document = imported_document(metadata, captions, runtime)
            write_atomic(output, document)
        except Exception as exception:  # keep one bad video from aborting a refresh
            video["status"] = "error"
            video["unavailableReason"] = f"{type(exception).__name__}: {exception}"[:500]
            counts["error"] += 1
            included_videos.append(video)
            print(
                f"[{position}/{len(videos)}] error {video['id']}: "
                f"{video['unavailableReason']}"
            )
            continue
        video["status"] = "ready"
        video.pop("unavailableReason", None)
        counts["ready"] += 1
        included_videos.append(video)
        print(f"[{position}/{len(videos)}] imported {video['id']}")

    for position, video in enumerate(included_videos, 1):
        video["position"] = position

    # Leo has a few durable human-reviewed exceptions. Generated files for all
    # other channels stay entirely pipeline-produced.
    if channel.slug == "leo":
        reviewed_count = apply_reviewed_fixes(runtime, output_dir)
        print(f"Re-applied {reviewed_count} reviewed passage fixes")

    catalog = catalog_document(args.catalog_output)
    published_channel = {**channel.public_record(), "videos": included_videos}
    other_channels = [
        entry
        for entry in catalog.get("channels", [])
        if entry.get("id") != channel.id
    ]
    configured_order = {
        config.id: index for index, config in enumerate(CHANNELS.values())
    }
    catalog = {
        "schemaVersion": 2,
        "channels": sorted(
            [*other_channels, published_channel],
            key=lambda entry: configured_order.get(
                str(entry.get("id")), len(configured_order)
            ),
        ),
    }
    args.catalog_output.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(args.catalog_output, catalog)  # publish the catalog last
    print(
        json.dumps(
            {"channel": channel.name, "videos": len(included_videos), **counts},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
