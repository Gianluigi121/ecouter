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
    short_french_cues: int = 0
    long_french_cues: int = 0
    intentional_dictation_repeats: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, path: Path, segment: int | None, message: str) -> None:
        location = path.relative_to(PROJECT_ROOT).as_posix()
        if segment is not None:
            location += f":segment[{segment}]"
        self.errors.append(f"{location}: {message}")

    def warn(self, path: Path, segment: int | None, message: str) -> None:
        location = path.relative_to(PROJECT_ROOT).as_posix()
        if segment is not None:
            location += f":segment[{segment}]"
        self.warnings.append(f"{location}: {message}")


def normalized_words(value: str) -> list[str]:
    return [
        token
        for token in re.sub(r"[^\wÀ-ÖØ-öø-ÿ’-]+", " ", value.lower()).split()
        if token
    ]


def adjacent_ngram_overlap(previous: str, current: str, size: int = 5) -> float:
    previous_words = normalized_words(previous)
    current_words = normalized_words(current)
    if len(previous_words) < size * 4 or len(current_words) < size * 4:
        return 0.0
    previous_ngrams = {
        tuple(previous_words[index : index + size])
        for index in range(len(previous_words) - size + 1)
    }
    current_ngrams = {
        tuple(current_words[index : index + size])
        for index in range(len(current_words) - size + 1)
    }
    return len(previous_ngrams & current_ngrams) / max(
        1, min(len(previous_ngrams), len(current_ngrams))
    )


