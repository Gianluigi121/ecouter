#!/usr/bin/env python3
"""Download, force-align, and discard each InnerFrench episode audio file."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
import urllib.request
from pathlib import Path

from faster_whisper import WhisperModel

from force_align_audio_library import align_lesson, recognize


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = PROJECT_ROOT / "data/episode-catalog-source.json"
DEFAULT_MODEL = PROJECT_ROOT / "models/faster-whisper-base"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


def download_audio(url: str, episode_number: int) -> Path:
    temporary = tempfile.NamedTemporaryFile(
        prefix=f"ecouter-episode-{episode_number:03d}-",
        suffix=".mp3",
        dir="/private/tmp",
        delete=False,
    )
    path = Path(temporary.name)
    try:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with temporary, urllib.request.urlopen(request, timeout=90) as response:
            shutil.copyfileobj(response, temporary, length=1024 * 1024)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path


def write_atomic(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--threads", type=int, default=3)
    parser.add_argument("--shard-index", type=int, default=0)
    parser.add_argument("--shard-count", type=int, default=1)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--episode",
        type=int,
        action="append",
        default=[],
        help="Only process this episode number; repeat to select several episodes",
    )
    args = parser.parse_args()

    entries = json.loads(args.catalog.read_text(encoding="utf-8"))["episodes"]
    if args.episode:
        if args.limit:
            parser.error("--limit cannot be combined with explicit --episode filters")
        selected = set(args.episode)
        available = {int(entry["number"]) for entry in entries}
        missing = sorted(selected - available)
        if missing:
            parser.error(f"episode numbers are absent from the catalog: {missing}")
        entries = [entry for entry in entries if int(entry["number"]) in selected]
    entries = [
        entry
        for index, entry in enumerate(entries)
        if index % args.shard_count == args.shard_index
    ]
    if args.limit:
        entries = entries[: args.limit]
    model = WhisperModel(
        str(args.model),
        device="cpu",
        compute_type="int8",
        cpu_threads=args.threads,
        num_workers=1,
    )

    started = time.monotonic()
    completed = 0
    skipped = 0
    failures: list[tuple[int, str]] = []
    for entry in entries:
        data_path = PROJECT_ROOT / f"public/data/episodes/episode-{entry['number']}.json"
        document = json.loads(data_path.read_text(encoding="utf-8"))
        alignment = document.get("alignment", {})
        already_aligned = alignment.get("frenchAudioMapping") or all(
            segment.get("words") for segment in document.get("segments", [])
        )
        if already_aligned and not args.force:
            skipped += 1
            continue

        audio_path: Path | None = None
        try:
            audio_path = download_audio(entry["audioUrl"], int(entry["number"]))
            recognized, duration = recognize(model, audio_path)
            match_rate = align_lesson(document, recognized, duration)
            document.setdefault("alignment", {}).update(
                {
                    "frenchAudioMapping": "global forced transcript alignment against original InnerFrench audio",
                    "frenchAudioSource": entry["audioUrl"],
                }
            )
            write_atomic(data_path, document)
            completed += 1
            elapsed = time.monotonic() - started
            print(
                f"shard {args.shard_index + 1}/{args.shard_count} "
                f"episode {entry['number']:03d}: {match_rate:.1%} exact, "
                f"{elapsed / completed:.1f}s/episode",
                flush=True,
            )
        except Exception as error:
            failures.append((int(entry["number"]), str(error)))
            print(
                f"shard {args.shard_index + 1}/{args.shard_count} "
                f"episode {entry['number']:03d}: ERROR {error}",
                flush=True,
            )
        finally:
            if audio_path:
                audio_path.unlink(missing_ok=True)

    if completed + skipped + len(failures) != len(entries):
        raise RuntimeError("episode processing accounting mismatch")
    if failures:
        print(
            "Failed episode numbers: "
            + ", ".join(str(number) for number, _ in failures),
            flush=True,
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
