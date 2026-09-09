#!/usr/bin/env python3
"""Tighten dictation cues to the spoken audio instead of the surrounding pauses."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import av
import numpy as np


# These two spoken lines contain ordinary prose, so the speech recognizer can
# place every word reliably. The numbered drills below are refined from the
# waveform because speech recognizers tend to collapse French number phrases
# into a single digit token.
MEASURED_WORD_CUES: dict[str, list[tuple[float, float]]] = {
    "dictation-008-p1": [
        (1.260, 1.950),
        (1.950, 2.645),
        (3.755, 4.435),
        (4.690, 4.990),
    ],
    "dictation-008-p2": [
        (6.020, 6.680),
        (6.680, 7.000),
        (7.000, 7.460),
        (7.460, 7.840),
        (7.840, 8.460),
        (8.460, 9.280),
        (9.280, 9.540),
        (9.540, 9.880),
        (9.880, 10.060),
        (10.060, 10.240),
        (10.240, 10.820),
    ],
}


def decode_mono(path: Path, sample_rate: int = 16_000) -> np.ndarray:
    container = av.open(str(path))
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
    energy = np.convolve(samples * samples, np.ones(window) / window, mode="valid")[::hop]
    decibels = 10 * np.log10(energy + 1e-12)
    noise_floor = float(np.percentile(decibels, 45))
    threshold = max(-44.0, min(-36.0, noise_floor + 12.0))
    active = decibels > threshold

    indices = np.flatnonzero(active)
    regions: list[tuple[float, float]] = []
    if not len(indices):
        return regions, threshold

    hop_seconds = hop_ms / 1000
    start = previous = int(indices[0])
    for raw_index in indices[1:]:
        index = int(raw_index)
        if (index - previous) * hop_seconds <= 0.16:
            previous = index
            continue
        if (previous - start + 1) * hop_seconds >= 0.065:
            regions.append((start * hop_seconds, (previous + 1) * hop_seconds))
        start = previous = index
    if (previous - start + 1) * hop_seconds >= 0.065:
        regions.append((start * hop_seconds, (previous + 1) * hop_seconds))
    return regions, threshold


def content_weight(label: str) -> int:
    return max(1, len(re.sub(r"[^\wÀ-ÿ]", "", label)))


def distribute_words(
    labels: list[str], start: float, end: float, regions: list[tuple[float, float]]
) -> list[dict[str, Any]]:
    ordinal_count = 1 if labels and re.fullmatch(r"\s*\d+[.)]?\s*", labels[0]) else 0
    spoken_labels = labels[ordinal_count:]
    cues: list[dict[str, Any]] = []
    spoken_start = start

    if ordinal_count:
        ordinal_start = start
        ordinal_end = min(end, start + 0.05)
        if len(regions) >= 2 and regions[1][0] - regions[0][1] > 0.25:
            ordinal_start = max(start, regions[0][0] - 0.045)
            ordinal_end = min(end, regions[0][1] + 0.075)
            spoken_start = max(ordinal_end, regions[1][0] - 0.045)
        cues.append(
            {
                "word": labels[0],
                "start": round(ordinal_start, 3),
                "end": round(ordinal_end, 3),
            }
        )

    weights = [content_weight(label) for label in spoken_labels]
    total = max(1, sum(weights))
    elapsed = 0
    for label, weight in zip(spoken_labels, weights):
        cue_start = spoken_start + (elapsed / total) * (end - spoken_start)
        elapsed += weight
        cue_end = spoken_start + (elapsed / total) * (end - spoken_start)
        cues.append(
            {
                "word": label,
                "start": round(cue_start, 3),
                "end": round(cue_end, 3),
            }
        )
    return cues


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", required=True, type=Path)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    lesson = json.loads(args.source.read_text(encoding="utf-8"))
    samples = decode_mono(args.audio)
    regions, threshold = speech_regions(samples)

    phrase_records: list[dict[str, Any]] = []
    for segment_index, segment in enumerate(lesson["segments"]):
        for phrase_index, phrase in enumerate(segment["englishPhrases"]):
            phrase_records.append(
                {
                    "segmentIndex": segment_index,
                    "phraseIndex": phrase_index,
                    "originalStart": float(phrase["start"]),
                    "originalEnd": float(phrase["end"]),
                    "regions": [],
                }
            )

    for region_start, region_end in regions:
        midpoint = (region_start + region_end) / 2
        containing = [
            record
            for record in phrase_records
            if record["originalStart"] <= midpoint < record["originalEnd"]
        ]
        if containing:
            chosen = containing[0]
        else:
            chosen = min(
                phrase_records,
                key=lambda record: min(
                    abs(midpoint - record["originalStart"]),
                    abs(midpoint - record["originalEnd"]),
                ),
            )
        chosen["regions"].append((region_start, region_end))

    # A spoken list number can begin just before the source app changes its
    # sentence marker. Move that isolated boundary utterance to the numbered
    # phrase that follows it.
    for current, following in zip(phrase_records, phrase_records[1:]):
        assigned = current["regions"]
        if len(assigned) < 2 or not following["regions"]:
            continue
        boundary = current["originalEnd"]
        final_region = assigned[-1]
        previous_region = assigned[-2]
        final_midpoint = sum(final_region) / 2
        if (
            final_region[0] - previous_region[1] > 0.8
            and 0 <= boundary - final_midpoint <= 0.45
        ):
            following["regions"].insert(0, assigned.pop())

    refined_phrases = 0
    for record in phrase_records:
        segment = lesson["segments"][record["segmentIndex"]]
        phrase = segment["englishPhrases"][record["phraseIndex"]]
        assigned = record["regions"]
        if assigned:
            start = max(0.0, min(value[0] for value in assigned) - 0.045)
            end = min(len(samples) / 16_000, max(value[1] for value in assigned) + 0.075)
            refined_phrases += 1
        else:
            start = record["originalStart"]
            end = record["originalEnd"]
        phrase["start"] = round(start, 3)
        phrase["end"] = round(max(start + 0.06, end), 3)

    phrase_record_index = 0
    for segment in lesson["segments"]:
        original_words = segment["words"]
        rewritten_words: list[dict[str, Any]] = []
        for phrase in segment["englishPhrases"]:
            original_phrase = phrase_records[phrase_record_index]
            phrase_record_index += 1
            labels = [
                word["word"]
                for word in original_words
                if original_phrase["originalStart"] - 0.001
                <= (float(word["start"]) + float(word["end"])) / 2
                <= original_phrase["originalEnd"] + 0.001
            ]
            rewritten_words.extend(
                distribute_words(
                    labels,
                    float(phrase["start"]),
                    float(phrase["end"]),
                    original_phrase["regions"],
                )
            )
        segment["words"] = rewritten_words
        segment["start"] = segment["englishPhrases"][0]["start"]
        segment["end"] = segment["englishPhrases"][-1]["end"]

        measured = MEASURED_WORD_CUES.get(segment["id"])
        if measured and len(measured) == len(segment["words"]):
            for word, (start, end) in zip(segment["words"], measured):
                word["start"] = start
                word["end"] = end
            segment["start"] = measured[0][0]
            segment["end"] = measured[-1][1]
            if len(segment["englishPhrases"]) == 1:
                segment["englishPhrases"][0]["start"] = segment["start"]
                segment["englishPhrases"][0]["end"] = segment["end"]

    lesson["alignment"] = {
        "method": "source sentence markers refined to detected speech",
        "energyThresholdDb": round(threshold, 2),
        "refinedPhraseCount": refined_phrases,
        "totalPhraseCount": len(phrase_records),
        "measuredWordSegments": sorted(MEASURED_WORD_CUES),
    }
    args.output.write_text(
        json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Refined {refined_phrases}/{len(phrase_records)} phrases "
        f"using a {threshold:.1f} dB speech threshold"
    )


if __name__ == "__main__":
    main()
