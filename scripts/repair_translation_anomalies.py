#!/usr/bin/env python3
"""Repair clearly corrupted or degenerate English sentence translations."""

from __future__ import annotations

import argparse
import collections
import copy
import json
import re
import tempfile
from pathlib import Path
from typing import Any

import ctranslate2
import sentencepiece as spm


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data/episodes-source.json"
DEFAULT_MODEL = PROJECT_ROOT / "models/opus-mt-fr-en"
REALIGNMENT_MANIFEST = PROJECT_ROOT / "data/french-realignment-required.json"
BREAK = re.compile(r"(?<=[,;:.!?…])\s+")


def repeated_ngram(tokens: list[str], size: int = 3) -> int:
    if len(tokens) < size:
        return 0
    counts = collections.Counter(
        tuple(tokens[index : index + size])
        for index in range(len(tokens) - size + 1)
    )
    return max(counts.values(), default=0)


def suspicious(french: str, english: str) -> bool:
    french_words = french.split()
    english_words = english.split()
    if not english_words:
        return True
    ratio = len(english_words) / max(1, len(french_words))
    normalized = [re.sub(r"[^a-z0-9']", "", word.casefold()) for word in english_words]
    hyphen_loop = re.search(r"(?:[A-Za-zÀ-ÿ]{1,12}-{1,2}){8,}", english)
    return (
        "⁇" in english
        or "??" in english
        or re.search(r"[\u3400-\u9fff]", english) is not None
        or re.search(r"-{20,}", english) is not None
        or hyphen_loop is not None
        or (len(french_words) >= 10 and ratio > 2.0)
        or repeated_ngram(normalized) >= 4
    )


def substantially_missing(french: str, english: str) -> bool:
    """Flag whole translated passages that omit most of the French content."""
    french_words = french.split()
    english_words = english.split()
    ratio = len(english_words) / max(1, len(french_words))
    return (
        (len(french_words) >= 20 and ratio < 0.4)
        or (len(french_words) >= 12 and len(english_words) <= 2)
    )


def clean_english(value: str) -> str:
    # This Marian model occasionally emits 的 where its vocabulary dropped a
    # curly apostrophe. Normalize it before the translation is published.
    value = value.replace("的", "'")
    value = re.sub(r"\s+([,.;:!?])", r"\1", value)
    value = re.sub(r"([.!?])([A-Z])", r"\1 \2", value)
    value = re.sub(r"([.!?][\"”])([A-Z])", r"\1 \2", value)
    return re.sub(r"\s{2,}", " ", value).strip()


def token_chunks(
    text: str,
    tokenizer: spm.SentencePieceProcessor,
    limit: int,
) -> list[str]:
    if len(tokenizer.encode(text, out_type=str)) <= limit:
        return [text]
    clauses = [part.strip() for part in BREAK.split(text) if part.strip()]
    chunks: list[str] = []
    current: list[str] = []
    for clause in clauses:
        candidate = " ".join([*current, clause])
        if current and len(tokenizer.encode(candidate, out_type=str)) > limit:
            chunks.append(" ".join(current))
            current = []
        if len(tokenizer.encode(clause, out_type=str)) <= limit:
            current.append(clause)
            continue
        if current:
            chunks.append(" ".join(current))
            current = []
        words: list[str] = []
        for word in clause.split():
            candidate = " ".join([*words, word])
            if words and len(tokenizer.encode(candidate, out_type=str)) > limit:
                chunks.append(" ".join(words))
                words = [word]
            else:
                words.append(word)
        if words:
            chunks.append(" ".join(words))
    if current:
        chunks.append(" ".join(current))
    return chunks


def translate(
    texts: list[str],
    translator: ctranslate2.Translator,
    source_tokenizer: spm.SentencePieceProcessor,
    target_tokenizer: spm.SentencePieceProcessor,
) -> list[str]:
    batches = [
        source_tokenizer.encode(text, out_type=str) + ["</s>"]
        for text in texts
    ]
    results = translator.translate_batch(
        batches,
        max_batch_size=2048,
        batch_type="tokens",
        beam_size=4,
        repetition_penalty=1.18,
        no_repeat_ngram_size=3,
        max_input_length=256,
        max_decoding_length=192,
        replace_unknowns=True,
    )
    return [
        clean_english(target_tokenizer.decode(
            [piece for piece in result.hypotheses[0] if piece != "</s>"]
        ))
        for result in results
    ]


def translate_pair(
    french: str,
    translator: ctranslate2.Translator,
    source_tokenizer: spm.SentencePieceProcessor,
    target_tokenizer: spm.SentencePieceProcessor,
) -> str:
    for limit in (72, 40, 24):
        chunks = token_chunks(french.lstrip("“"), source_tokenizer, limit)
        candidate = " ".join(
            translate(chunks, translator, source_tokenizer, target_tokenizer)
        ).strip()
        if (
            candidate
            and not suspicious(french, candidate)
            and not substantially_missing(french, candidate)
        ):
            return candidate
    raise RuntimeError(f"could not produce a stable translation for: {french[:100]}")


