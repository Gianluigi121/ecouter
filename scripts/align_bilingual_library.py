#!/usr/bin/env python3
"""Semantically align existing English words to French transcript words.

The published translation is preserved. Marian cross-attention is evaluated
with that translation as a forced target, then each English word stores the
French source-word index that best explains it. The UI resolves those indices
against the French audio timeline, so improved French timings automatically
improve English highlighting too.
"""

from __future__ import annotations

import argparse
import json
import math
import tempfile
from pathlib import Path
from typing import Any

import ctranslate2
import sentencepiece as spm


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = PROJECT_ROOT / "models" / "opus-mt-fr-en"


def piece_word_map(pieces: list[str], word_count: int) -> list[int]:
    """Collapse SentencePiece subword tokens back to visible word positions."""
    mapping: list[int] = []
    current = -1
    for piece in pieces:
        if piece == "</s>":
            mapping.append(max(0, min(current, word_count - 1)))
            continue
        if piece.startswith("▁") or current < 0:
            current += 1
        mapping.append(max(0, min(current, word_count - 1)))
    return mapping


def monotonic_alignment(score_rows: list[list[float]]) -> list[int]:
    """Return the highest-scoring non-decreasing source index path in O(T*S)."""
    if not score_rows or not score_rows[0]:
        return []
    target_count = len(score_rows)
    source_count = len(score_rows[0])
    duplicate_penalty = 0.04 if target_count > source_count else 0.14
    skip_penalty = 0.035
    position_strength = 0.48
    backpointers: list[list[int]] = [[-1] * source_count]

    def emission(target_index: int, source_index: int) -> float:
        target_position = target_index / max(1, target_count - 1)
        source_position = source_index / max(1, source_count - 1)
        attention = max(1e-8, score_rows[target_index][source_index])
        return math.log(attention) - position_strength * abs(
            target_position - source_position
        )

    previous = [
        emission(0, source_index) - 0.025 * source_index
        for source_index in range(source_count)
    ]
    for target_index in range(1, target_count):
        current = [-math.inf] * source_count
        pointers = [-1] * source_count
        best_advance_value = -math.inf
        best_advance_index = -1
        for source_index in range(source_count):
            if source_index > 0:
                candidate_index = source_index - 1
                candidate_value = (
                    previous[candidate_index] + skip_penalty * candidate_index
                )
                if candidate_value > best_advance_value:
                    best_advance_value = candidate_value
                    best_advance_index = candidate_index

            stay = previous[source_index] - duplicate_penalty
            advance = (
                best_advance_value - skip_penalty * source_index
                if best_advance_index >= 0
                else -math.inf
            )
            if stay >= advance:
                transition = stay
                pointers[source_index] = source_index
            else:
                transition = advance
                pointers[source_index] = best_advance_index
            current[source_index] = transition + emission(target_index, source_index)
        previous = current
        backpointers.append(pointers)

    source_index = max(range(source_count), key=previous.__getitem__)
    path = [source_index]
    for target_index in range(target_count - 1, 0, -1):
        source_index = backpointers[target_index][source_index]
        path.append(source_index)
    path.reverse()
    return path


