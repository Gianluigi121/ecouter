#!/usr/bin/env python3
"""Make generated dictation timelines monotonic after audio alignment."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CATALOG = PROJECT_ROOT / "data" / "dictation-catalog-source.json"
MIN_WORD_DURATION = 0.025
MIN_PHRASE_DURATION = 0.06
GAP = 0.006


def weighted_words(
    words: list[dict[str, Any]], start: float, end: float
) -> None:
    weights = [max(1, len(str(word["word"]).strip())) for word in words]
    total = sum(weights) or 1
    elapsed = 0
    for word, weight in zip(words, weights):
        word["start"] = start + (elapsed / total) * (end - start)
        elapsed += weight
        word["end"] = start + (elapsed / total) * (end - start)


def repair_word_group(
    words: list[dict[str, Any]], phrase_start: float, phrase_end: float
) -> int:
    if not words:
        return 0
    repairs = 0
    starts = [float(word["start"]) for word in words]
    ends = [float(word["end"]) for word in words]
    impossible = (
        phrase_end - phrase_start < len(words) * MIN_WORD_DURATION
        or any(right < left for left, right in zip(starts, starts[1:]))
        or starts[0] >= phrase_end
        or ends[-1] <= phrase_start
    )
    if impossible:
        weighted_words(words, phrase_start, phrase_end)
        return len(words)

    for word in words:
        word["start"] = max(phrase_start, min(float(word["start"]), phrase_end))
        word["end"] = max(phrase_start, min(float(word["end"]), phrase_end))

    for left, right in zip(words, words[1:]):
        if float(left["end"]) <= float(right["start"]):
            continue
        lower = float(left["start"]) + MIN_WORD_DURATION
        upper = float(right["end"]) - MIN_WORD_DURATION
        if lower > upper:
            weighted_words(words, phrase_start, phrase_end)
            return len(words)
        boundary = max(
            lower,
            min(upper, (float(left["end"]) + float(right["start"])) / 2),
        )
        left["end"] = boundary - GAP / 2
        right["start"] = boundary + GAP / 2
        repairs += 1

    if any(
        float(word["end"]) <= float(word["start"])
        for word in words
    ):
        weighted_words(words, phrase_start, phrase_end)
        return len(words)
    return repairs


def normalize_lesson(lesson: dict[str, Any]) -> tuple[int, int, int]:
    phrase_repairs = 0
    word_repairs = 0
    estimated_words = 0
    for segment in lesson.get("segments", []):
        phrases = segment.get("englishPhrases", [])
        for left, right in zip(phrases, phrases[1:]):
            if float(left["end"]) <= float(right["start"]):
                continue
            source_boundary = (
                float(left.get("sourceEnd", left["end"]))
                + float(right.get("sourceStart", right["start"]))
            ) / 2
            lower = float(left["start"]) + MIN_PHRASE_DURATION
            upper = float(right["end"]) - MIN_PHRASE_DURATION
            if lower > upper:
                source_boundary = (float(left["start"]) + float(right["end"])) / 2
                lower = float(left["start"]) + 0.02
                upper = float(right["end"]) - 0.02
            boundary = max(lower, min(upper, source_boundary))
            left["end"] = boundary - GAP
            right["start"] = boundary + GAP
            phrase_repairs += 1

        invalid_phrase_order = any(
            float(phrase["end"]) <= float(phrase["start"])
            for phrase in phrases
        ) or any(
            float(left["end"]) > float(right["start"])
            for left, right in zip(phrases, phrases[1:])
        )
        if invalid_phrase_order:
            # A false ASR match can place two short repeated drills on top of
            # one another. Their source intervals remain useful as ordered
            # anchors, so restore just this affected segment before repairing
            # its individual word cues below.
            for phrase in phrases:
                phrase["start"] = float(phrase.get("sourceStart", phrase["start"]))
                phrase["end"] = float(phrase.get("sourceEnd", phrase["end"]))
            for left, right in zip(phrases, phrases[1:]):
                if float(left["end"]) > float(right["start"]):
                    boundary = (
                        float(left["end"]) + float(right["start"])
                    ) / 2
                    left["end"] = boundary - GAP
                    right["start"] = boundary + GAP
            for word in segment.get("words", []):
                word["timingSource"] = "audio-waveform-estimated"
            phrase_repairs += len(phrases)

        words = segment.get("words", [])
        for phrase_index, phrase in enumerate(phrases):
            group = [
                word for word in words if word.get("phraseIndex") == phrase_index
            ]
            word_repairs += repair_word_group(
                group, float(phrase["start"]), float(phrase["end"])
            )
            for word in group:
                if word.get("timingSource") == "interpolated":
                    word["timingSource"] = "audio-waveform-estimated"
                    estimated_words += 1

        if phrases:
            segment["start"] = min(float(phrase["start"]) for phrase in phrases)
            segment["end"] = max(float(phrase["end"]) for phrase in phrases)
    lesson.setdefault("alignment", {}).update(
        {
            "timelineNormalized": True,
            "phraseOrderRepairs": phrase_repairs,
            "wordBoundaryRepairs": word_repairs,
            "waveformEstimatedWordCount": estimated_words,
        }
    )
    return phrase_repairs, word_repairs, estimated_words


def main() -> None:
    entries = json.loads(CATALOG.read_text(encoding="utf-8"))["lessons"]
    totals = [0, 0, 0]
    for entry in entries:
        path = PROJECT_ROOT / "public" / entry["dataPath"].removeprefix("/")
        lesson = json.loads(path.read_text(encoding="utf-8"))
        result = normalize_lesson(lesson)
        totals = [left + right for left, right in zip(totals, result)]
        path.write_text(
            json.dumps(lesson, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
    print(
        f"Normalized {len(entries)} lessons: {totals[0]} phrase boundaries, "
        f"{totals[1]} word boundaries, {totals[2]} waveform-estimated words"
    )


if __name__ == "__main__":
    main()
