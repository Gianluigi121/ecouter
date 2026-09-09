#!/usr/bin/env python3
"""Refresh the caption-only Leo French Teacher catalog and lesson files.

Video binaries are never downloaded. Public French captions are cached locally,
then converted to the synchronized lesson schema used by the player.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import tempfile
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
DEFAULT_CHANNEL_URL = "https://www.youtube.com/@LeoFrenchTeacher/videos"
DEFAULT_CHANNEL_SLUG = "leo"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "public" / "data" / "youtube" / DEFAULT_CHANNEL_SLUG
DEFAULT_CATALOG = PROJECT_ROOT / "data" / "youtube-catalog-source.json"
DEFAULT_CACHE = PROJECT_ROOT / ".cache" / "youtube" / DEFAULT_CHANNEL_SLUG
YOUTUBE_CHANNEL = {
    "id": "leo-french-teacher",
    "youtubeChannelId": "UCuZ4Np7Sg_Tu6Geq71JaeeA",
    "name": "Leo French Teacher",
    "handle": "@LeoFrenchTeacher",
    "url": "https://www.youtube.com/@LeoFrenchTeacher",
    "description": "Comprehensible French for real-life listening.",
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
    channel_slug: str,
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
        "title": str(previous.get("title") or entry.get("title") or video_id).strip(),
        "uploadDate": str(previous.get("uploadDate") or normalized_date(entry)),
        "durationSeconds": duration_seconds,
        "thumbnailUrl": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "dataPath": f"/data/youtube/{channel_slug}/{video_id}.json",
        "status": str(previous.get("status") or "pending"),
        "captionLanguage": "fr",
        "captionKind": "auto",
        "position": position,
    }
    if previous.get("unavailableReason"):
        result["unavailableReason"] = str(previous["unavailableReason"])
    return result


def remote_inventory(
    channel_url: str,
    channel_slug: str,
    previous: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Read channel order first; individual video details are hydrated later."""
    result = yt_dlp(
        "--flat-playlist",
        "--dump-single-json",
        "--no-warnings",
        channel_url,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "yt-dlp channel inventory failed")
    payload = json.loads(result.stdout)
    entries = [entry for entry in payload.get("entries", []) if entry]
    # Preserve the channel's newest-first order. The flat endpoint usually omits
    # exact dates and rounds durations, so merge known metadata and hydrate new
    # entries from their individual caption/info fetches below.
    return [
        public_video(entry, index, channel_slug, previous.get(str(entry.get("id"))))
        for index, entry in enumerate(entries, 1)
    ]


def cached_inventory(catalog_path: Path) -> list[dict[str, Any]]:
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    return [dict(video) for video in payload.get("videos", [])]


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
            "--write-auto-subs",
            "--sub-langs",
            "fr",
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
        candidate = Path(directory) / f"{video_id}.fr.json3"
        info_candidate = Path(directory) / f"{video_id}.info.json"
        if result.returncode or not candidate.exists():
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


def ready_output(path: Path, video_id: str) -> bool:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return False
    return payload.get("video", {}).get("id") == video_id and bool(payload.get("segments"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--catalog-output", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--captions-cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--offline-catalog", type=Path)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--retry-unavailable", action="store_true")
    args = parser.parse_args()

    prior_path = args.offline_catalog or args.catalog_output
    previous_videos = cached_inventory(prior_path) if prior_path.exists() else []
    previous = {video["id"]: video for video in previous_videos}
    videos = (
        previous_videos
        if args.offline_catalog
        else remote_inventory(DEFAULT_CHANNEL_URL, DEFAULT_CHANNEL_SLUG, previous)
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    runtime = None
    counts = {"ready": 0, "unavailable": 0, "error": 0}

    for position, video in enumerate(videos, 1):
        video["position"] = position
        output = args.output_dir / f"{video['id']}.json"
        if ready_output(output, video["id"]) and not args.refresh:
            video["status"] = "ready"
            video.pop("unavailableReason", None)
            counts["ready"] += 1
            print(f"[{position}/{len(videos)}] cached {video['id']}")
            continue
        if video.get("status") == "unavailable" and not args.retry_unavailable and not args.refresh:
            counts["unavailable"] += 1
            continue

        caption_path, info, error = fetch_caption(
            video["id"], args.captions_cache, args.refresh
        )
        if caption_path is None:
            video["status"] = "unavailable"
            video["unavailableReason"] = error or "French captions unavailable"
            counts["unavailable"] += 1
            print(
                f"[{position}/{len(videos)}] unavailable {video['id']}: "
                f"{video['unavailableReason']}"
            )
            continue
        apply_exact_metadata(video, info)
        try:
            if runtime is None:
                runtime = load_translation_runtime(args.model)
            captions = json.loads(caption_path.read_text(encoding="utf-8"))
            metadata = {
                **video,
                "channel": YOUTUBE_CHANNEL["name"],
                "captionSource": "YouTube French auto-generated captions",
            }
            document = imported_document(metadata, captions, runtime)
            write_atomic(output, document)
        except Exception as exception:  # keep one bad video from aborting a refresh
            video["status"] = "error"
            video["unavailableReason"] = f"{type(exception).__name__}: {exception}"[:500]
            counts["error"] += 1
            print(
                f"[{position}/{len(videos)}] error {video['id']}: "
                f"{video['unavailableReason']}"
            )
            continue
        video["status"] = "ready"
        video.pop("unavailableReason", None)
        counts["ready"] += 1
        print(f"[{position}/{len(videos)}] imported {video['id']}")

    # Generated files are not the final publishing state: reapply durable,
    # human-reviewed caption/translation exceptions before exposing the catalog.
    reviewed_count = apply_reviewed_fixes(runtime, args.output_dir)
    print(f"Re-applied {reviewed_count} reviewed passage fixes")

    catalog = {
        "schemaVersion": 1,
        "channel": YOUTUBE_CHANNEL,
        "videos": videos,
    }
    args.catalog_output.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(args.catalog_output, catalog)  # publish the catalog last
    print(json.dumps({"videos": len(videos), **counts}, indent=2))


if __name__ == "__main__":
    main()
