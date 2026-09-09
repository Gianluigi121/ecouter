#!/usr/bin/env python3
"""Force-align every visible French word to the lesson's real local audio."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

from faster_whisper import WhisperModel


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = PROJECT_ROOT / "data/dictation-catalog-source.json"
DEFAULT_MODEL = PROJECT_ROOT / "models/faster-whisper-base"


def normalize(value: str) -> str:
    value = value.casefold().replace("’", "'").replace("œ", "oe")
    value = "".join(
        character
        for character in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]", "", value)


def weighted_cues(
    labels: list[str], start: float, end: float, source: str
) -> list[dict[str, Any]]:
    if not labels:
        return []
    end = max(start + len(labels) * 0.035, end)
    weights = [max(1.0, len(normalize(label)) ** 0.72) for label in labels]
    total = sum(weights)
    elapsed = 0.0
    cues: list[dict[str, Any]] = []
    for label, weight in zip(labels, weights):
        cue_start = start + elapsed / total * (end - start)
        elapsed += weight
        cue_end = start + elapsed / total * (end - start)
        cues.append(
            {
                "word": label,
                "start": cue_start,
                "end": cue_end,
                "timingSource": source,
            }
        )
    return cues


def recognize(model: WhisperModel, audio_path: Path) -> tuple[list[dict[str, Any]], float]:
    transcription, info = model.transcribe(
        str(audio_path),
        language="fr",
        beam_size=3,
        word_timestamps=True,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    words: list[dict[str, Any]] = []
    for segment in transcription:
        for word in segment.words or []:
            normalized = normalize(word.word)
            if normalized:
                words.append(
                    {
                        "word": word.word.strip(),
                        "normalized": normalized,
                        "start": float(word.start),
                        "end": float(word.end),
                    }
                )
    return words, float(info.duration)


def align_reference(
    labels: list[str], recognized: list[dict[str, Any]], duration: float
) -> tuple[list[dict[str, Any]], float]:
    source_normalized = [normalize(label) for label in labels]
    heard_normalized = [word["normalized"] for word in recognized]
    matcher = difflib.SequenceMatcher(
        None, source_normalized, heard_normalized, autojunk=False
    )
    aligned: list[dict[str, Any] | None] = [None] * len(labels)
    exact_count = 0

    for tag, source_start, source_end, heard_start, heard_end in matcher.get_opcodes():
        if tag == "equal":
            exact_count += source_end - source_start
            for source_index, heard_index in zip(
                range(source_start, source_end), range(heard_start, heard_end)
            ):
                heard = recognized[heard_index]
                aligned[source_index] = {
                    "word": labels[source_index],
                    "start": heard["start"],
                    "end": heard["end"],
                    "timingSource": "audio-asr-exact",
                }
            continue

        if source_start == source_end or heard_start == heard_end:
            continue
        replacement = weighted_cues(
            labels[source_start:source_end],
            float(recognized[heard_start]["start"]),
            float(recognized[heard_end - 1]["end"]),
            "audio-asr-forced",
        )
        aligned[source_start:source_end] = replacement

    cursor = 0
    while cursor < len(aligned):
        if aligned[cursor] is not None:
            cursor += 1
            continue
        first = cursor
        while cursor < len(aligned) and aligned[cursor] is None:
            cursor += 1
        previous_end = (
            float(aligned[first - 1]["end"])
            if first and aligned[first - 1] is not None
            else 0.0
        )
        next_start = (
            float(aligned[cursor]["start"])
            if cursor < len(aligned) and aligned[cursor] is not None
            else duration
        )
        aligned[first:cursor] = weighted_cues(
            labels[first:cursor],
            previous_end,
            max(previous_end + (cursor - first) * 0.04, next_start),
            "audio-asr-interpolated",
        )

    cues = [cue for cue in aligned if cue is not None]
    previous_end = 0.0
    for index, cue in enumerate(cues):
        start = max(previous_end, min(duration - 0.03, float(cue["start"])))
        end = max(start + 0.03, min(duration, float(cue["end"])))
        if index + 1 < len(cues):
            next_start = float(cues[index + 1]["start"])
            if next_start >= start + 0.03:
                end = min(end, next_start - 0.006)
        cue["start"] = round(start, 3)
        cue["end"] = round(max(start + 0.03, end), 3)
        previous_end = float(cue["end"])
    return cues, exact_count / max(1, len(labels))


def align_lesson(
    document: dict[str, Any], recognized: list[dict[str, Any]], duration: float
) -> float:
    labels: list[str] = []
    segment_lengths: list[int] = []
    for segment in document["segments"]:
        segment_labels = segment["french"].split()
        labels.extend(segment_labels)
        segment_lengths.append(len(segment_labels))

    cues, match_rate = align_reference(labels, recognized, duration)
    cursor = 0
    for segment, length in zip(document["segments"], segment_lengths):
        segment["words"] = cues[cursor : cursor + length]
        cursor += length

    segments = document["segments"]
    next_word_start: list[float | None] = [None] * len(segments)
    upcoming_start: float | None = None
    for index in range(len(segments) - 1, -1, -1):
        next_word_start[index] = upcoming_start
        words = segments[index]["words"]
        if words:
            upcoming_start = float(words[0]["start"])

    for index, segment in enumerate(segments):
        words = segment["words"]
        if not words:
            continue
        segment["start"] = float(words[0]["start"])
        if next_word_start[index] is not None:
            if index + 1 < len(segments) and segments[index + 1]["words"]:
                segment["end"] = next_word_start[index]
            else:
                segment["end"] = float(words[-1]["end"])
        else:
            segment["end"] = max(float(words[-1]["end"]), duration)

    for index, segment in enumerate(segments):
        if segment["words"]:
            continue
        previous_end = float(segments[index - 1]["end"]) if index else 0.0
        following_start = next_word_start[index]
        if following_start is None:
            following_start = max(previous_end + 0.001, duration)
        segment["start"] = previous_end
        segment["end"] = max(previous_end + 0.001, following_start)

    exact_words = sum(
        word["timingSource"] == "audio-asr-exact"
        for segment in document["segments"]
        for word in segment.get("words", [])
    )
    total_words = sum(len(segment.get("words", [])) for segment in document["segments"])
    document.setdefault("alignment", {}).update(
        {
            "frenchAudioMapping": "global forced transcript alignment against local audio",
            "frenchAudioModel": "faster-whisper-base",
            "frenchWordCount": total_words,
            "frenchExactAsrWordCount": exact_words,
            "frenchExactAsrMatchRate": round(match_rate, 4),
            "segmentTimelineMonotonic": True,
        }
    )
    return match_rate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--level", choices=("beginner", "advanced"))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()

    entries = json.loads(args.catalog.read_text(encoding="utf-8"))["lessons"]
    if args.level:
        entries = [entry for entry in entries if entry["level"] == args.level]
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
    for entry in entries:
        data_path = PROJECT_ROOT / "public" / entry["dataPath"].removeprefix("/")
        audio_path = PROJECT_ROOT / "public" / entry["audio"].removeprefix("/")
        document = json.loads(data_path.read_text(encoding="utf-8"))
        if document.get("alignment", {}).get("frenchAudioMapping") and not args.force:
            continue
        recognized, duration = recognize(model, audio_path)
        match_rate = align_lesson(document, recognized, duration)
        data_path.write_text(
            json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        completed += 1
        elapsed = time.monotonic() - started
        print(
            f"{completed:03d}/{len(entries)} {entry['level']} {entry['number']:03d}: "
            f"{match_rate:.1%} exact, {elapsed / completed:.1f}s/lesson",
            flush=True,
        )


if __name__ == "__main__":
    main()
