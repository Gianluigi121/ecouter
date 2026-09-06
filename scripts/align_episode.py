#!/usr/bin/env python3
"""Create word-level cues by matching a source transcript to the real audio."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import unicodedata
from pathlib import Path

from faster_whisper import WhisperModel


def normalize(value: str) -> str:
    value = value.casefold().replace("’", "'")
    value = "".join(
        character
        for character in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]", "", value)


def distribute(tokens: list[str], start: float, end: float) -> list[dict]:
    weights = [max(1.0, len(normalize(token))) for token in tokens]
    total = sum(weights) or 1.0
    cursor = 0.0
    cues = []
    for token, weight in zip(tokens, weights):
        cue_start = start + (cursor / total) * (end - start)
        cursor += weight
        cue_end = start + (cursor / total) * (end - start)
        cues.append({"word": token, "start": round(cue_start, 3), "end": round(cue_end, 3)})
    return cues


def align_words(
    source_words: list[str],
    heard_words: list[dict],
    minimum_start: float,
    maximum_end: float,
) -> tuple[list[dict], float]:
    source_normalized = [normalize(word) for word in source_words]
    heard_normalized = [normalize(word["word"]) for word in heard_words]
    matcher = difflib.SequenceMatcher(None, source_normalized, heard_normalized, autojunk=False)
    aligned: list[dict | None] = [None] * len(source_words)
    matched = 0

    for tag, source_start, source_end, heard_start, heard_end in matcher.get_opcodes():
        source_slice = source_words[source_start:source_end]
        if tag == "equal":
            matched += source_end - source_start
            for offset, token in enumerate(source_slice):
                heard = heard_words[heard_start + offset]
                aligned[source_start + offset] = {
                    "word": token,
                    "start": round(float(heard["start"]), 3),
                    "end": round(float(heard["end"]), 3),
                }
            continue

        if not source_slice:
            continue

        if heard_start < heard_end:
            cue_start = float(heard_words[heard_start]["start"])
            cue_end = float(heard_words[heard_end - 1]["end"])
        else:
            cue_start = (
                float(heard_words[heard_start - 1]["end"])
                if heard_start
                else minimum_start
            )
            cue_end = (
                float(heard_words[heard_start]["start"])
                if heard_start < len(heard_words)
                else cue_start + max(0.12, len(source_slice) * 0.3)
            )

        for offset, cue in enumerate(distribute(source_slice, cue_start, cue_end)):
            aligned[source_start + offset] = cue

    fallback_start = minimum_start
    for index, cue in enumerate(aligned):
        if cue is None:
            next_start = next(
                (float(item["start"]) for item in aligned[index + 1 :] if item is not None),
                fallback_start + 0.35,
            )
            cue = {"word": source_words[index], "start": fallback_start, "end": next_start}
            aligned[index] = cue
        cue["start"] = round(
            min(maximum_end - 0.04, max(fallback_start, float(cue["start"]))), 3
        )
        cue["end"] = round(
            min(maximum_end, max(float(cue["start"]) + 0.04, float(cue["end"]))), 3
        )
        fallback_start = float(cue["end"])

    return [cue for cue in aligned if cue is not None], matched / max(1, len(source_words))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--model", default="small")
    parser.add_argument("--cache", default=".cache/huggingface")
    args = parser.parse_args()

    source = json.loads(Path(args.source).read_text(encoding="utf-8"))
    clip_end = max(float(segment["end"]) for segment in source["segments"])
    model = WhisperModel(args.model, device="cpu", compute_type="int8", download_root=args.cache)
    transcription, info = model.transcribe(
        args.audio,
        language="fr",
        beam_size=5,
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=True,
        clip_timestamps=[0, clip_end],
    )

    heard_words = []
    for segment in transcription:
        for word in segment.words or []:
            heard_words.append(
                {"word": word.word.strip(), "start": float(word.start), "end": float(word.end)}
            )

    output_segments = []
    total_words = 0
    weighted_match = 0.0
    for segment in source["segments"]:
        source_words = segment["french"].split()
        segment_start = float(segment["start"])
        segment_end = float(segment["end"])
        heard_slice = [
            word
            for word in heard_words
            if float(word["end"]) >= segment_start - 0.6
            and float(word["start"]) <= segment_end + 0.6
        ]
        cues, segment_match = align_words(
            source_words,
            heard_slice,
            segment_start,
            segment_end,
        )
        total_words += len(source_words)
        weighted_match += segment_match * len(source_words)
        output_segments.append(
            {
                "id": segment["id"],
                "start": segment_start,
                "end": segment_end,
                "matchRate": round(segment_match, 4),
                "words": cues,
            }
        )

    match_rate = weighted_match / max(1, total_words)

    output = {
        "episode": source["episode"],
        "language": info.language,
        "matchRate": round(match_rate, 4),
        "segments": output_segments,
    }
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Aligned {total_words} words; exact ASR match rate {match_rate:.1%}")


if __name__ == "__main__":
    main()
