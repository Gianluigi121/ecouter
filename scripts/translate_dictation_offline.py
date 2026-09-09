#!/usr/bin/env python3
"""Generate the dictation English column with a local French→English model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import ctranslate2
import sentencepiece as spm


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = PROJECT_ROOT / "models" / "opus-mt-fr-en"
DEFAULT_CACHE = PROJECT_ROOT / "data" / "dictation" / "english-cache.json"
DEFAULT_LESSONS = PROJECT_ROOT / "public" / "data" / "dictation" / "generated"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--lessons", type=Path, default=DEFAULT_LESSONS)
    parser.add_argument("--batch-size", type=int, default=48)
    args = parser.parse_args()

    source_tokenizer = spm.SentencePieceProcessor(
        model_file=str(args.model / "source.spm")
    )
    target_tokenizer = spm.SentencePieceProcessor(
        model_file=str(args.model / "target.spm")
    )
    translator = ctranslate2.Translator(
        str(args.model), device="cpu", compute_type="int8"
    )

    cache: dict[str, str] = {}
    if args.cache.exists():
        cache = json.loads(args.cache.read_text(encoding="utf-8"))

    french_lines: set[str] = set()
    for lesson_path in sorted(args.lessons.glob("*.json")):
        lesson = json.loads(lesson_path.read_text(encoding="utf-8"))
        for segment in lesson["segments"]:
            for pair in segment.get("sentencePairs", []):
                if pair.get("french"):
                    french_lines.add(pair["french"])

    missing = sorted(line for line in french_lines if line not in cache)
    total_batches = (len(missing) + args.batch_size - 1) // args.batch_size
    for start in range(0, len(missing), args.batch_size):
        batch = missing[start : start + args.batch_size]
        tokenized = [
            source_tokenizer.encode(text, out_type=str) + ["</s>"] for text in batch
        ]
        results = translator.translate_batch(
            tokenized,
            beam_size=4,
            max_decoding_length=256,
        )
        for text, result in zip(batch, results):
            target_tokens = [
                token for token in result.hypotheses[0] if token != "</s>"
            ]
            cache[text] = target_tokenizer.decode(target_tokens).strip()
        args.cache.parent.mkdir(parents=True, exist_ok=True)
        args.cache.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        batch_number = start // args.batch_size + 1
        print(f"Translated batch {batch_number}/{total_batches}")

    args.cache.parent.mkdir(parents=True, exist_ok=True)
    args.cache.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"English cache now contains {len(cache)} unique lines.")


if __name__ == "__main__":
    main()
