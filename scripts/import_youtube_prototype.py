#!/usr/bin/env python3
"""Import one public YouTube caption track for the local video prototype."""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import ctranslate2
import sentencepiece as spm

from align_bilingual_library import align_chunk, alignment_units, write_atomic


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VIDEO_ID = "CmXH93oiesQ"
DEFAULT_MODEL = PROJECT_ROOT / "models" / "opus-mt-fr-en"
DEFAULT_OUTPUT = PROJECT_ROOT / "public" / "data" / "youtube" / "leo-posture.json"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


def request_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def embedded_json(page: str, marker: str) -> dict[str, Any]:
    start = page.find(marker)
    if start < 0:
        raise RuntimeError(f"Could not find {marker.strip()} in the YouTube page")
    start += len(marker)
    depth = 0
    quoted = False
    escaped = False
    for index in range(start, len(page)):
        character = page[index]
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
            continue
        if character == '"':
            quoted = True
        elif character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                return json.loads(page[start : index + 1])
    raise RuntimeError("The embedded YouTube data was incomplete")


def clean_text(value: str) -> str:
    value = value.replace("\n", " ").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", value).strip()


def caption_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for event in payload.get("events", []):
        segments = event.get("segs", [])
        text = clean_text("".join(str(segment.get("utf8", "")) for segment in segments))
        if not text or text.startswith("["):
            continue
        start = float(event.get("tStartMs", 0)) / 1000
        end = start + float(event.get("dDurationMs", 0)) / 1000
        words: list[dict[str, Any]] = []
        for index, segment in enumerate(segments):
            raw = str(segment.get("utf8", ""))
            tokens = re.findall(r"\S+\s*", raw.replace("\n", " "))
            if not tokens:
                continue
            token_start = start + float(segment.get("tOffsetMs", 0)) / 1000
            if index + 1 < len(segments):
                token_end = start + float(segments[index + 1].get("tOffsetMs", 0)) / 1000
            else:
                token_end = end
            span = max(0.08, token_end - token_start)
            weights = [max(1, len(re.sub(r"\W", "", token))) for token in tokens]
            total = sum(weights)
            elapsed = 0
            for token, weight in zip(tokens, weights):
                word_start = token_start + elapsed / total * span
                elapsed += weight
                word_end = token_start + elapsed / total * span
                words.append(
                    {
                        "word": token,
                        "start": round(word_start, 3),
                        "end": round(word_end, 3),
                    }
                )
        events.append({"start": start, "end": end, "text": text, "words": words})

    # Auto-caption cue durations describe how long text remains visible, so
    # neighboring cues often overlap by several seconds. Speech timing comes
    # from the individual token offsets instead. Trim every word to the next
    # spoken word, then derive non-overlapping cue intervals from those words.
    all_words = [word for event in events for word in event["words"]]
    for index, word in enumerate(all_words):
        natural_end = float(word["start"]) + max(
            0.16, min(0.9, len(str(word["word"]).strip()) / 11)
        )
        if index + 1 < len(all_words):
            next_start = float(all_words[index + 1]["start"])
            word["end"] = round(
                max(
                    float(word["start"]) + 0.04,
                    min(float(word["end"]), natural_end, next_start - 0.012),
                ),
                3,
            )
        else:
            word["end"] = round(min(float(word["end"]), natural_end), 3)
    for event in events:
        if event["words"]:
            event["start"] = float(event["words"][0]["start"])
            event["end"] = float(event["words"][-1]["end"])
    return events


