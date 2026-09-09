#!/usr/bin/env python3
"""Collapse blank published segments onto the following spoken boundary."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def write_atomic(path: Path, payload: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def normalize(document: dict[str, Any]) -> bool:
    segments = document.get("segments", [])
    changed = False
    for index, segment in enumerate(segments):
        if segment.get("french", "").strip() or segment.get("words"):
            continue

        next_start = next(
            (
                float(candidate["words"][0]["start"])
                for candidate in segments[index + 1 :]
                if candidate.get("words")
            ),
            None,
        )
        previous_words = segments[index - 1].get("words", []) if index else []
        previous_end = (
            float(previous_words[-1]["end"])
            if previous_words
            else float(segments[index - 1]["end"])
            if index
            else 0.0
        )
        if next_start is None:
            next_start = previous_end + 0.001

        if index and float(segments[index - 1]["end"]) != previous_end:
            segments[index - 1]["end"] = previous_end
            changed = True
        if float(segment.get("start", 0.0)) != previous_end:
            segment["start"] = previous_end
            changed = True
        if float(segment.get("end", 0.0)) != next_start:
            segment["end"] = next_start
            changed = True
    return changed


def main() -> None:
    paths = sorted((PROJECT_ROOT / "public/data/episodes").glob("episode-*.json"))
    paths += sorted((PROJECT_ROOT / "public/data/dictation").glob("*.json"))
    paths += sorted((PROJECT_ROOT / "public/data/youtube").glob("*.json"))
    changed_paths: list[Path] = []
    for path in paths:
        document = json.loads(path.read_text(encoding="utf-8"))
        if normalize(document):
            write_atomic(path, document)
            changed_paths.append(path)
    print(f"Normalized blank segment boundaries in {len(changed_paths)} file(s)")
    for path in changed_paths:
        print(path.relative_to(PROJECT_ROOT))


if __name__ == "__main__":
    main()