def published_files(audit: Audit) -> list[tuple[str, Path]]:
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
    youtube_catalog_path = PROJECT_ROOT / "data/youtube-catalog-source.json"
    youtube_catalog = json.loads(youtube_catalog_path.read_text(encoding="utf-8"))
    channels = youtube_catalog.get("channels", [])
    if not isinstance(channels, list) or not channels:
        audit.error(youtube_catalog_path, None, "YouTube catalog has no channels")
        return files
    seen_ids: set[str] = set()
    expected_paths: set[Path] = set()
    seen_channel_ids: set[str] = set()
    seen_slugs: set[str] = set()
    for channel in channels:
        channel_id = str(channel.get("id", ""))
        slug = str(channel.get("slug", ""))
        if not channel_id or channel_id in seen_channel_ids:
            audit.error(youtube_catalog_path, None, f"duplicate or empty channel id {channel_id!r}")
        if not slug or slug in seen_slugs or not re.fullmatch(r"[a-z0-9-]+", slug):
            audit.error(youtube_catalog_path, None, f"duplicate or invalid channel slug {slug!r}")
        seen_channel_ids.add(channel_id)
        seen_slugs.add(slug)
        videos = channel.get("videos", [])
        seen_positions: set[int] = set()
        minimum_duration = int(channel.get("minDurationSeconds") or 0)
        for expected_position, video in enumerate(videos, start=1):
            video_id = str(video.get("id", ""))
            position = video.get("position")
            if not video_id or video_id in seen_ids:
                audit.error(youtube_catalog_path, None, f"duplicate or empty video id {video_id!r}")
            seen_ids.add(video_id)
            if video.get("channelId") != channel_id:
                audit.error(
                    youtube_catalog_path,
                    None,
                    f"video {video_id} does not belong to channel {channel_id}",
                )
            if not isinstance(position, int) or position in seen_positions:
                audit.error(youtube_catalog_path, None, f"duplicate or invalid position for {video_id}")
            seen_positions.add(position)
            if position != expected_position:
                audit.error(
                    youtube_catalog_path,
                    None,
                    f"video {video_id} position {position} != catalog order {expected_position}",
                )
            duration = int(video.get("durationSeconds") or 0)
            if minimum_duration and duration <= minimum_duration:
                audit.error(
                    youtube_catalog_path,
                    None,
                    f"video {video_id} violates the channel duration filter",
                )

            status = str(video.get("status", ""))
            data_path = video.get("dataPath")
            if status != "ready":
                if not video.get("unavailableReason"):
                    audit.error(
                        youtube_catalog_path,
                        None,
                        f"unavailable video {video_id} lacks an explanation",
                    )
                continue
            expected_prefix = f"/data/youtube/{slug}/"
            if not isinstance(data_path, str) or not data_path.startswith(expected_prefix):
                audit.error(youtube_catalog_path, None, f"video {video_id} has an invalid dataPath")
                continue
            path = PROJECT_ROOT / "public" / data_path.removeprefix("/")
            expected_paths.add(path)
            if not path.is_file():
                audit.error(youtube_catalog_path, None, f"video {video_id} data file is missing")
                continue
            if path.stem != video_id:
                audit.error(youtube_catalog_path, None, f"video {video_id} dataPath filename differs")
            document = json.loads(path.read_text(encoding="utf-8"))
            if document.get("video", {}).get("durationSeconds") != duration:
                audit.error(youtube_catalog_path, None, f"video {video_id} duration differs from its data file")
            if document.get("video", {}).get("channel") != channel.get("name"):
                audit.error(youtube_catalog_path, None, f"video {video_id} channel name differs")
            files.append(("youtube", path))

    youtube_root = PROJECT_ROOT / "public/data/youtube"
    actual_paths = set(youtube_root.glob("*/*.json")) if youtube_root.exists() else set()
    for path in sorted(actual_paths - expected_paths):
        audit.error(path, None, "YouTube lesson is not listed in the catalog")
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
    previous_french = ""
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
        duration = end - start
        words_per_second = len(visible_french) / max(0.001, duration)
        timing_review = segment.get("timingReview")
        if timing_review not in {None, "verified-fast-speech"}:
            audit.error(path, segment_index, f"unknown timing review marker {timing_review!r}")
        if (
            len(visible_french) >= 10
            and words_per_second > 6
            and timing_review != "verified-fast-speech"
        ):
            audit.warn(
                path,
                segment_index,
                f"implausible cue density: {len(visible_french)} words in "
                f"{duration:.3f}s ({words_per_second:.1f} words/s)",
            )
        overlap = adjacent_ngram_overlap(previous_french, str(segment.get("french", "")))
        if overlap >= 0.6:
            if collection == "dictation":
                # Progressive dictations intentionally play the same passage
                # once naturally and once slowly. The timing-density check
                # still catches a collapsed or squeezed second pass.
                audit.intentional_dictation_repeats += 1
            else:
                audit.warn(
                    path,
                    segment_index,
                    f"{overlap:.1%} adjacent 5-word overlap suggests duplicated source text",
                )
        previous_french = str(segment.get("french", ""))
        if re.search(
            r"\[/?(?:sonaar|sonar|simple_tooltip)|\[\d{1,2}:\d{2}(?::\d{2})?\]",
            str(segment.get("french", "")),
            re.IGNORECASE,
        ):
            audit.error(path, segment_index, "French text contains non-spoken CMS markup")
        if collection == "youtube" and re.search(
            r"\[[^\]\n]{1,100}\]", str(segment.get("french", ""))
        ):
            audit.error(path, segment_index, "French text contains a non-spoken caption cue")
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
            cue_duration = word_end - word_start
            if cue_duration < 0.04:
                audit.short_french_cues += 1
            if cue_duration > 2.0:
                audit.long_french_cues += 1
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

    if collection == "youtube":
        video = document.get("video", {})
        if str(video.get("id", "")) != path.stem:
            audit.error(path, None, "video id does not match its filename")
        duration = float(video.get("durationSeconds", 0))
        if duration <= 0:
            audit.error(path, None, "video duration is missing")
        if previous_segment_end > duration + 1.0:
            audit.error(
                path,
                None,
                f"final caption ends at {previous_segment_end:.3f}s after a {duration:.3f}s video",
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-errors", type=int, default=100)
    parser.add_argument("--max-warnings", type=int, default=100)
    parser.add_argument(
        "--strict-quality",
        action="store_true",
        help="return a failure when heuristic timing or duplication warnings remain",
    )
    args = parser.parse_args()
    audit = Audit()
    files = published_files(audit)
    for collection, path in files:
        audit_file(collection, path, audit)

    exact_rate = audit.exact_french_words / max(1, audit.french_words)
    print(
        f"Audited {audit.files} files, {audit.segments} segments, "
        f"{audit.french_words} French cues, and {audit.english_words} English cues."
    )
    print(f"Direct ASR-confirmed French cues: {exact_rate:.1%}")
    print(f"Longest consecutive English-to-French source run: {audit.max_english_source_run}")
    print(
        f"Cue-duration review: {audit.short_french_cues} under 40ms; "
        f"{audit.long_french_cues} over 2s"
    )
    print(
        "Intentional two-pass dictation repetitions: "
        f"{audit.intentional_dictation_repeats}"
    )
    if audit.errors:
        print(f"FAILED with {len(audit.errors)} issue(s):")
        for error in audit.errors[: args.max_errors]:
            print(f"- {error}")
        if len(audit.errors) > args.max_errors:
            print(f"- … {len(audit.errors) - args.max_errors} more")
        raise SystemExit(1)
    if audit.warnings:
        print(f"QUALITY REVIEW with {len(audit.warnings)} warning(s):")
        for warning in audit.warnings[: args.max_warnings]:
            print(f"- {warning}")
        if len(audit.warnings) > args.max_warnings:
            print(f"- … {len(audit.warnings) - args.max_warnings} more")
        if args.strict_quality:
            raise SystemExit(2)
    print("PASS: every published cue is complete, monotonic, in range, and text-preserving.")


if __name__ == "__main__":
    main()
