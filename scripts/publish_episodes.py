#!/usr/bin/env python3
"""Split the translated master file into browser-friendly episode payloads."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/episodes-source.json")
    parser.add_argument("--output", default="public/data/episodes")
    parser.add_argument("--episode-18-alignment", default="public/data/episode-18-alignment.json")
    parser.add_argument("--timeline", default="data/episodes-fr-source.json")
    args = parser.parse_args()

    source = json.loads(Path(args.input).read_text())
    timeline_source = json.loads(Path(args.timeline).read_text())
    timelines = {episode["number"]: episode for episode in timeline_source["episodes"]}
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    alignment = json.loads(Path(args.episode_18_alignment).read_text())
    episode_18_words = {
        segment["id"]: segment.get("words", []) for segment in alignment["segments"]
    }

    for episode in source["episodes"]:
        timeline = timelines[episode["number"]]
        if len(timeline["segments"]) != len(episode["segments"]):
            raise ValueError(f"Timeline paragraph mismatch for episode {episode['number']}")
        segments = []
        for index, segment in enumerate(episode["segments"], start=1):
            segment_id = f"p{index:03d}"
            timing = timeline["segments"][index - 1]
            published = {
                "id": segment_id,
                "start": timing["start"],
                "end": timing["end"],
                "french": segment["text"],
                "english": segment["english"],
            }
            if segment.get("speaker"):
                published["speaker"] = segment["speaker"]
            if episode["number"] == 18:
                # Episode 18 already has full ASR-derived word timings and a
                # reviewed paragraph translation, so keep that richer source.
                published["words"] = episode_18_words.get(
                    f"p{index:02d}", episode_18_words.get(segment_id, [])
                )
            elif segment.get("sentencePairs"):
                published["sentencePairs"] = segment["sentencePairs"]
            segments.append(published)

        payload = {
            "number": episode["number"],
            "title": episode["title"],
            "durationSeconds": timeline["durationSeconds"],
            "segments": segments,
        }
        path = output / f"episode-{episode['number']}.json"
        path.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
        )

    print(f"Published {len(source['episodes'])} episode files to {output}")


if __name__ == "__main__":
    main()
