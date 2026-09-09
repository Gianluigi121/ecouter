#!/usr/bin/env python3
"""Verify published French word timing and bilingual word mappings."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Audit:
    files: int = 0
    segments: int = 0
    french_words: int = 0
    english_words: int = 0
    exact_french_words: int = 0
    max_english_source_run: int = 0
    errors: list[str] = field(default_factory=list)

    def error(self, path: Path, segment: int | None, message: str) -> None:
        location = path.relative_to(PROJECT_ROOT).as_posix()
        if segment is not None:
            location += f":segment[{segment}]"
        self.errors.append(f"{location}: {message}")


def published_files() -> list[tuple[str, Path]]:
    files: list[tuple[str, Path]] = [
        ("innerfrench", path)
        for path in sorted(
            (PROJECT_ROOT / "public/data/episodes").glob("episode-*.json")
        )
    ]
    catalog = json.loads(
        (PROJECT_ROOT / "data/dictation-catalog-source.json").read_text(
            encoding="utf-8"
        )
    )
    files.extend(
        (
            "dictation",
            PROJECT_ROOT / "public" / entry["dataPath"].removeprefix("/"),
        )
        for entry in catalog["lessons"]
    )
    files.extend(
        ("youtube", path)
        for path in sorted((PROJECT_ROOT / "public/data/youtube").glob("*.json"))
    )
    return files


def audit_file(collection: str, path: Path, audit: Audit) -> None:
    document = json.loads(path.read_text(encoding="utf-8"))
    audit.files += 1
    alignment = document.get("alignment", {})
    if collection in {"innerfrench", "dictation"} and not alignment.get(
        "frenchAudioMapping"
    ):
        audit.error(path, None, "missing real-audio French alignment metadata")
    if alignment.get("englishMappingVersion") != 2:
        audit.error(path, None, "missing current English mapping metadata")

    previous_segment_end = -1.0
    for segment_index, segment in enumerate(document.get("segments", [])):
        audit.segments += 1
        start = float(segment["start"])
        end = float(segment["end"])
        if end <= start:
            audit.error(path, segment_index, f"invalid segment range {start}..{end}")
        if start + 0.015 < previous_segment_end:
            audit.error(
                path,
                segment_index,
                f"segment overlaps previous end {previous_segment_end:.3f}",
            )
        previous_segment_end = max(previous_segment_end, end)

        visible_french = str(segment.get("french", "")).split()
        if re.search(
            r"\[/?(?:sonaar|sonar|simple_tooltip)|\[\d{1,2}:\d{2}(?::\d{2})?\]",
            str(segment.get("french", "")),
            re.IGNORECASE,
        ):
            audit.error(path, segment_index, "French text contains non-spoken CMS markup")
        cues = segment.get("words") or []
        audit.french_words += len(cues)
        if len(cues) != len(visible_french):
            audit.error(
                path,
                segment_index,
                f"French cue count {len(cues)} != visible word count {len(visible_french)}",
            )
        cue_labels = [str(cue.get("word", "")) for cue in cues]
        if cue_labels != visible_french:
            audit.error(path, segment_index, "French cue labels differ from visible text")

        previous_word_end = start
        for word_index, cue in enumerate(cues):
            word_start = float(cue["start"])
            word_end = float(cue["end"])
            if word_end <= word_start:
                audit.error(path, segment_index, f"invalid French cue {word_index}")
            if word_start + 0.015 < previous_word_end:
                audit.error(path, segment_index, f"French cue {word_index} is nonmonotonic")
            if word_start < start - 0.015 or word_end > end + 0.015:
                audit.error(path, segment_index, f"French cue {word_index} outside segment")
            previous_word_end = max(previous_word_end, word_end)
            if cue.get("timingSource") == "audio-asr-exact":
                audit.exact_french_words += 1

        visible_english = str(segment.get("english", "")).split()
        phrases = segment.get("englishPhrases") or []
        audit.english_words += len(phrases)
        if len(phrases) != len(visible_english):
            audit.error(
                path,
                segment_index,
                f"English cue count {len(phrases)} != visible word count {len(visible_english)}",
            )
        if [str(phrase.get("phrase", "")) for phrase in phrases] != visible_english:
            audit.error(path, segment_index, "English cue labels differ from published text")

        source_count = len(cues)
        previous_source = -1
        current_source_run = 0
        for phrase_index, phrase in enumerate(phrases):
            if phrase.get("targetWordIndex") != phrase_index:
                audit.error(
                    path,
                    segment_index,
                    f"English cue {phrase_index} has the wrong target word index",
                )
            source_start = phrase.get("sourceWordStart")
            source_end = phrase.get("sourceWordEnd")
            if not isinstance(source_start, int) or not isinstance(source_end, int):
                audit.error(path, segment_index, f"English cue {phrase_index} lacks source word mapping")
                continue
            if not (0 <= source_start < source_end <= source_count):
                audit.error(path, segment_index, f"English cue {phrase_index} source mapping out of range")
            if source_start < previous_source:
                audit.error(path, segment_index, f"English cue {phrase_index} source mapping goes backward")
            if source_start == previous_source:
                current_source_run += 1
            else:
                current_source_run = 1
            audit.max_english_source_run = max(
                audit.max_english_source_run, current_source_run
            )
            previous_source = max(previous_source, source_start)

        sentence_pairs = segment.get("sentencePairs") or []
        pair_french = " ".join(
            str(pair.get("french", "")).strip() for pair in sentence_pairs
        ).strip()
        pair_english = " ".join(
            str(pair.get("english", "")).strip() for pair in sentence_pairs
        ).strip()
        if " ".join(pair_french.split()) != " ".join(
            str(segment.get("french", "")).split()
        ):
            audit.error(path, segment_index, "sentence-pair French differs from published text")
        if " ".join(pair_english.split()) != " ".join(
            str(segment.get("english", "")).split()
        ):
            audit.error(path, segment_index, "sentence-pair English differs from published text")

        for value in (
            segment.get("english", ""),
            *(p.get("phrase", "") for p in phrases),
        ):
            if re.search(
                r"[⁇�\u3400-\u9fff]|\?\?|<unk>|\[/?(?:sonaar|sonar|simple_tooltip)",
                str(value),
                re.IGNORECASE,
            ):
                audit.error(path, segment_index, "English text contains a corrupted token")
                break


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-errors", type=int, default=100)
    args = parser.parse_args()
    audit = Audit()
    files = published_files()
    for collection, path in files:
        audit_file(collection, path, audit)

    exact_rate = audit.exact_french_words / max(1, audit.french_words)
    print(
        f"Audited {audit.files} files, {audit.segments} segments, "
        f"{audit.french_words} French cues, and {audit.english_words} English cues."
    )
    print(f"Direct ASR-confirmed French cues: {exact_rate:.1%}")
    print(f"Longest consecutive English-to-French source run: {audit.max_english_source_run}")
    if audit.errors:
        print(f"FAILED with {len(audit.errors)} issue(s):")
        for error in audit.errors[: args.max_errors]:
            print(f"- {error}")
        if len(audit.errors) > args.max_errors:
            print(f"- … {len(audit.errors) - args.max_errors} more")
        raise SystemExit(1)
    print("PASS: every published cue is complete, monotonic, in range, and text-preserving.")


if __name__ == "__main__":
    main()
