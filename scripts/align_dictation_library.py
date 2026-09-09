#!/usr/bin/env python3
"""Re-measure every dictation cue against its real audio waveform.

The source app's timestamps are treated as search windows, not ground truth.
Sentence starts and ends are tightened to detected speech, and the same
corrected interval is applied to the matching English phrase.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import av
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = PROJECT_ROOT / "data" / "dictation-catalog-source.json"


def decode_mono(path: Path, sample_rate: int = 16_000) -> np.ndarray:
    container = av.open(str(path), metadata_errors="ignore")
    resampler = av.audio.resampler.AudioResampler(
        format="fltp", layout="mono", rate=sample_rate
    )
    chunks: list[np.ndarray] = []
    for frame in container.decode(audio=0):
        for converted in resampler.resample(frame):
            chunks.append(converted.to_ndarray().reshape(-1))
    for converted in resampler.resample(None) or []:
        chunks.append(converted.to_ndarray().reshape(-1))
    return np.concatenate(chunks).astype(np.float64)


def speech_regions(
    samples: np.ndarray,
    sample_rate: int = 16_000,
    window_ms: int = 20,
    hop_ms: int = 5,
) -> tuple[list[tuple[float, float]], float]:
    window = sample_rate * window_ms // 1000
    hop = sample_rate * hop_ms // 1000
    energy = np.convolve(
        samples * samples, np.ones(window) / window, mode="valid"
    )[::hop]
    decibels = 10 * np.log10(energy + 1e-12)
    noise_floor = float(np.percentile(decibels, 42))
    speech_peak = float(np.percentile(decibels, 92))
    threshold = min(speech_peak - 8.0, max(-47.0, min(-34.0, noise_floor + 11.5)))
    active = decibels > threshold

    indices = np.flatnonzero(active)
    if not len(indices):
        return [], threshold

    regions: list[tuple[float, float]] = []
    hop_seconds = hop_ms / 1000
    start = previous = int(indices[0])
    for raw_index in indices[1:]:
        index = int(raw_index)
        if (index - previous) * hop_seconds <= 0.14:
            previous = index
            continue
        if (previous - start + 1) * hop_seconds >= 0.055:
            regions.append((start * hop_seconds, (previous + 1) * hop_seconds))
        start = previous = index
    if (previous - start + 1) * hop_seconds >= 0.055:
        regions.append((start * hop_seconds, (previous + 1) * hop_seconds))
    return regions, threshold


def closest_region(
    anchor: float,
    regions: list[tuple[float, float]],
    before: float = 0.85,
    after: float = 0.85,
) -> tuple[float, float] | None:
    candidates = [
        region
        for region in regions
        if region[1] >= anchor - before and region[0] <= anchor + after
    ]
    if not candidates:
        return None

    def distance(region: tuple[float, float]) -> float:
        if region[0] <= anchor <= region[1]:
            return 0.0
        return min(abs(anchor - region[0]), abs(anchor - region[1]))

    return min(candidates, key=distance)


def phrase_words(
    words: list[dict[str, Any]], start: float, end: float
) -> list[dict[str, Any]]:
    in_window = [
        word for word in words if start - 0.18 <= float(word["start"]) < end - 0.005
    ]
    if in_window:
        return in_window
    return sorted(
        words,
        key=lambda word: abs(float(word["start"]) - start),
    )[:1]


def align_lesson(lesson: dict[str, Any], audio_path: Path) -> dict[str, Any]:
    samples = decode_mono(audio_path)
    duration = len(samples) / 16_000
    regions, threshold = speech_regions(samples)
    shifts: list[float] = []
    aligned_phrases = 0

    for segment in lesson["segments"]:
        words = segment.get("words", [])
        phrase_word_groups: list[list[dict[str, Any]]] = []
        for phrase_index, phrase in enumerate(segment.get("englishPhrases", [])):
            original_start = float(phrase["start"])
            original_end = float(phrase["end"])
            matching_words = [
                word for word in words if word.get("phraseIndex") == phrase_index
            ]
            if not matching_words:
                matching_words = phrase_words(words, original_start, original_end)
            phrase_word_groups.append(matching_words)
            if not matching_words:
                continue

            matching_words.sort(key=lambda word: float(word["start"]))
            first_source = float(matching_words[0]["start"])
            last_source = float(matching_words[-1]["start"])
            has_source_anchors = any(
                word.get("timingSource") == "source-word" for word in matching_words
            )
            first_region = closest_region(
                first_source if has_source_anchors else original_start, regions
            )
            last_region = closest_region(last_source, regions) if has_source_anchors else None

            corrected_start = first_source if has_source_anchors else original_start
            if first_region is not None:
                # A source word can sit slightly inside the detected region, so
                # only snap to its onset when it is locally plausible.
                start_anchor = first_source if has_source_anchors else original_start
                if abs(start_anchor - first_region[0]) <= 0.72:
                    corrected_start = max(0.0, first_region[0] - 0.025)

            shift = corrected_start - first_source
            shifts.append(shift)
            for word in matching_words:
                word["start"] = max(0.0, float(word["start"]) + shift)

            if has_source_anchors:
                corrected_end = max(
                    corrected_start + 0.1,
                    float(matching_words[-1]["start"]) + 0.22,
                )
                if last_region is not None and last_region[1] >= last_source - 0.12:
                    corrected_end = max(
                        corrected_end, min(duration, last_region[1] + 0.06)
                    )
            else:
                character_count = sum(
                    len(str(word["word"]).strip()) for word in matching_words
                )
                expected_duration = max(0.65, character_count / 11 + 0.3)
                region_end = first_region[1] + 0.06 if first_region else corrected_start
                corrected_end = min(
                    max(original_end, corrected_start + 0.1),
                    max(
                        corrected_start + expected_duration,
                        min(region_end, corrected_start + expected_duration * 1.45),
                    ),
                )
            corrected_end = min(duration, corrected_end)

            for index, word in enumerate(matching_words):
                start = float(word["start"])
                if index + 1 < len(matching_words):
                    next_start = float(matching_words[index + 1]["start"])
                    natural = max(0.22, min(1.35, len(str(word["word"]).strip()) / 11))
                    word["end"] = max(start + 0.06, min(next_start - 0.012, start + natural))
                else:
                    word["end"] = max(start + 0.06, corrected_end)

            phrase["start"] = round(corrected_start, 3)
            phrase["end"] = round(corrected_end, 3)
            aligned_phrases += 1

        phrases = segment.get("englishPhrases", [])
        for phrase_index, (phrase, following) in enumerate(zip(phrases, phrases[1:])):
            following_start = float(following["start"])
            if float(phrase["end"]) > following_start:
                phrase["end"] = round(
                    max(float(phrase["start"]) + 0.06, following_start - 0.012),
                    3,
                )
                matching_words = phrase_word_groups[phrase_index]
                if matching_words:
                    matching_words[-1]["end"] = min(
                        float(matching_words[-1]["end"]), float(phrase["end"])
                    )

        for phrase, matching_words in zip(phrases, phrase_word_groups):
            if not matching_words:
                continue
            phrase_start = float(phrase["start"])
            phrase_end = float(phrase["end"])
            starts = [float(word["start"]) for word in matching_words]
            invalid = (
                any(right < left - 0.005 for left, right in zip(starts, starts[1:]))
                or starts[0] < phrase_start - 0.03
                or starts[-1] > phrase_end - 0.04
                or any(float(word["end"]) < float(word["start"]) for word in matching_words)
            )
            if invalid:
                weights = [
                    max(1, len(str(word["word"]).strip()))
                    for word in matching_words
                ]
                total_weight = sum(weights)
                elapsed = 0
                for word, weight in zip(matching_words, weights):
                    word["start"] = phrase_start + (
                        elapsed / total_weight
                    ) * (phrase_end - phrase_start)
                    elapsed += weight
                    word["end"] = phrase_start + (
                        elapsed / total_weight
                    ) * (phrase_end - phrase_start)
            else:
                for word_index, word in enumerate(matching_words):
                    word_start = float(word["start"])
                    boundary = (
                        float(matching_words[word_index + 1]["start"]) - 0.012
                        if word_index + 1 < len(matching_words)
                        else phrase_end
                    )
                    word["end"] = max(
                        word_start + 0.04,
                        min(float(word["end"]), boundary, phrase_end),
                    )
        if phrases:
            segment["start"] = min(float(phrase["start"]) for phrase in phrases)
            segment["end"] = max(float(phrase["end"]) for phrase in phrases)

    lesson["segments"].sort(key=lambda segment: float(segment["start"]))

    lesson["alignment"] = {
        "method": "source anchors re-measured against the local audio waveform",
        "timestampSource": "audio energy with source word anchors",
        "energyThresholdDb": round(threshold, 2),
        "alignedPhraseCount": aligned_phrases,
        "speechRegionCount": len(regions),
        "meanStartCorrectionMs": round(1000 * float(np.mean(shifts)), 1)
        if shifts
        else 0,
        "meanAbsoluteStartCorrectionMs": round(
            1000 * float(np.mean(np.abs(shifts))), 1
        )
        if shifts
        else 0,
        "maxAbsoluteStartCorrectionMs": round(
            1000 * max((abs(shift) for shift in shifts), default=0), 1
        ),
    }
    return lesson


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--level", choices=("beginner", "advanced"))
    args = parser.parse_args()

    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))["lessons"]
    if args.level:
        catalog = [entry for entry in catalog if entry["level"] == args.level]
    if args.limit:
        catalog = catalog[: args.limit]

    for index, entry in enumerate(catalog, start=1):
        data_path = PROJECT_ROOT / "public" / entry["dataPath"].removeprefix("/")
        audio_path = PROJECT_ROOT / "public" / entry["audio"].removeprefix("/")
        lesson = json.loads(data_path.read_text(encoding="utf-8"))
        aligned = align_lesson(lesson, audio_path)
        data_path.write_text(
            json.dumps(aligned, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        metrics = aligned["alignment"]
        print(
            f"{index:03d}/{len(catalog)} {entry['level']} {entry['number']:03d}: "
            f"{metrics['alignedPhraseCount']} phrases, "
            f"{metrics['meanAbsoluteStartCorrectionMs']:.0f} ms mean correction"
        )


if __name__ == "__main__":
    main()