def grouped_segments(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for event in events:
        current.append(event)
        duration = float(current[-1]["end"]) - float(current[0]["start"])
        if duration >= 7 and re.search(r"[.!?…][\"”’)]?$", event["text"]):
            groups.append(current)
            current = []
        elif duration >= 45:
            groups.append(current)
            current = []
    if current:
        groups.append(current)

    result: list[dict[str, Any]] = []
    for index, group in enumerate(groups):
        french = clean_text(" ".join(event["text"] for event in group))
        words = [word for event in group for word in event["words"]]
        start = float(group[0]["start"])
        end = float(group[-1]["end"])
        if not words:
            tokens = re.findall(r"\S+\s*", french)
            step = (end - start) / max(1, len(tokens))
            words = [
                {"word": token, "start": start + i * step, "end": start + (i + 1) * step}
                for i, token in enumerate(tokens)
            ]
        result.append(
            {
                "id": f"yt-{index + 1:03d}",
                "start": round(start, 3),
                "end": round(end, 3),
                "french": french,
                "words": words,
            }
        )
    return result


def piece_word_map(pieces: list[str], word_count: int) -> list[int]:
    """Map SentencePiece tokens back to their whitespace-delimited word."""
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


def translated_english(
    segments: list[dict[str, Any]], model_path: Path
) -> list[str]:
    """Translate fresh French captions once; re-alignment preserves this text."""
    source_tokenizer = spm.SentencePieceProcessor(
        model_file=str(model_path / "source.spm")
    )
    translator = ctranslate2.Translator(
        str(model_path), device="cpu", compute_type="int8"
    )
    target_tokenizer = spm.SentencePieceProcessor(
        model_file=str(model_path / "target.spm")
    )
    tokenized = [
        source_tokenizer.encode(segment["french"], out_type=str) + ["</s>"]
        for segment in segments
    ]
    results = translator.translate_batch(
        tokenized,
        beam_size=4,
        max_decoding_length=320,
    )
    return [
        clean_text(target_tokenizer.decode(result.hypotheses[0]))
        for result in results
    ]


def aligned_existing_english(
    segments: list[dict[str, Any]], model_path: Path, batch_size: int = 48
) -> list[list[dict[str, Any]]]:
    """Map every preserved English word monotonically to French source words."""
    source_tokenizer = spm.SentencePieceProcessor(
        model_file=str(model_path / "source.spm")
    )
    target_tokenizer = spm.SentencePieceProcessor(
        model_file=str(model_path / "target.spm")
    )
    translator = ctranslate2.Translator(
        str(model_path), device="cpu", compute_type="int8"
    )
    units: list[dict[str, Any]] = []
    for segment_index, segment in enumerate(segments):
        units.extend(alignment_units(0, segment_index, segment))

    by_segment: dict[int, list[dict[str, Any]]] = {}
    for offset in range(0, len(units), batch_size):
        chunk = units[offset : offset + batch_size]
        aligned = align_chunk(
            chunk, translator, source_tokenizer, target_tokenizer
        )
        for unit, phrases in zip(chunk, aligned, strict=True):
            by_segment.setdefault(unit["segmentIndex"], []).extend(phrases)

    result: list[list[dict[str, Any]]] = []
    for segment_index, segment in enumerate(segments):
        phrases = by_segment.get(segment_index, [])
        english_words = str(segment.get("english", "")).strip().split()
        if len(phrases) != len(english_words):
            raise RuntimeError(
                f"YouTube segment {segment_index + 1} has {len(phrases)} mappings "
                f"for {len(english_words)} published English words"
            )
        previous_source = -1
        french_word_count = len(segment.get("words", []))
        for target_word_index, (phrase, published_word) in enumerate(
            zip(phrases, english_words, strict=True)
        ):
            phrase["targetWordIndex"] = target_word_index
            if phrase["phrase"] != published_word:
                raise RuntimeError("YouTube alignment changed published English text")
            source_index = phrase["sourceWordStart"]
            if not isinstance(source_index, int) or not (
                0 <= source_index < french_word_count
            ):
                raise RuntimeError("YouTube alignment produced an invalid source word")
            if source_index < previous_source:
                raise RuntimeError("YouTube alignment is not monotonic")
            previous_source = source_index
            if any(marker in phrase["phrase"] for marker in ("⁇", "�", "<unk>")):
                raise RuntimeError("YouTube alignment contains a corrupted token")
        result.append(phrases)
    return result


def realign_existing(path: Path, model_path: Path) -> None:
    output = json.loads(path.read_text(encoding="utf-8"))
    phrases_by_segment = aligned_existing_english(output["segments"], model_path)
    for segment, phrases in zip(
        output["segments"], phrases_by_segment, strict=True
    ):
        english = segment["english"]
        segment["sentencePairs"] = [
            {"french": segment["french"], "english": english}
        ]
        segment["englishPhrases"] = phrases
    output.setdefault("alignment", {}).update(
        {
            "englishMapping": "monotonic Marian cross-attention to French source words",
            "englishMappingUnit": "individual English word",
            "englishMappingVersion": 2,
            "englishMappingMonotonic": True,
            "translationPreserved": True,
        }
    )
    write_atomic(path, output)
    print(f"Realigned {len(output['segments'])} existing YouTube segments")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-id", default=DEFAULT_VIDEO_ID)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--captions", type=Path)
    parser.add_argument(
        "--realign-existing",
        action="store_true",
        help="Rebuild English word alignment in the current output without downloading captions",
    )
    args = parser.parse_args()

    if args.realign_existing:
        realign_existing(args.output, args.model)
        return

    watch_url = f"https://www.youtube.com/watch?v={args.video_id}"
    page = request_bytes(watch_url).decode("utf-8", errors="replace")
    player = embedded_json(page, "var ytInitialPlayerResponse = ")
    tracks = (
        player.get("captions", {})
        .get("playerCaptionsTracklistRenderer", {})
        .get("captionTracks", [])
    )
    french_track = next(
        (track for track in tracks if track.get("languageCode") == "fr"), None
    )
    if not french_track:
        raise RuntimeError("This video does not expose a French caption track")
    if args.captions:
        caption_payload = json.loads(args.captions.read_text(encoding="utf-8"))
    else:
        separator = "&" if "?" in french_track["baseUrl"] else "?"
        caption_url = f"{french_track['baseUrl']}{separator}fmt=json3"
        caption_payload = json.loads(request_bytes(caption_url))
    segments = grouped_segments(caption_events(caption_payload))
    translations = translated_english(segments, args.model)
    for segment, english in zip(segments, translations, strict=True):
        segment["english"] = english
        segment["sentencePairs"] = [
            {"french": segment["french"], "english": english}
        ]
    phrases_by_segment = aligned_existing_english(segments, args.model)
    for segment, phrases in zip(segments, phrases_by_segment, strict=True):
        segment["englishPhrases"] = phrases

    output = {
        "video": {
            "id": args.video_id,
            "title": player.get("videoDetails", {}).get("title", "Léo French Teacher"),
            "channel": player.get("videoDetails", {}).get("author", "Léo French Teacher"),
            "durationSeconds": int(player.get("videoDetails", {}).get("lengthSeconds", 0)),
            "url": watch_url,
            "captionSource": "YouTube French auto-generated captions",
        },
        "alignment": {
            "englishMapping": "monotonic Marian cross-attention to French source words",
            "englishMappingUnit": "individual English word",
            "englishMappingVersion": 2,
            "englishMappingMonotonic": True,
            "translationPreserved": True,
        },
        "segments": segments,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(args.output, output)
    print(
        f"Imported {len(segments)} bilingual segments for "
        f"{output['video']['title']} ({args.video_id})"
    )


if __name__ == "__main__":
    main()
