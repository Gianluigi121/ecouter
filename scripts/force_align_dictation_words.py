#!/usr/bin/env python3
"""Anchor missing dictation word timings with local speech recognition."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from faster_whisper import WhisperModel


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = PROJECT_ROOT / "data" / "dictation-catalog-source.json"
DEFAULT_MODEL = PROJECT_ROOT / "models" / "faster-whisper-base"


def normalize_parts(value: str) -> list[str]:
    normalized = (
        unicodedata.normalize("NFKD", value.lower().replace("œ", "oe"))
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    return re.findall(r"[a-z0-9]+", normalized)


SMALL_NUMBERS = {
    "zero": 0,
    "un": 1,
    "une": 1,
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "sept": 7,
    "huit": 8,
    "neuf": 9,
    "dix": 10,
    "onze": 11,
    "douze": 12,
    "treize": 13,
    "quatorze": 14,
    "quinze": 15,
    "seize": 16,
}
TENS = {
    "vingt": 20,
    "trente": 30,
    "quarante": 40,
    "cinquante": 50,
    "soixante": 60,
}
NUMBER_FILLERS = {"et"}
NUMBER_UNITS = {
    "heure": "heure",
    "heures": "heure",
    "an": "an",
    "ans": "an",
    "million": "million",
    "millions": "million",
    "milliard": "milliard",
    "milliards": "milliard",
}


def parse_under_hundred(tokens: list[str]) -> int | None:
    tokens = [token for token in tokens if token not in NUMBER_FILLERS]
    if not tokens:
        return 0
    if len(tokens) == 1 and tokens[0].isdigit():
        return int(tokens[0])
    if tokens[:2] == ["quatre", "vingt"]:
        tail = parse_under_hundred(tokens[2:])
        return None if tail is None else 80 + tail
    if tokens[0] in TENS:
        tail = parse_under_hundred(tokens[1:])
        return None if tail is None else TENS[tokens[0]] + tail
    if all(token in SMALL_NUMBERS for token in tokens):
        return sum(SMALL_NUMBERS[token] for token in tokens)
    return None


def parse_under_thousand(tokens: list[str]) -> int | None:
    if not tokens:
        return 0
    cent_index = next(
        (index for index, token in enumerate(tokens) if token in {"cent", "cents"}),
        None,
    )
    if cent_index is None:
        return parse_under_hundred(tokens)
    prefix = parse_under_hundred(tokens[:cent_index])
    suffix = parse_under_hundred(tokens[cent_index + 1 :])
    if prefix is None or suffix is None:
        return None
    return (prefix or 1) * 100 + suffix


def parse_french_number(tokens: list[str]) -> int | None:
    clean = [
        NUMBER_UNITS.get(token, token)
        for token in tokens
        if token not in {"de", "d", "l"}
    ]
    if not clean:
        return None
    total = 0
    group: list[str] = []
    for token in clean:
        if token not in {"milliard", "million", "mille"}:
            group.append(token)
            continue
        value = parse_under_thousand(group)
        if value is None:
            return None
        scale = {"milliard": 1_000_000_000, "million": 1_000_000, "mille": 1_000}[token]
        total += (value or 1) * scale
        group = []
    tail = parse_under_thousand(group)
    return None if tail is None else total + tail


def reference_number(words: list[dict[str, Any]]) -> tuple[int | None, str | None]:
    parts = normalize_parts("".join(str(word["word"]) for word in words))
    explicit = [int(part) for part in parts if part.isdigit()]
    spoken_number_parts = [
        part for part in parts if NUMBER_UNITS.get(part) not in {"heure", "an"}
    ]
    value = explicit[-1] if explicit else parse_french_number(spoken_number_parts)
    unit = next((NUMBER_UNITS[part] for part in parts if part in NUMBER_UNITS), None)
    return value, unit


def matching_number_span(
    reference_words: list[dict[str, Any]],
    recognized_words: list[dict[str, Any]],
    window_start: float,
    window_end: float,
    source_start: float,
) -> tuple[float, float] | None:
    expected, required_unit = reference_number(reference_words)
    if expected is None:
        return None
    candidates = [
        word
        for word in recognized_words
        if word["end"] >= window_start and word["start"] <= window_end
    ]
    matches: list[tuple[float, float, float]] = []
    for left in range(len(candidates)):
        parts: list[str] = []
        for right in range(left, min(len(candidates), left + 8)):
            parts.extend(candidates[right]["parts"])
            normalized = [NUMBER_UNITS.get(part, part) for part in parts]
            if required_unit and required_unit not in normalized:
                continue
            value = parse_french_number(
                [part for part in normalized if part not in {"heure", "an"}]
            )
            if value != expected:
                continue
            start = float(candidates[left]["start"])
            end = float(candidates[right]["end"])
            score = abs(start - source_start) + 0.04 * (right - left)
            matches.append((score, start, end))
    if not matches:
        return None
    _, start, end = min(matches)
    return start, end


def distribute_across_span(
    words: list[dict[str, Any]], start: float, end: float
) -> None:
    weights = [
        max(1, sum(map(len, normalize_parts(str(word["word"]))))) for word in words
    ]
    total = sum(weights) or 1
    elapsed = 0
    for index, word in enumerate(words):
        word["start"] = start + (elapsed / total) * (end - start)
        elapsed += weights[index]
        word["end"] = start + (elapsed / total) * (end - start)
        word["timingSource"] = "audio-asr"


def transcript_words(model: WhisperModel, audio_path: Path) -> list[dict[str, Any]]:
    segments, _ = model.transcribe(
        str(audio_path),
        language="fr",
        beam_size=3,
        word_timestamps=True,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    words: list[dict[str, Any]] = []
    for segment in segments:
        for word in segment.words or []:
            parts = normalize_parts(word.word)
            if not parts:
                continue
            words.append(
                {
                    "parts": parts,
                    "start": float(word.start),
                    "end": float(word.end),
                }
            )
    return words


def matching_anchors(
    reference_words: list[dict[str, Any]],
    recognized_words: list[dict[str, Any]],
    window_start: float,
    window_end: float,
) -> dict[int, tuple[float, float]]:
    candidates = [
        word
        for word in recognized_words
        if word["end"] >= window_start and word["start"] <= window_end
    ]
    reference_parts: list[str] = []
    reference_indices: list[int] = []
    for word_index, word in enumerate(reference_words):
        for part in normalize_parts(str(word["word"])):
            reference_parts.append(part)
            reference_indices.append(word_index)

    recognized_parts: list[str] = []
    recognized_indices: list[int] = []
    for word_index, word in enumerate(candidates):
        for part in word["parts"]:
            recognized_parts.append(part)
            recognized_indices.append(word_index)

    matcher = difflib.SequenceMatcher(
        None, reference_parts, recognized_parts, autojunk=False
    )
    anchors: dict[int, tuple[float, float]] = {}
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            reference_index = reference_indices[block.a + offset]
            recognized_index = recognized_indices[block.b + offset]
            recognized = candidates[recognized_index]
            previous = anchors.get(reference_index)
            if previous:
                anchors[reference_index] = (
                    min(previous[0], recognized["start"]),
                    max(previous[1], recognized["end"]),
                )
            else:
                anchors[reference_index] = (
                    recognized["start"],
                    recognized["end"],
                )

    required = 1 if len(reference_words) <= 2 else 2
    coverage = len(anchors) / max(1, len(reference_words))
    if len(anchors) < required or coverage < 0.28:
        return {}
    return anchors


def distribute_between_anchors(
    words: list[dict[str, Any]],
    anchors: dict[int, tuple[float, float]],
    fallback_start: float,
    fallback_end: float,
) -> None:
    if not anchors:
        return

    weights = [
        max(1, sum(map(len, normalize_parts(str(word["word"]))))) for word in words
    ]
    matched = sorted(anchors)
    for index in matched:
        words[index]["start"], words[index]["end"] = anchors[index]

    first = matched[0]
    if first:
        available_start = max(
            0.0,
            min(
                anchors[first][0] - 0.05,
                max(
                    fallback_start,
                    anchors[first][0] - sum(weights[:first]) * 0.16,
                ),
            ),
        )
        total = sum(weights[:first]) or 1
        elapsed = 0
        for index in range(first):
            words[index]["start"] = available_start + (
                elapsed / total
            ) * (anchors[first][0] - available_start)
            elapsed += weights[index]
            words[index]["end"] = available_start + (
                elapsed / total
            ) * (anchors[first][0] - available_start)

    for left, right in zip(matched, matched[1:]):
        if right == left + 1:
            continue
        span_start = anchors[left][1]
        span_end = anchors[right][0]
        total = sum(weights[left + 1 : right]) or 1
        elapsed = 0
        for index in range(left + 1, right):
            words[index]["start"] = span_start + (
                elapsed / total
            ) * (span_end - span_start)
            elapsed += weights[index]
            words[index]["end"] = span_start + (
                elapsed / total
            ) * (span_end - span_start)

    last = matched[-1]
    if last + 1 < len(words):
        estimated_end = min(
            fallback_end,
            anchors[last][1] + sum(weights[last + 1 :]) * 0.17,
        )
        estimated_end = max(anchors[last][1] + 0.08, estimated_end)
        total = sum(weights[last + 1 :]) or 1
        elapsed = 0
        for index in range(last + 1, len(words)):
            words[index]["start"] = anchors[last][1] + (
                elapsed / total
            ) * (estimated_end - anchors[last][1])
            elapsed += weights[index]
            words[index]["end"] = anchors[last][1] + (
                elapsed / total
            ) * (estimated_end - anchors[last][1])

    for index, word in enumerate(words):
        if index + 1 < len(words):
            word["end"] = min(float(word["end"]), float(words[index + 1]["start"]) - 0.01)
        word["end"] = max(float(word["start"]) + 0.04, float(word["end"]))
        word["timingSource"] = "audio-asr"


def align_lesson(
    lesson: dict[str, Any], recognized_words: list[dict[str, Any]]
) -> tuple[int, int]:
    aligned_words = 0
    interpolated_words = 0
    for segment in lesson["segments"]:
        phrases = segment.get("englishPhrases", [])
        words = segment.get("words", [])
        groups: list[list[dict[str, Any]]] = []
        for phrase_index, phrase in enumerate(phrases):
            group = [
                word for word in words if word.get("phraseIndex") == phrase_index
            ]
            groups.append(group)
            if not group or all(
                word.get("timingSource") != "interpolated" for word in group
            ):
                continue
            interpolated_words += len(group)
            source_start = float(phrase.get("sourceStart", phrase["start"]))
            source_end = float(phrase.get("sourceEnd", phrase["end"]))
            anchors = matching_anchors(
                group,
                recognized_words,
                max(0.0, source_start - 0.8),
                source_end + 5.0,
            )
            if not anchors:
                number_span = matching_number_span(
                    group,
                    recognized_words,
                    max(0.0, source_start - 0.8),
                    source_end + 4.0,
                    source_start,
                )
                if not number_span:
                    continue
                distribute_across_span(group, *number_span)
            else:
                distribute_between_anchors(
                    group,
                    anchors,
                    max(0.0, source_start - 1.0),
                    source_end + 2.0,
                )
            aligned_words += len(group)
            phrase["start"] = round(float(group[0]["start"]), 3)
            phrase["end"] = round(float(group[-1]["end"]), 3)

        for phrase_index, (phrase, following) in enumerate(zip(phrases, phrases[1:])):
            following_start = float(following["start"])
            if float(phrase["end"]) > following_start:
                phrase["end"] = round(
                    max(float(phrase["start"]) + 0.06, following_start - 0.012),
                    3,
                )
                if groups[phrase_index]:
                    final_word = groups[phrase_index][-1]
                    final_word["end"] = max(
                        float(final_word["start"]) + 0.04,
                        min(float(final_word["end"]), float(phrase["end"])),
                    )
        if phrases:
            segment["start"] = min(float(phrase["start"]) for phrase in phrases)
            segment["end"] = max(float(phrase["end"]) for phrase in phrases)

    lesson["segments"].sort(key=lambda segment: float(segment["start"]))
    lesson.setdefault("alignment", {}).update(
        {
            "wordAlignment": "local faster-whisper anchors with forced text matching",
            "asrAlignedWordCount": aligned_words,
            "interpolatedWordCount": interpolated_words - aligned_words,
        }
    )
    return aligned_words, interpolated_words


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--level", choices=("beginner", "advanced"))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))["lessons"]
    if args.level:
        catalog = [entry for entry in catalog if entry["level"] == args.level]
    if args.limit:
        catalog = catalog[: args.limit]

    model = WhisperModel(str(args.model), device="cpu", compute_type="int8")
    completed = 0
    for entry in catalog:
        data_path = PROJECT_ROOT / "public" / entry["dataPath"].removeprefix("/")
        audio_path = PROJECT_ROOT / "public" / entry["audio"].removeprefix("/")
        lesson = json.loads(data_path.read_text(encoding="utf-8"))
        has_interpolated = any(
            word.get("timingSource") == "interpolated"
            for segment in lesson["segments"]
            for word in segment.get("words", [])
        )
        if not has_interpolated:
            continue
        if lesson.get("alignment", {}).get("asrAlignedWordCount") and not args.force:
            continue

        recognized = transcript_words(model, audio_path)
        aligned, total = align_lesson(lesson, recognized)
        data_path.write_text(
            json.dumps(lesson, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        completed += 1
        print(
            f"{completed:03d} {entry['level']} {entry['number']:03d}: "
            f"anchored {aligned}/{total} previously interpolated words"
        )


if __name__ == "__main__":
    main()