def write_atomic(path: Path, payload: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def published_files(scope: str) -> list[Path]:
    files: list[Path] = []
    if scope in {"all", "innerfrench"}:
        files.extend(sorted((PROJECT_ROOT / "public/data/episodes").glob("episode-*.json")))
    if scope in {"all", "dictation"}:
        catalog = json.loads(
            (PROJECT_ROOT / "data/dictation-catalog-source.json").read_text(
                encoding="utf-8"
            )
        )
        files.extend(
            PROJECT_ROOT / "public" / entry["dataPath"].removeprefix("/")
            for entry in catalog["lessons"]
        )
    return files


def alignment_units(
    file_index: int,
    segment_index: int,
    segment: dict[str, Any],
) -> list[dict[str, Any]]:
    """Split a paragraph into safe sentence-sized model requests.

    The visible French and English remain untouched. These units exist only to
    calculate which French word best explains each displayed English word.
    """
    pairs = segment.get("sentencePairs") or []
    pair_french = " ".join(
        str(pair.get("french", "")).strip() for pair in pairs
    ).strip()
    pair_english = " ".join(
        str(pair.get("english", "")).strip() for pair in pairs
    ).strip()
    if (
        " ".join(pair_french.split()) != " ".join(str(segment["french"]).split())
        or " ".join(pair_english.split())
        != " ".join(str(segment["english"]).split())
    ):
        # Reviewed segment translations are authoritative. Older sentence-pair
        # drafts sometimes differ and must never change what the reader sees.
        pairs = [{"french": segment["french"], "english": segment["english"]}]
    units: list[dict[str, Any]] = []
    source_offset = 0
    for pair in pairs:
        french_words = pair["french"].split()
        english_words = str(pair.get("english", "")).strip().split()
        if english_words and french_words:
            chunk_count = max(
                1,
                math.ceil(len(french_words) / 160),
                math.ceil(len(english_words) / 160),
            )
            for chunk_index in range(chunk_count):
                french_start = round(chunk_index * len(french_words) / chunk_count)
                french_end = round((chunk_index + 1) * len(french_words) / chunk_count)
                english_start = round(chunk_index * len(english_words) / chunk_count)
                english_end = round((chunk_index + 1) * len(english_words) / chunk_count)
                french_chunk = french_words[french_start:french_end]
                english_chunk = english_words[english_start:english_end]
                if not french_chunk or not english_chunk:
                    continue
                units.append(
                    {
                        "fileIndex": file_index,
                        "segmentIndex": segment_index,
                        "sourceOffset": source_offset + french_start,
                        "french": " ".join(french_chunk),
                        "english": " ".join(english_chunk),
                        "englishWords": english_chunk,
                        "sourceWordCount": len(french_chunk),
                    }
                )
        source_offset += len(french_words)
    return units


def align_chunk(
    units: list[dict[str, Any]],
    translator: ctranslate2.Translator,
    source_tokenizer: spm.SentencePieceProcessor,
    target_tokenizer: spm.SentencePieceProcessor,
) -> list[list[dict[str, Any]]]:
    """Force the published English through Marian and read its attention map."""
    source_batches = [
        source_tokenizer.encode(unit["french"], out_type=str) + ["</s>"]
        for unit in units
    ]
    target_batches = [
        target_tokenizer.encode(unit["english"], out_type=str) + ["</s>"]
        for unit in units
    ]
    results = translator.translate_batch(
        source_batches,
        target_prefix=target_batches,
        beam_size=1,
        max_decoding_length=510,
        return_attention=True,
    )
    output: list[list[dict[str, Any]]] = []

    for unit, source_pieces, forced_target, result in zip(
        units, source_batches, target_batches, results, strict=True
    ):
        target_pieces = [piece for piece in forced_target if piece != "</s>"]
        source_map = piece_word_map(source_pieces, unit["sourceWordCount"])
        english_words = unit["englishWords"]
        target_map = piece_word_map(target_pieces, len(english_words))
        attention = result.attention[0]
        phrases: list[dict[str, Any]] = []
        score_rows: list[list[float]] = []
        for target_word in range(len(english_words)):
            target_indices = [
                index for index, mapped_word in enumerate(target_map)
                if mapped_word == target_word
            ]
            if not target_indices:
                raise RuntimeError(
                    f"target tokenizer lost English word {target_word}: {unit['english']}"
                )
            scores = [0.0] * unit["sourceWordCount"]
            for target_index in target_indices:
                # The final source token is EOS, not a spoken word.
                for source_index, source_word in enumerate(source_map[:-1]):
                    scores[source_word] += float(attention[target_index][source_index])
            scale = max(1, len(target_indices))
            score_rows.append([score / scale for score in scores])

        source_path = monotonic_alignment(score_rows)
        for target_word, (published_word, best_source) in enumerate(
            zip(english_words, source_path, strict=True)
        ):
            source_index = unit["sourceOffset"] + best_source
            phrases.append(
                {
                    "phrase": published_word,
                    "start": 0,
                    "end": 0,
                    "targetWordIndex": target_word,
                    "sourceWordStart": source_index,
                    "sourceWordEnd": source_index + 1,
                }
            )
        output.append(phrases)
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scope",
        choices=("all", "innerfrench", "dictation"),
        default="all",
    )
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--batch-size", type=int, default=48)
    args = parser.parse_args()

    paths = published_files(args.scope)
    documents = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    units: list[dict[str, Any]] = []
    for file_index, document in enumerate(documents):
        for segment_index, segment in enumerate(document.get("segments", [])):
            units.extend(alignment_units(file_index, segment_index, segment))

    source_tokenizer = spm.SentencePieceProcessor(
        model_file=str(args.model / "source.spm")
    )
    target_tokenizer = spm.SentencePieceProcessor(
        model_file=str(args.model / "target.spm")
    )
    translator = ctranslate2.Translator(
        str(args.model), device="cpu", compute_type="int8"
    )
    aligned_by_segment: dict[tuple[int, int], list[dict[str, Any]]] = {}

    for offset in range(0, len(units), args.batch_size):
        chunk = units[offset : offset + args.batch_size]
        aligned = align_chunk(
            chunk, translator, source_tokenizer, target_tokenizer
        )
        for unit, phrases in zip(chunk, aligned):
            key = (unit["fileIndex"], unit["segmentIndex"])
            aligned_by_segment.setdefault(key, []).extend(phrases)
        if offset == 0 or offset + args.batch_size >= len(units) or offset % 960 == 0:
            print(f"Aligned {min(offset + len(chunk), len(units))}/{len(units)} sentence units")

    english_word_count = 0
    for file_index, (path, document) in enumerate(zip(paths, documents)):
        for segment_index, segment in enumerate(document.get("segments", [])):
            phrases = aligned_by_segment.get((file_index, segment_index), [])
            for target_word_index, phrase in enumerate(phrases):
                phrase["targetWordIndex"] = target_word_index
            segment["englishPhrases"] = phrases
            english_word_count += len(phrases)
        document.setdefault("alignment", {}).update(
            {
                "englishMapping": "monotonic Marian cross-attention to French source words",
                "englishMappingUnit": "individual English word",
                "englishMappingVersion": 2,
                "englishMappingMonotonic": True,
                "translationPreserved": True,
            }
        )
        write_atomic(path, document)

    print(
        f"Published {english_word_count} English word mappings across {len(paths)} files"
    )


if __name__ == "__main__":
    main()