def write_atomic(path: Path, payload: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def sync_published(payload: dict[str, Any]) -> None:
    updated = 0
    french_changed_episodes: list[int] = []
    for episode in payload.get("episodes", []):
        path = PROJECT_ROOT / f"public/data/episodes/episode-{episode['number']}.json"
        published = json.loads(path.read_text(encoding="utf-8"))
        source_segments = episode.get("segments", [])
        published_segments = published.get("segments", [])
        if len(source_segments) != len(published_segments):
            raise RuntimeError(f"segment count mismatch for episode {episode['number']}")
        french_changed = False
        for source, target in zip(source_segments, published_segments, strict=True):
            source_french = " ".join(str(source.get("text", "")).split())
            target_french = " ".join(str(target.get("french", "")).split())
            if source_french != target_french:
                target["french"] = source_french
                target.pop("words", None)
                french_changed = True
            target["english"] = source["english"]
            source_pairs = copy.deepcopy(source.get("sentencePairs", []))
            pair_french = " ".join(
                str(pair.get("french", "")).strip() for pair in source_pairs
            ).strip()
            pair_english = " ".join(
                str(pair.get("english", "")).strip() for pair in source_pairs
            ).strip()
            if (
                " ".join(pair_french.split()) != source_french
                or " ".join(pair_english.split())
                != " ".join(str(source["english"]).split())
            ):
                source_pairs = [
                    {"french": source_french, "english": source["english"]}
                ]
            target["sentencePairs"] = source_pairs
            target.pop("englishPhrases", None)
        alignment = published.setdefault("alignment", {})
        for key in [
            key
            for key in alignment
            if key.startswith("english") or key == "translationPreserved"
        ]:
            alignment.pop(key, None)
        if french_changed:
            french_changed_episodes.append(episode["number"])
            for key in [
                key
                for key in alignment
                if key.startswith("french") or key == "segmentTimelineMonotonic"
            ]:
                alignment.pop(key, None)
        write_atomic(path, published)
        updated += 1
    print(f"Synchronized repaired translations into {updated} published episodes")
    if french_changed_episodes:
        print(
            "French CMS cleanup requires audio re-alignment for episodes: "
            + ", ".join(str(number) for number in french_changed_episodes)
        )
    write_atomic(
        REALIGNMENT_MANIFEST,
        {"episodes": french_changed_episodes},
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--sync-published", action="store_true")
    args = parser.parse_args()

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    pending: list[tuple[dict[str, Any], dict[str, str], int, int, int]] = []
    for episode in payload.get("episodes", []):
        for segment_index, segment in enumerate(episode.get("segments", [])):
            pairs = segment.get("sentencePairs") or []
            segment_missing = substantially_missing(
                segment.get("text", ""), segment.get("english", "")
            )
            for pair_index, pair in enumerate(pairs):
                if (
                    segment_missing
                    or suspicious(pair.get("french", ""), pair.get("english", ""))
                    or substantially_missing(
                        pair.get("french", ""), pair.get("english", "")
                    )
                ):
                    pending.append(
                        (segment, pair, episode["number"], segment_index, pair_index)
                    )

    print(f"Found {len(pending)} clearly anomalous sentence translations")
    if not pending:
        if args.sync_published and args.apply:
            sync_published(payload)
        elif args.sync_published:
            print("Dry run only; pass --apply to synchronize published episodes")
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

    touched_segments: dict[int, dict[str, Any]] = {}
    for segment, pair, episode_number, segment_index, pair_index in pending:
        before = pair["english"]
        after = translate_pair(
            pair["french"], translator, source_tokenizer, target_tokenizer
        )
        print(
            f"episode {episode_number:03d} segment {segment_index + 1} "
            f"pair {pair_index + 1}: {len(before.split())} -> {len(after.split())} words"
        )
        print(f"  {after}")
        pair["english"] = after
        touched_segments[id(segment)] = segment

    for segment in touched_segments.values():
        segment["english"] = " ".join(
            pair["english"].strip()
            for pair in segment.get("sentencePairs", [])
            if pair.get("english", "").strip()
        )

    remaining = []
    for episode in payload.get("episodes", []):
        for segment_index, segment in enumerate(episode.get("segments", [])):
            if substantially_missing(
                segment.get("text", ""), segment.get("english", "")
            ):
                remaining.append((episode["number"], segment_index, -1))
            for pair_index, pair in enumerate(segment.get("sentencePairs") or []):
                if suspicious(pair.get("french", ""), pair.get("english", "")) or substantially_missing(
                    pair.get("french", ""), pair.get("english", "")
                ):
                    remaining.append((episode["number"], segment_index, pair_index))
    if remaining:
        raise RuntimeError(f"{len(remaining)} anomalous translations remain: {remaining}")
    if args.apply:
        write_atomic(args.input, payload)
        print(f"Updated {args.input}")
        if args.sync_published:
            sync_published(payload)
    else:
        print("Dry run only; pass --apply to publish these repairs")


if __name__ == "__main__":
    main()
