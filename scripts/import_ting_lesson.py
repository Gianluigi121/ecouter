#!/usr/bin/env python3
"""Convert a rendered 每日法语听力 lesson into Écouter!'s timeline format.

The app's local lesson HTML provides sentence timestamps. This importer keeps
those timestamps intact and only interpolates within a sentence when a learner
clicks an individual word.
"""

from __future__ import annotations

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


def seconds(value: str) -> float:
    minutes, remainder = value.split(":", 1)
    return round(int(minutes) * 60 + float(remainder), 3)


class LessonParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.paragraphs: list[list[dict[str, Any]]] = []
        self._in_title = False
        self._paragraph: list[dict[str, Any]] | None = None
        self._sentence: dict[str, Any] | None = None
        self._token_kind: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if tag == "title":
            self._in_title = True
        elif tag == "p" and "paragraph" in classes:
            self._paragraph = []
        elif tag == "span" and self._paragraph is not None and "sentence" in classes:
            self._sentence = {
                "start": values.get("data-starttime", ""),
                "end": values.get("data-endtime", ""),
                "tokens": [],
            }
        elif tag in {"w", "d"} and self._sentence is not None:
            self._token_kind = tag

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._sentence is not None and self._token_kind in {"w", "d"}:
            self._sentence["tokens"].append((self._token_kind, data))

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag in {"w", "d"}:
            self._token_kind = None
        elif tag == "span" and self._sentence is not None:
            if self._paragraph is not None:
                self._paragraph.append(self._sentence)
            self._sentence = None
        elif tag == "p" and self._paragraph is not None:
            if self._paragraph:
                self.paragraphs.append(self._paragraph)
            self._paragraph = None


def sentence_words(sentence: dict[str, Any]) -> list[str]:
    words: list[str] = []
    for kind, text in sentence["tokens"]:
        if kind == "w":
            if words and not words[-1].endswith((" ", "'", "’", "-")):
                words[-1] += " "
            words.append(text)
        elif words:
            words[-1] += text
    return words


def cue_words(sentence: dict[str, Any], start: float, end: float) -> list[dict[str, Any]]:
    labels = sentence_words(sentence)
    weights = [max(1, len(re.sub(r"[^\wÀ-ÿ]", "", label))) for label in labels]
    total = max(1, sum(weights))
    elapsed = 0
    cues: list[dict[str, Any]] = []
    for label, weight in zip(labels, weights):
        cue_start = start + (elapsed / total) * (end - start)
        elapsed += weight
        cue_end = start + (elapsed / total) * (end - start)
        cues.append({"word": label, "start": round(cue_start, 3), "end": round(cue_end, 3)})
    return cues


def main() -> None:
    cli = argparse.ArgumentParser()
    cli.add_argument("--html", required=True, type=Path)
    cli.add_argument("--translations", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    cli.add_argument("--number", required=True, type=int)
    cli.add_argument("--audio-duration", required=True, type=float)
    args = cli.parse_args()

    parser = LessonParser()
    parser.feed(args.html.read_text(encoding="utf-8"))
    translation_data = json.loads(args.translations.read_text(encoding="utf-8"))
    translations = translation_data["paragraphs"]

    if len(translations) != len(parser.paragraphs):
        raise ValueError(
            f"Translation has {len(translations)} paragraphs; source has {len(parser.paragraphs)}"
        )

    segments: list[dict[str, Any]] = []
    previous_end = 0.0
    for paragraph_index, (paragraph, translated) in enumerate(
        zip(parser.paragraphs, translations), start=1
    ):
        phrases = translated["phrases"]
        if len(phrases) != len(paragraph):
            raise ValueError(
                f"Paragraph {paragraph_index} has {len(paragraph)} timed sentences but "
                f"{len(phrases)} English phrases"
            )

        words: list[dict[str, Any]] = []
        english_phrases: list[dict[str, Any]] = []
        french_sentences: list[str] = []
        sentence_pairs: list[dict[str, str]] = []

        for sentence_index, (sentence, phrase) in enumerate(zip(paragraph, phrases)):
            start = seconds(sentence["start"]) if sentence["start"] else previous_end
            if sentence["end"]:
                end = seconds(sentence["end"])
            elif sentence_index + 1 < len(paragraph):
                end = seconds(paragraph[sentence_index + 1]["start"])
            else:
                end = args.audio_duration

            labels = sentence_words(sentence)
            french_sentence = "".join(labels).strip()
            french_sentences.append(french_sentence)
            words.extend(cue_words(sentence, start, end))
            english_phrases.append({"phrase": phrase, "start": start, "end": end})
            sentence_pairs.append({"french": french_sentence, "english": phrase})
            previous_end = end

        segments.append(
            {
                "id": f"dictation-{args.number:03d}-p{paragraph_index}",
                "start": seconds(paragraph[0]["start"]),
                "end": previous_end,
                "french": " ".join(french_sentences),
                "english": " ".join(phrases),
                "words": words,
                "englishPhrases": english_phrases,
                "sentencePairs": sentence_pairs,
            }
        )

    payload = {
        "number": args.number,
        "title": translation_data.get("title", parser.title.strip()),
        "durationSeconds": args.audio_duration,
        "source": "每日法语听力",
        "segments": segments,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
