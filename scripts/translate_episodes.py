#!/usr/bin/env python3
"""Translate the complete InnerFrench transcript collection locally.

The output keeps one French/English sentence pair at a time.  The UI uses those
pairs to move the English underline with the matching French sentence instead
of guessing from character positions across two different languages.
"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from copy import deepcopy
from pathlib import Path

from hf_hub_ctranslate2 import TranslatorCT2fromHfHub
from transformers import MarianTokenizer


SENTENCE_BREAK = re.compile(
    r"(?<=[.!?…])\s+(?=[\"'«“‘(]?[A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ0-9])"
)
CLAUSE_BREAK = re.compile(r"(?<=[,;:])\s+")


def sentences(text: str) -> list[str]:
    parts = [part.strip() for part in SENTENCE_BREAK.split(text) if part.strip()]
    return parts or [text.strip()]


def token_chunks(text: str, tokenizer: MarianTokenizer, limit: int = 300) -> list[str]:
    if len(tokenizer.tokenize(text)) <= limit:
        return [text]

    clauses = [part.strip() for part in CLAUSE_BREAK.split(text) if part.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for clause in clauses:
        count = len(tokenizer.tokenize(clause))
        if count > limit:
            if current:
                chunks.append(" ".join(current))
                current, current_tokens = [], 0
            words = clause.split()
            word_chunk: list[str] = []
            for word in words:
                candidate = " ".join(word_chunk + [word])
                if word_chunk and len(tokenizer.tokenize(candidate)) > limit:
                    chunks.append(" ".join(word_chunk))
                    word_chunk = [word]
                else:
                    word_chunk.append(word)
            if word_chunk:
                chunks.append(" ".join(word_chunk))
            continue
        if current and current_tokens + count > limit:
            chunks.append(" ".join(current))
            current, current_tokens = [], 0
        current.append(clause)
        current_tokens += count
    if current:
        chunks.append(" ".join(current))
    return chunks


def translated_episode_pairs(
    paragraph_sentences: list[list[str]],
    translator: TranslatorCT2fromHfHub,
    tokenizer: MarianTokenizer,
) -> list[list[dict[str, str]]]:
    chunks: list[str] = []
    owners: list[tuple[int, int]] = []
    for paragraph_index, french_sentences in enumerate(paragraph_sentences):
        for sentence_index, sentence in enumerate(french_sentences):
            for chunk in token_chunks(sentence, tokenizer):
                # Marian occasionally emits an empty hypothesis when a source
                # sentence begins with a curly opening quote.
                chunks.append(chunk.lstrip("“"))
                owners.append((paragraph_index, sentence_index))

    translations = translator.generate(
        chunks,
        max_batch_size=4096,
        batch_type="tokens",
        beam_size=1,
        max_input_length=384,
        max_decoding_length=384,
    )
    grouped: list[list[list[str]]] = [
        [[] for _ in french_sentences] for french_sentences in paragraph_sentences
    ]
    for owner, translation in zip(owners, translations, strict=True):
        paragraph_index, sentence_index = owner
        grouped[paragraph_index][sentence_index].append(translation.strip())
    return [
        [
            {"french": french, "english": " ".join(group).strip()}
            for french, group in zip(french_sentences, paragraph_groups, strict=True)
        ]
        for french_sentences, paragraph_groups in zip(
            paragraph_sentences, grouped, strict=True
        )
    ]


def write_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/episodes-fr-source.json")
    parser.add_argument("--output", default="data/episodes-source.json")
    parser.add_argument("--model", default="models/opus-mt-fr-en-ct2")
    parser.add_argument("--preserve-episode", default="data/episode-18-source.json")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--end", type=int, default=199)
    args = parser.parse_args()

    source = json.loads(Path(args.input).read_text())
    output_path = Path(args.output)
    preserved = json.loads(Path(args.preserve_episode).read_text())
    preserved_18 = [segment["english"] for segment in preserved["segments"]]

    tokenizer = MarianTokenizer.from_pretrained(args.model)
    translator = TranslatorCT2fromHfHub(
        args.model,
        device="cpu",
        compute_type="int8",
        tokenizer=tokenizer,
        inter_threads=2,
        intra_threads=4,
    )

    completed: dict[int, dict] = {}
    if output_path.exists():
        existing = json.loads(output_path.read_text())
        completed = {
            episode["number"]: episode
            for episode in existing.get("episodes", [])
            if all(segment.get("english") for segment in episode.get("segments", []))
        }

    selected = [
        episode
        for episode in source["episodes"]
        if args.start <= episode["number"] <= args.end
    ]
    translated_count = 0
    for episode in selected:
        number = episode["number"]
        if number in completed:
            print(f"[{number:03d}] already translated", flush=True)
            continue

        translated = deepcopy(episode)
        paragraph_sentences = [
            sentences(segment["text"]) for segment in translated["segments"]
        ]
        episode_pairs = translated_episode_pairs(
            paragraph_sentences, translator, tokenizer
        )
        for index, (segment, pairs) in enumerate(
            zip(translated["segments"], episode_pairs, strict=True)
        ):
            if number == 18 and index < len(preserved_18):
                segment["english"] = preserved_18[index]
                # Keep the reviewed paragraph translation while retaining the
                # one-to-one sentence timing structure for the UI.
                if len(pairs) == 1:
                    pairs[0]["english"] = preserved_18[index]
            else:
                segment["english"] = " ".join(pair["english"] for pair in pairs)
            segment["sentencePairs"] = pairs

        completed[number] = translated
        translated_count += 1
        if translated_count % 3 == 0:
            payload = {
                **{key: value for key, value in source.items() if key != "episodes"},
                "translationModel": "Helsinki-NLP/opus-mt-fr-en (local CTranslate2)",
                "episodes": sorted(completed.values(), key=lambda item: -item["number"]),
            }
            write_atomic(output_path, payload)
        print(
            f"[{number:03d}] translated {len(translated['segments'])} paragraphs",
            flush=True,
        )

    payload = {
        **{key: value for key, value in source.items() if key != "episodes"},
        "translationModel": "Helsinki-NLP/opus-mt-fr-en (local CTranslate2)",
        "episodes": sorted(completed.values(), key=lambda item: -item["number"]),
    }
    write_atomic(output_path, payload)
    print(f"Wrote {len(completed)} translated episodes to {output_path}", flush=True)


if __name__ == "__main__":
    main()
