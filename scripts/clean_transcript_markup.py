#!/usr/bin/env python3
"""Remove non-spoken CMS markup before audio and bilingual alignment."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import ctranslate2
import sentencepiece as spm

from repair_translation_anomalies import (
    DEFAULT_INPUT,
    DEFAULT_MODEL,
    PROJECT_ROOT,
    translate_pair,
    write_atomic,
)


DEFAULT_FRENCH_INPUT = PROJECT_ROOT / "data/episodes-fr-source.json"
TIMESTAMP = re.compile(r"\[\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\]")
CMS_TAG = re.compile(
    r"\[/?(?:sonaar_ts|sonaar_trs|sonar_ds|sonar_trs|simple_tooltip)"
    r"(?:\s+[^\]]*)?\]",
    re.IGNORECASE,
)


def clean_spoken_text(value: str) -> str:
    value = CMS_TAG.sub(" ", value)
    value = TIMESTAMP.sub(" ", value)
    return re.sub(r"\s{2,}", " ", value).strip()


def changed_pairs(payload: dict[str, Any]) -> list[tuple[int, int, int, dict[str, Any]]]:
    changed: list[tuple[int, int, int, dict[str, Any]]] = []
    for episode in payload.get("episodes", []):
        for segment_index, segment in enumerate(episode.get("segments", [])):
            for pair_index, pair in enumerate(segment.get("sentencePairs") or []):
                cleaned = clean_spoken_text(str(pair.get("french", "")))
                if cleaned != pair.get("french", ""):
                    pair["french"] = cleaned
                    changed.append(
                        (episode["number"], segment_index, pair_index, pair)
                    )
    return changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--french-input", type=Path, default=DEFAULT_FRENCH_INPUT)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    french_payload = json.loads(args.french_input.read_text(encoding="utf-8"))
    french_source_changes = 0
    for episode in french_payload.get("episodes", []):
        for segment in episode.get("segments", []):
            cleaned = clean_spoken_text(str(segment.get("text", "")))
            if cleaned != segment.get("text", ""):
                segment["text"] = cleaned
                french_source_changes += 1
    print(
        f"Found {french_source_changes} canonical French segments containing "
        "non-spoken CMS markup"
    )
    if args.apply and french_source_changes:
        write_atomic(args.french_input, french_payload)
        print(f"Updated {args.french_input}")

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    changed = changed_pairs(payload)
    print(f"Found {len(changed)} sentence pairs containing non-spoken CMS markup")
    if not changed:
        return

    source_tokenizer = spm.SentencePieceProcessor(
        model_file=str(args.model / "source.spm")
    )
    target_tokenizer = spm.SentencePieceProcessor(
        model_file=str(args.model / "target.spm")
    )
    translator = ctranslate2.Translator(
        str(args.model), device="cpu", compute_type="int8"
    )

    changed_segments: set[tuple[int, int]] = set()
    for episode_number, segment_index, pair_index, pair in changed:
        if pair["french"]:
            pair["english"] = translate_pair(
                pair["french"], translator, source_tokenizer, target_tokenizer
            )
        else:
            pair["english"] = ""
        changed_segments.add((episode_number, segment_index))
        print(
            f"Cleaned episode {episode_number:03d}, segment {segment_index + 1}, "
            f"pair {pair_index + 1}"
        )

    for episode in payload.get("episodes", []):
        for segment_index, segment in enumerate(episode.get("segments", [])):
            if (episode["number"], segment_index) not in changed_segments:
                continue
            pairs = [
                pair
                for pair in segment.get("sentencePairs") or []
                if pair.get("french", "").strip()
            ]
            segment["sentencePairs"] = pairs
            segment["text"] = " ".join(
                pair["french"].strip() for pair in pairs if pair.get("french", "").strip()
            )
            segment["english"] = " ".join(
                pair["english"].strip() for pair in pairs if pair.get("english", "").strip()
            )

    remaining = []
    for episode in payload.get("episodes", []):
        for segment_index, segment in enumerate(episode.get("segments", [])):
            fields = [segment.get("text", ""), segment.get("english", "")]
            for pair in segment.get("sentencePairs") or []:
                fields.extend((pair.get("french", ""), pair.get("english", "")))
            if any(CMS_TAG.search(value) or TIMESTAMP.search(value) for value in fields):
                remaining.append((episode["number"], segment_index + 1))
    if remaining:
        raise RuntimeError(f"CMS markup remains in {len(remaining)} segments: {remaining}")

    if args.apply:
        write_atomic(args.input, payload)
        print(
            f"Updated {args.input}; {len(changed_segments)} segments in "
            f"{len({episode for episode, _ in changed_segments})} episodes changed"
        )
    else:
        print("Dry run only; pass --apply to publish these repairs")


if __name__ == "__main__":
    main()
