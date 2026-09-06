#!/usr/bin/env python3
"""Retry rare empty Marian translations caused by a leading curly quote."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from hf_hub_ctranslate2 import TranslatorCT2fromHfHub
from transformers import MarianTokenizer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/episodes-source.json")
    parser.add_argument("--model", default="models/opus-mt-fr-en-ct2")
    args = parser.parse_args()

    path = Path(args.input)
    payload = json.loads(path.read_text())
    pending: list[dict[str, str]] = []
    for episode in payload["episodes"]:
        for segment in episode["segments"]:
            pending.extend(
                pair
                for pair in segment.get("sentencePairs", [])
                if not pair.get("english", "").strip()
            )

    if not pending:
        print("No empty translations found")
        return

    tokenizer = MarianTokenizer.from_pretrained(args.model)
    translator = TranslatorCT2fromHfHub(
        args.model,
        device="cpu",
        compute_type="int8",
        tokenizer=tokenizer,
        inter_threads=2,
        intra_threads=4,
    )
    repaired = translator.generate(
        [pair["french"].lstrip("“") for pair in pending],
        max_batch_size=4096,
        batch_type="tokens",
        beam_size=1,
        max_input_length=384,
        max_decoding_length=384,
    )
    for pair, english in zip(pending, repaired, strict=True):
        pair["english"] = english.strip()

    for episode in payload["episodes"]:
        if episode["number"] == 18:
            continue
        for segment in episode["segments"]:
            pairs = segment.get("sentencePairs", [])
            if pairs:
                segment["english"] = " ".join(pair["english"] for pair in pairs)

    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    remaining = sum(not pair["english"] for pair in pending)
    print(f"Repaired {len(pending) - remaining} empty translations; {remaining} remain")


if __name__ == "__main__":
    main()
