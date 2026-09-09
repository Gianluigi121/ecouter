#!/usr/bin/env python3
"""Apply durable dictation corrections confirmed against the local audio.

The global monotonic aligner handles repeated readings generally. This file is
reserved for source-specific exceptions that were checked by listening and
would otherwise return after a fresh import.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from faster_whisper import WhisperModel

from align_bilingual_library import write_atomic
from force_align_audio_library import align_reference, recognize


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CATALOG = PROJECT_ROOT / "data" / "dictation-catalog-source.json"
DEFAULT_MODEL = PROJECT_ROOT / "models" / "faster-whisper-base"

MILLIONS_LESSON = "0dedd7fd-1232-11e7-b663-000c29ffef9b"
MILLIONS_WINDOWS = {
    # Zero-based segment index: manually verified spoken interval. Each normal
    # reading is followed by its slower dictated reading.
    2: (12.02, 25.11),
    3: (25.11, 58.67),
    4: (58.67, 78.17),
    5: (78.17, 120.69),
    6: (120.69, 135.01),
    7: (135.01, 167.62),
    8: (167.62, 184.36),
    9: (184.36, 229.056),
}

NUMBER_CORRECTION_LESSON = "8d802bde-362f-11e7-866e-000c29ffef9b"
INCORRECT_NUMBER = "4,581,287,125"
CORRECT_NUMBER = "4,591,287,125"


def catalog_entries() -> dict[str, dict[str, Any]]:
    payload = json.loads(CATALOG.read_text(encoding="utf-8"))
    return {str(entry["id"]): entry for entry in payload["lessons"]}


def data_path(entry: dict[str, Any]) -> Path:
    return PROJECT_ROOT / "public" / str(entry["dataPath"]).removeprefix("/")


def audio_path(entry: dict[str, Any]) -> Path:
    return PROJECT_ROOT / "public" / str(entry["audio"]).removeprefix("/")


def repair_repeat_windows(
    entry: dict[str, Any], model: WhisperModel
) -> None:
    path = data_path(entry)
    document = json.loads(path.read_text(encoding="utf-8"))
    recognized, duration = recognize(model, audio_path(entry))
    if abs(duration - MILLIONS_WINDOWS[9][1]) > 1.0:
        raise RuntimeError("reviewed millions lesson audio duration changed")

    document["segments"][1]["end"] = MILLIONS_WINDOWS[2][0]
    exact_count = 0
    word_count = 0
    for segment_index, (start, end) in MILLIONS_WINDOWS.items():
        segment = document["segments"][segment_index]
        heard = [
            word
            for word in recognized
            if start - 0.15 <= (float(word["start"]) + float(word["end"])) / 2 < end
        ]
        words, _ = align_reference(
            str(segment["french"]).split(), heard, end, start_time=start
        )
        segment["words"] = words
        segment["start"] = start
        segment["end"] = end

    for segment in document["segments"]:
        words = segment.get("words", [])
        word_count += len(words)
        exact_count += sum(
            word.get("timingSource") == "audio-asr-exact" for word in words
        )
    document.setdefault("alignment", {}).update(
        {
            "frenchWordCount": word_count,
            "frenchExactAsrWordCount": exact_count,
            "frenchExactAsrMatchRate": round(exact_count / max(1, word_count), 4),
            "reviewedRepeatWindowCount": len(MILLIONS_WINDOWS),
        }
    )
    write_atomic(path, document)


def replace_once(value: str, old: str, new: str) -> str:
    count = value.count(old)
    if count == 1:
        return value.replace(old, new)
    if count == 0 and new in value:
        return value
    raise RuntimeError(f"expected one reviewed value {old!r}; found {count}")


def repair_number(entry: dict[str, Any]) -> None:
    path = data_path(entry)
    document = json.loads(path.read_text(encoding="utf-8"))
    segment = document["segments"][2]
    segment["french"] = replace_once(
        str(segment["french"]), INCORRECT_NUMBER, CORRECT_NUMBER
    )
    segment["english"] = replace_once(
        str(segment["english"]), INCORRECT_NUMBER, CORRECT_NUMBER
    )
    for pair in segment.get("sentencePairs", []):
        if INCORRECT_NUMBER in str(pair["french"]) or CORRECT_NUMBER in str(pair["french"]):
            pair["french"] = replace_once(
                str(pair["french"]), INCORRECT_NUMBER, CORRECT_NUMBER
            )
        if INCORRECT_NUMBER in str(pair["english"]) or CORRECT_NUMBER in str(pair["english"]):
            pair["english"] = replace_once(
                str(pair["english"]), INCORRECT_NUMBER, CORRECT_NUMBER
            )
    matching_words = [
        word
        for word in segment.get("words", [])
        if INCORRECT_NUMBER in str(word.get("word", ""))
        or CORRECT_NUMBER in str(word.get("word", ""))
    ]
    if len(matching_words) != 1:
        raise RuntimeError("reviewed number cue is missing or ambiguous")
    matching_words[0]["word"] = str(matching_words[0]["word"]).replace(
        INCORRECT_NUMBER, CORRECT_NUMBER
    )
    for phrase in segment.get("englishPhrases", []):
        if INCORRECT_NUMBER in str(phrase.get("phrase", "")):
            phrase["phrase"] = str(phrase["phrase"]).replace(
                INCORRECT_NUMBER, CORRECT_NUMBER
            )
    document.setdefault("alignment", {})["reviewedTranscriptFixes"] = 1
    write_atomic(path, document)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    args = parser.parse_args()
    entries = catalog_entries()
    model = WhisperModel(
        str(args.model),
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        num_workers=1,
    )
    repair_repeat_windows(entries[MILLIONS_LESSON], model)
    repair_number(entries[NUMBER_CORRECTION_LESSON])
    print("Applied 8 reviewed repeat windows and 1 dictation transcript correction")


if __name__ == "__main__":
    main()
