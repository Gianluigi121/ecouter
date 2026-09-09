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


def monotonic_word_pairs(
    source_words: list[str], heard_words: list[str]
) -> list[tuple[int, int, bool]]:
    """Globally pair transcript and ASR words without greedy repeat collapse.

    ``SequenceMatcher`` can align the first copy of repeated dictation text to
    both spoken passes and strand the second copy at the end of the recording.
    This compact dynamic program scores the whole ordered sequence instead.
    A small relative-position bonus resolves otherwise-identical repeated
    passages in favour of the corresponding spoken pass.
    """
    source_count = len(source_words)
    heard_count = len(heard_words)
    if not source_count or not heard_count:
        return []

    # 0 = diagonal pair, 1 = unmatched source word, 2 = unmatched ASR word.
    moves = [bytearray(heard_count + 1) for _ in range(source_count + 1)]
    previous = [-0.8 * index for index in range(heard_count + 1)]
    for index in range(1, heard_count + 1):
        moves[0][index] = 2

    for source_index in range(1, source_count + 1):
        current = [-0.8 * source_index] + [0.0] * heard_count
        moves[source_index][0] = 1
        source_position = (source_index - 0.5) / source_count
        source = source_words[source_index - 1]
        for heard_index in range(1, heard_count + 1):
            heard = heard_words[heard_index - 1]
            exact = source == heard
            heard_position = (heard_index - 0.5) / heard_count
            position_bonus = 0.45 * (1.0 - abs(source_position - heard_position))
            diagonal = previous[heard_index - 1] + (
                4.0 + position_bonus if exact else -1.35
            )
            skip_source = previous[heard_index] - 0.8
            skip_heard = current[heard_index - 1] - 0.8
            if diagonal >= skip_source and diagonal >= skip_heard:
                current[heard_index] = diagonal
                moves[source_index][heard_index] = 0
            elif skip_source >= skip_heard:
                current[heard_index] = skip_source
                moves[source_index][heard_index] = 1
            else:
                current[heard_index] = skip_heard
                moves[source_index][heard_index] = 2
        previous = current

    pairs: list[tuple[int, int, bool]] = []
    source_index = source_count
    heard_index = heard_count
    while source_index or heard_index:
        move = moves[source_index][heard_index]
        if source_index and heard_index and move == 0:
            source_index -= 1
            heard_index -= 1
            pairs.append(
                (
                    source_index,
                    heard_index,
                    source_words[source_index] == heard_words[heard_index],
                )
            )
        elif source_index and (not heard_index or move == 1):
            source_index -= 1
        else:
            heard_index -= 1
    pairs.reverse()
    return pairs


def scalable_word_pairs(
    source_words: list[str], heard_words: list[str]
) -> list[tuple[int, int, bool]]:
    """Use global DP for lesson-sized data and bounded-memory blocks for podcasts."""
    if len(source_words) * len(heard_words) <= 4_000_000:
        return monotonic_word_pairs(source_words, heard_words)
    matcher = difflib.SequenceMatcher(
        None, source_words, heard_words, autojunk=False
    )
    pairs: list[tuple[int, int, bool]] = []
    for tag, source_start, source_end, heard_start, heard_end in matcher.get_opcodes():
        if tag == "equal":
            pairs.extend(
                (source_index, heard_index, True)
                for source_index, heard_index in zip(
                    range(source_start, source_end), range(heard_start, heard_end)
                )
            )
        elif tag == "replace":
            pairs.extend(
                (source_index, heard_index, False)
                for source_index, heard_index in zip(
                    range(source_start, source_end), range(heard_start, heard_end)
                )
            )
    return pairs


def align_reference(
    labels: list[str],
    recognized: list[dict[str, Any]],
    duration: float,
    start_time: float = 0.0,
) -> tuple[list[dict[str, Any]], float]:
    source_normalized = [normalize(label) for label in labels]
    heard_normalized = [word["normalized"] for word in recognized]
    aligned: list[dict[str, Any] | None] = [None] * len(labels)
    exact_count = 0
    for source_index, heard_index, exact in scalable_word_pairs(
        source_normalized, heard_normalized
    ):
        heard = recognized[heard_index]
        aligned[source_index] = {
            "word": labels[source_index],
            "start": heard["start"],
            "end": heard["end"],
            "timingSource": "audio-asr-exact" if exact else "audio-asr-forced",
        }
        exact_count += int(exact)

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
            else start_time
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
            "frenchAudioAlignmentAlgorithm": "hybrid monotonic matcher v2",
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
    parser.add_argument(
        "--lesson-id",
        action="append",
        default=[],
        help="Only process this catalog lesson id; repeat to select several lessons",
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()

    entries = json.loads(args.catalog.read_text(encoding="utf-8"))["lessons"]
    if args.level:
        entries = [entry for entry in entries if entry["level"] == args.level]
    if args.lesson_id:
        selected = set(args.lesson_id)
        available = {str(entry["id"]) for entry in entries}
        missing = sorted(selected - available)
        if missing:
            parser.error(f"lesson ids are absent from the catalog: {missing}")
        entries = [entry for entry in entries if str(entry["id"]) in selected]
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
