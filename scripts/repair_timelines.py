#!/usr/bin/env python3
"""Repair malformed and duplicate publisher timestamps without losing anchors."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def weight(text: str) -> int:
    return max(1, sum(not character.isspace() for character in text))


def distribute_boundaries(
    starts: list[float], segments: list[dict], first: int, last: int, low: float, high: float
) -> None:
    """Fill starts[first:last] between two trusted boundary timestamps."""
    if first >= last:
        return
    indices = list(range(first, last))
    weights = [weight(segments[index]["text"]) for index in indices]
    total = sum(weights) or 1
    elapsed = 0
    for offset, index in enumerate(indices):
        starts[index] = low + (elapsed / total) * (high - low)
        elapsed += weights[offset]


def repair_episode(episode: dict, authoritative_duration: float) -> dict:
    segments = episode["segments"]
    if not segments:
        return {"number": episode["number"], "invalid": 0, "duplicates": 0}

    original = [float(segment["start"]) for segment in segments]
    duration = authoritative_duration
    valid = [False] * len(original)
    last_valid = -1.0
    for index, start in enumerate(original):
        if 0 <= start < duration - 0.05 and start >= last_valid:
            valid[index] = True
            last_valid = start

    effective_duration = duration
    starts = original[:]

    cursor = 0
    while cursor < len(starts):
        if valid[cursor]:
            cursor += 1
            continue
        block_start = cursor
        while cursor < len(starts) and not valid[cursor]:
            cursor += 1
        previous = block_start - 1
        following = cursor
        low = starts[previous] if previous >= 0 else 0.0
        high = starts[following] if following < len(starts) else effective_duration
        distribute_boundaries(starts, segments, block_start, following, low, high)

    duplicate_count = 0
    cursor = 0
    while cursor < len(starts):
        run_end = cursor + 1
        while run_end < len(starts) and abs(starts[run_end] - starts[cursor]) < 0.001:
            run_end += 1
        if run_end - cursor > 1:
            duplicate_count += run_end - cursor - 1
            high = starts[run_end] if run_end < len(starts) else effective_duration
            distribute_boundaries(starts, segments, cursor, run_end, starts[cursor], high)
        cursor = run_end

    # A final safety pass guarantees a strictly increasing click timeline.
    for index in range(1, len(starts)):
        if starts[index] <= starts[index - 1]:
            starts[index] = starts[index - 1] + 0.05
    effective_duration = max(effective_duration, starts[-1] + 0.05)

    for index, segment in enumerate(segments):
        segment["start"] = round(starts[index], 3)
        segment["end"] = round(
            starts[index + 1] if index + 1 < len(starts) else effective_duration, 3
        )
    episode["durationSeconds"] = round(effective_duration, 3)
    return {
        "number": episode["number"],
        "invalid": valid.count(False),
        "duplicates": duplicate_count,
        "duration": episode["durationSeconds"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/episodes-fr-source.json")
    parser.add_argument("--catalog", default="data/episode-catalog-source.json")
    args = parser.parse_args()
    path = Path(args.input)
    payload = json.loads(path.read_text())
    catalog = json.loads(Path(args.catalog).read_text())
    durations = {
        episode["number"]: float(episode["durationSeconds"])
        for episode in catalog["episodes"]
    }
    reports = [
        repair_episode(episode, durations[episode["number"]])
        for episode in payload["episodes"]
    ]
    payload["segmentCount"] = sum(len(episode["segments"]) for episode in payload["episodes"])
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    changed = [report for report in reports if report["invalid"] or report["duplicates"]]
    print(
        f"Repaired {len(changed)} episodes: "
        f"{sum(item['invalid'] for item in changed)} malformed anchors, "
        f"{sum(item['duplicates'] for item in changed)} duplicate anchors"
    )


if __name__ == "__main__":
    main()
