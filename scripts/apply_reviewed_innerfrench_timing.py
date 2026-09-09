#!/usr/bin/env python3
"""Reapply InnerFrench timing/content exceptions verified against source audio.

The general aligner deliberately remains conservative. These narrow blocks are
the passages where edited transcripts, quotations, songs, or overlapping
speakers defeated global ASR matching. Every change asserts a stable segment id
or source phrase and can therefore be rerun after a full library rebuild.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from faster_whisper import WhisperModel

from align_bilingual_library import write_atomic
from force_align_audio_library import align_reference, normalize
from force_align_innerfrench_audio import download_audio


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CATALOG = PROJECT_ROOT / "data" / "episode-catalog-source.json"
DEFAULT_MODEL = PROJECT_ROOT / "models" / "faster-whisper-base"


@dataclass(frozen=True)
class Block:
    segment_ids: tuple[str, ...]
    start: float
    end: float


# Ranges were verified by listening to the original episode audio. Adjacent
# dialogue segments share one block so speaker turns cannot collapse together.
REVIEWED_BLOCKS: dict[int, tuple[Block, ...]] = {
    45: (Block(("p017", "p018", "p019"), 762.71, 894.74),),
    69: (Block(("p017", "p018", "p019"), 673.78, 797.31),),
    78: (Block(("p063", "p064", "p065"), 2434.22, 2514.82),),
    101: (
        Block(("p013", "p014", "p015"), 255.96, 288.79),
        Block(("p041", "p042", "p043"), 749.23, 814.81),
    ),
    103: (
        Block(("p054", "p055", "p056", "p057"), 1105.19, 1217.04),
    ),
    105: (
        Block(("p024", "p025", "p026", "p027"), 803.84, 826.47),
        # p058 and p059 overlap slightly in the raw speaker turns. Keep both
        # inside one monotonic block so the published row boundary remains
        # coherent and every word cue stays within its owning row.
        Block(("p056", "p057", "p058", "p059"), 1047.48, 1070.13),
    ),
    109: (Block(("p119", "p120", "p121"), 3621.14, 3719.48),),
    112: (Block(("p066", "p067", "p068"), 2031.72, 2084.56),),
    117: (Block(("p081", "p082", "p083"), 1797.54, 1805.62),),
    130: (Block(("p040", "p041", "p042"), 950.93, 976.76),),
    135: (Block(("p032", "p033", "p034", "p035"), 1079.22, 1229.15),),
    160: (Block(("p014", "p015", "p016"), 111.74, 164.74),),
    173: (Block(("p019", "p020", "p021"), 674.71, 807.77),),
    187: (Block(("p085", "p086", "p087", "p088", "p089", "p090"), 1359.32, 1393.68),),
}


TEXT_FIXES: dict[int, dict[str, tuple[str, str]]] = {
    101: {
        "p014": (
            "Hugo : C’est l’école primaire.",
            "Hugo: It’s primary school.",
        ),
    },
    135: {
        "p033": (
            "– HugoC’est clair, on s’en lasse plus vite.",
            "– HugoThat’s clear; you get tired of it more quickly.",
        ),
    },
}

# These editorial lines are not present as separate utterances in the audio.
# Keeping them as timed rows creates a false highlight and duplicates nearby
# dialogue, so they are omitted from the synchronized edition.
OMITTED_SEGMENTS: dict[int, dict[str, str]] = {
    97: {"p113": "Il me semble que tu voulais parler aussi"},
    109: {"p101": "Je pensais que tout le monde faisait ça"},
}

# These short passages genuinely contain very fast speech. They were checked
# against the source audio and must not be "stretched" merely to satisfy a
# heuristic density threshold. The marker lets the audit distinguish a reviewed
# exception from a new unresolved timing problem.
REVIEWED_FAST_SEGMENTS: dict[int, tuple[str, ...]] = {
    24: ("p036",),
    74: ("p022",),
    90: ("p116",),
    92: ("p091",),
    97: ("p083",),
    101: ("p030", "p042"),
    103: ("p050",),
    117: ("p032",),
    130: ("p041",),
    134: ("p047",),
    189: ("p034",),
}


def clip_words(
    model: WhisperModel, audio_path: Path, start: float, end: float
) -> list[dict[str, Any]]:
    transcription, _ = model.transcribe(
        str(audio_path),
        language="fr",
        beam_size=5,
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
        clip_timestamps=[start, end],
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
    return words


def update_sources() -> None:
    for source_path, has_english in (
        (PROJECT_ROOT / "data" / "episodes-fr-source.json", False),
        (PROJECT_ROOT / "data" / "episodes-source.json", True),
    ):
        payload = json.loads(source_path.read_text(encoding="utf-8"))
        episodes = {int(episode["number"]): episode for episode in payload["episodes"]}

        for number, omitted in OMITTED_SEGMENTS.items():
            segments = episodes[number]["segments"]
            for marker in omitted.values():
                matches = [
                    segment for segment in segments if marker in str(segment.get("text", ""))
                ]
                if len(matches) == 1:
                    segments.remove(matches[0])
                elif matches:
                    raise RuntimeError(
                        f"{source_path.name} episode {number} has ambiguous omitted text"
                    )

        for number, fixes in TEXT_FIXES.items():
            segments = episodes[number]["segments"]
            for segment_id, (french, english) in fixes.items():
                index = int(segment_id.removeprefix("p")) - 1
                # Episode 97/109 removals do not affect these episodes.
                segment = segments[index]
                if "école primaire" not in french and "lasse plus vite" not in french:
                    raise RuntimeError("reviewed source marker is missing")
                segment["text"] = french
                if has_english:
                    segment["english"] = english
                    segment["sentencePairs"] = [{"french": french, "english": english}]
        write_atomic(source_path, payload)


def published_segment(document: dict[str, Any], segment_id: str) -> dict[str, Any]:
    matches = [
        segment for segment in document["segments"] if segment.get("id") == segment_id
    ]
    if len(matches) != 1:
        raise RuntimeError(f"expected one published segment {segment_id}; found {len(matches)}")
    return matches[0]


def apply_content_changes(number: int, document: dict[str, Any]) -> None:
    for segment_id, marker in OMITTED_SEGMENTS.get(number, {}).items():
        matches = [
            segment
            for segment in document["segments"]
            if segment.get("id") == segment_id
        ]
        if not matches:
            continue
        if len(matches) != 1:
            raise RuntimeError(f"episode {number} has ambiguous {segment_id}")
        segment = matches[0]
        if marker not in str(segment.get("french", "")):
            raise RuntimeError(f"episode {number} {segment_id} omission marker changed")
        document["segments"].remove(segment)

    for segment_id, (french, english) in TEXT_FIXES.get(number, {}).items():
        segment = published_segment(document, segment_id)
        segment["french"] = french
        segment["english"] = english
        segment["sentencePairs"] = [{"french": french, "english": english}]


def align_block(
    document: dict[str, Any],
    block: Block,
    heard: list[dict[str, Any]],
) -> None:
    segments = [published_segment(document, segment_id) for segment_id in block.segment_ids]
    labels: list[str] = []
    lengths: list[int] = []
    for segment in segments:
        segment_labels = str(segment["french"]).split()
        labels.extend(segment_labels)
        lengths.append(len(segment_labels))
    words, _ = align_reference(labels, heard, block.end, start_time=block.start)
    if len(words) != len(labels):
        raise RuntimeError(f"reviewed block {block.segment_ids} lost French word cues")

    cursor = 0
    for segment, length in zip(segments, lengths, strict=True):
        segment["words"] = words[cursor : cursor + length]
        cursor += length
    starts = [block.start] + [float(segment["words"][0]["start"]) for segment in segments[1:]]
    ends = starts[1:] + [block.end]
    for segment, start, end in zip(segments, starts, ends, strict=True):
        segment["start"] = start
        segment["end"] = end

    first_index = document["segments"].index(segments[0])
    last_index = document["segments"].index(segments[-1])
    if first_index:
        previous = document["segments"][first_index - 1]
        if float(previous["end"]) > block.start:
            previous["end"] = block.start
    if last_index + 1 < len(document["segments"]):
        following = document["segments"][last_index + 1]
        if float(following["start"]) < block.end:
            following["start"] = block.end


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument(
        "--audio-dir",
        type=Path,
        help="Use episode-N.mp3 files here instead of downloading missing audio",
    )
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help="only reapply reviewed quality markers; do not run audio alignment",
    )
    args = parser.parse_args()

    if not args.metadata_only:
        update_sources()
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))["episodes"]
    entries = {int(entry["number"]): entry for entry in catalog}
    model = None if args.metadata_only else WhisperModel(
        str(args.model), device="cpu", compute_type="int8", cpu_threads=4, num_workers=1
    )

    repaired_blocks = 0
    reviewed_episodes = (
        set(REVIEWED_BLOCKS)
        | set(TEXT_FIXES)
        | set(OMITTED_SEGMENTS)
        | set(REVIEWED_FAST_SEGMENTS)
    )
    for number in sorted(reviewed_episodes):
        published_path = PROJECT_ROOT / f"public/data/episodes/episode-{number}.json"
        document = json.loads(published_path.read_text(encoding="utf-8"))
        if not args.metadata_only:
            apply_content_changes(number, document)

        for segment_id in REVIEWED_FAST_SEGMENTS.get(number, ()):
            published_segment(document, segment_id)["timingReview"] = "verified-fast-speech"

        owned_audio = False
        audio_path = (
            args.audio_dir / f"episode-{number}.mp3" if args.audio_dir else None
        )
        if (
            not args.metadata_only
            and REVIEWED_BLOCKS.get(number)
            and (audio_path is None or not audio_path.is_file())
        ):
            audio_path = download_audio(entries[number]["audioUrl"], number)
            owned_audio = True
        try:
            for block in (() if args.metadata_only else REVIEWED_BLOCKS.get(number, ())):
                if audio_path is None or model is None:
                    raise RuntimeError(f"episode {number} source audio is unavailable")
                align_block(
                    document,
                    block,
                    clip_words(model, audio_path, block.start, block.end),
                )
                repaired_blocks += 1
        finally:
            if owned_audio and audio_path:
                audio_path.unlink(missing_ok=True)

        all_words = [
            word for segment in document["segments"] for word in segment.get("words", [])
        ]
        exact = sum(word.get("timingSource") == "audio-asr-exact" for word in all_words)
        document.setdefault("alignment", {}).update(
            {
                "frenchWordCount": len(all_words),
                "frenchExactAsrWordCount": exact,
                "frenchExactAsrMatchRate": round(exact / max(1, len(all_words)), 4),
                "reviewedTimingBlockCount": len(REVIEWED_BLOCKS.get(number, ())),
                "reviewedOmittedSegmentCount": len(OMITTED_SEGMENTS.get(number, {})),
                "reviewedFastSpeechSegmentCount": len(
                    REVIEWED_FAST_SEGMENTS.get(number, ())
                ),
            }
        )
        write_atomic(published_path, document)
        print(f"episode {number}: reviewed timing/content applied", flush=True)

    print(f"Applied {repaired_blocks} reviewed InnerFrench timing blocks")


if __name__ == "__main__":
    main()
