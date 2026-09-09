#!/usr/bin/env python3
"""Repair source-backed transcript faults confirmed by manual review.

These corrections are deliberately narrow and assert the surrounding data so a
future source refresh cannot silently apply them to a different passage.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from align_bilingual_library import DEFAULT_MODEL, align_chunk, alignment_units, write_atomic
import ctranslate2
import sentencepiece as spm


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EPISODE_NUMBER = 182
P038_INDEX = 37
P039_INDEX = 38
P038_ID = "p038"
P039_ID = "p039"
P038_FRENCH = (
    "La vérité, comme souvent, se situe probablement quelque part entre les deux. "
    "La France fait partie des pays les plus touchés au monde, certainement dans le "
    "top 10, mais peut-être pas numéro un comme le suggère l’étude du Lancet. Ce qui "
    "est sûr, c’est qu’il y a des marges d’amélioration considérables. Si on arrivait "
    "à réduire la consommation de tabac, surtout chez les femmes, si on buvait moins "
    "d’alcool, si on participait davantage aux dépistages, on pourrait éviter des "
    "dizaines de milliers de cas chaque année. Rappelez-vous : 41% des cancers sont "
    "évitables ! Et il y a aussi des raisons d’espérer. La recherche française sur le "
    "cancer est dynamique, avec des innovations thérapeutiques remarquables. L’objectif "
    "d’atteindre 75% de guérison d’ici 2035 est ambitieux, mais, comme je disais, pas "
    "irréaliste."
)
P038_ENGLISH = (
    "The truth, as is often the case, probably lies somewhere between the two. France "
    "is among the countries most affected in the world, certainly in the top 10, but "
    "perhaps not number one, as suggested by the Lancet study. What is certain is that "
    "there is considerable room for improvement. If we managed to reduce tobacco "
    "consumption, especially among women, if we drank less alcohol, and if we took part "
    "in screening more often, we could prevent tens of thousands of cases every year. "
    "Remember: 41% of cancers are preventable! And there are also reasons to hope. "
    "Cancer research in France is dynamic, with remarkable therapeutic innovations. "
    "The goal of reaching a 75% cure rate by 2035 is ambitious but, as I said, not "
    "unrealistic."
)
P038_PAIRS = [
    {"french": "La vérité, comme souvent, se situe probablement quelque part entre les deux.", "english": "The truth, as is often the case, probably lies somewhere between the two."},
    {"french": "La France fait partie des pays les plus touchés au monde, certainement dans le top 10, mais peut-être pas numéro un comme le suggère l’étude du Lancet.", "english": "France is among the countries most affected in the world, certainly in the top 10, but perhaps not number one, as suggested by the Lancet study."},
    {"french": "Ce qui est sûr, c’est qu’il y a des marges d’amélioration considérables.", "english": "What is certain is that there is considerable room for improvement."},
    {"french": "Si on arrivait à réduire la consommation de tabac, surtout chez les femmes, si on buvait moins d’alcool, si on participait davantage aux dépistages, on pourrait éviter des dizaines de milliers de cas chaque année.", "english": "If we managed to reduce tobacco consumption, especially among women, if we drank less alcohol, and if we took part in screening more often, we could prevent tens of thousands of cases every year."},
    {"french": "Rappelez-vous : 41% des cancers sont évitables !", "english": "Remember: 41% of cancers are preventable!"},
    {"french": "Et il y a aussi des raisons d’espérer.", "english": "And there are also reasons to hope."},
    {"french": "La recherche française sur le cancer est dynamique, avec des innovations thérapeutiques remarquables.", "english": "Cancer research in France is dynamic, with remarkable therapeutic innovations."},
    {"french": "L’objectif d’atteindre 75% de guérison d’ici 2035 est ambitieux, mais, comme je disais, pas irréaliste.", "english": "The goal of reaching a 75% cure rate by 2035 is ambitious but, as I said, not unrealistic."},
]
P039_FRENCH = (
    "Et vous, comment ça se passe dans votre pays ? Est-ce qu’on parle beaucoup du "
    "cancer ? Est-ce qu’il y a des programmes de dépistage ? Est-ce que votre système "
    "de santé permet à tout le monde d’accéder aux traitements ? N’hésitez pas à "
    "laisser un commentaire sur la page de l’épisode pour partager votre expérience. "
    "C’est toujours intéressant de comparer les situations à l’international. Merci "
    "de m’avoir écouté jusqu’au bout. On se retrouve dans deux semaines avec Ingrid "
    "pour un nouvel épisode. D’ici là, prenez soin de vous et à bientôt !"
)
P039_ENGLISH = (
    "And you, how are things in your country? Is cancer talked about a lot? Are there "
    "screening programs? Does your healthcare system allow everyone to access treatment? "
    "Don’t hesitate to leave a comment on the episode page to share your experience. It "
    "is always interesting to compare situations internationally. Thank you for listening "
    "all the way to the end. We’ll meet again in two weeks with Ingrid for a new episode. "
    "Until then, take care of yourself and see you soon!"
)
P039_PAIRS = [
    {"french": "Et vous, comment ça se passe dans votre pays ?", "english": "And you, how are things in your country?"},
    {"french": "Est-ce qu’on parle beaucoup du cancer ?", "english": "Is cancer talked about a lot?"},
    {"french": "Est-ce qu’il y a des programmes de dépistage ?", "english": "Are there screening programs?"},
    {"french": "Est-ce que votre système de santé permet à tout le monde d’accéder aux traitements ?", "english": "Does your healthcare system allow everyone to access treatment?"},
    {"french": "N’hésitez pas à laisser un commentaire sur la page de l’épisode pour partager votre expérience.", "english": "Don’t hesitate to leave a comment on the episode page to share your experience."},
    {"french": "C’est toujours intéressant de comparer les situations à l’international.", "english": "It is always interesting to compare situations internationally."},
    {"french": "Merci de m’avoir écouté jusqu’au bout.", "english": "Thank you for listening all the way to the end."},
    {"french": "On se retrouve dans deux semaines avec Ingrid pour un nouvel épisode.", "english": "We’ll meet again in two weeks with Ingrid for a new episode."},
    {"french": "D’ici là, prenez soin de vous et à bientôt !", "english": "Until then, take care of yourself and see you soon!"},
]
DUPLICATED_MARKER = "Ce qui est sûr, c’est qu’il y a des marges d’amélioration"


def normalize(value: str) -> str:
    return " ".join(value.split())


def episode(document: dict[str, Any]) -> dict[str, Any]:
    matches = [
        item for item in document.get("episodes", [])
        if item.get("number") == EPISODE_NUMBER
    ]
    if len(matches) != 1:
        raise RuntimeError(
            f"expected one source episode {EPISODE_NUMBER}; found {len(matches)}"
        )
    return matches[0]


def repair_source(path: Path, include_english: bool) -> None:
    document = json.loads(path.read_text(encoding="utf-8"))
    segments = episode(document)["segments"]
    p038 = segments[P038_INDEX]
    p039 = segments[P039_INDEX]
    if "mais pas irréaliste" not in str(p038.get("text", "")) and normalize(p038.get("text", "")) != normalize(P038_FRENCH):
        raise RuntimeError(f"{path.name} no longer contains the reviewed p038 passage")
    original = str(p039.get("text", ""))
    if DUPLICATED_MARKER not in original and normalize(original) != normalize(P039_FRENCH):
        raise RuntimeError(f"{path.name} no longer contains the reviewed fault")
    p038["text"] = P038_FRENCH
    p039["text"] = P039_FRENCH
    if include_english:
        p038["english"] = P038_ENGLISH
        p038["sentencePairs"] = P038_PAIRS
        p039["english"] = P039_ENGLISH
        p039["sentencePairs"] = P039_PAIRS
    write_atomic(path, document)


def align_english(segment: dict[str, Any]) -> list[dict[str, Any]]:
    source_tokenizer = spm.SentencePieceProcessor(
        model_file=str(DEFAULT_MODEL / "source.spm")
    )
    target_tokenizer = spm.SentencePieceProcessor(
        model_file=str(DEFAULT_MODEL / "target.spm")
    )
    translator = ctranslate2.Translator(
        str(DEFAULT_MODEL), device="cpu", compute_type="int8"
    )
    units = alignment_units(0, 0, segment)
    phrases: list[dict[str, Any]] = []
    for offset in range(0, len(units), 48):
        chunk = units[offset : offset + 48]
        for aligned in align_chunk(
            chunk, translator, source_tokenizer, target_tokenizer
        ):
            phrases.extend(aligned)
    words = str(segment["english"]).split()
    if len(phrases) != len(words):
        raise RuntimeError(
            f"reviewed English has {len(words)} words but alignment returned "
            f"{len(phrases)} cues"
        )
    for index, (phrase, word) in enumerate(zip(phrases, words, strict=True)):
        if phrase["phrase"] != word:
            raise RuntimeError("alignment changed the reviewed English text")
        phrase["targetWordIndex"] = index
    return phrases


def repair_published(path: Path) -> None:
    document = json.loads(path.read_text(encoding="utf-8"))
    p038 = document["segments"][P038_INDEX]
    p039 = document["segments"][P039_INDEX]
    if p038.get("id") != P038_ID or p039.get("id") != P039_ID:
        raise RuntimeError(
            f"expected {P038_ID}/{P039_ID} at indices {P038_INDEX}/{P039_INDEX}"
        )
    if "comme je disais," not in str(p038.get("french", "")):
        words = list(p038.get("words", []))
        insert_after = next(
            index for index in range(len(words) - 1)
            if words[index].get("word") == "mais" and words[index + 1].get("word") == "pas"
        ) + 1
        words[insert_after - 1]["word"] = "mais,"
        words[insert_after:insert_after] = [
            {"word": "comme", "start": 1927.7, "end": 1927.82, "timingSource": "audio-asr-exact"},
            {"word": "je", "start": 1927.82, "end": 1927.92, "timingSource": "audio-asr-exact"},
            {"word": "disais,", "start": 1927.92, "end": 1928.34, "timingSource": "audio-asr-exact"},
        ]
        p038["words"] = words
    if normalize(" ".join(str(word.get("word", "")) for word in p038["words"])) != normalize(P038_FRENCH):
        raise RuntimeError("the repaired p038 word cues do not preserve the reviewed French")
    p038.update({
        "french": P038_FRENCH,
        "english": P038_ENGLISH,
        "sentencePairs": P038_PAIRS,
    })
    p038["englishPhrases"] = align_english(p038)

    original = str(p039.get("french", ""))
    if DUPLICATED_MARKER not in original and normalize(original) != normalize(P039_FRENCH):
        raise RuntimeError("published episode no longer contains the reviewed fault")

    keep_count = len(P039_FRENCH.split())
    words = list(p039.get("words", []))[:keep_count]
    if normalize(" ".join(str(word.get("word", "")) for word in words)) != normalize(P039_FRENCH):
        raise RuntimeError("the verified audio-aligned prefix no longer matches the correction")

    p039.update(
        {
            "start": float(words[0]["start"]),
            "end": float(words[-1]["end"]),
            "french": P039_FRENCH,
            "english": P039_ENGLISH,
            "words": words,
            "sentencePairs": P039_PAIRS,
        }
    )
    p039["englishPhrases"] = align_english(p039)

    all_words = [
        word
        for segment in document.get("segments", [])
        for word in segment.get("words", [])
    ]
    exact = sum(word.get("timingSource") == "audio-asr-exact" for word in all_words)
    document.setdefault("alignment", {}).update(
        {
            "frenchWordCount": len(all_words),
            "frenchExactAsrWordCount": exact,
            "frenchExactAsrMatchRate": round(exact / max(1, len(all_words)), 4),
            "reviewedAlignmentFixes": 2,
        }
    )
    write_atomic(path, document)


def main() -> None:
    repair_source(PROJECT_ROOT / "data" / "episodes-fr-source.json", False)
    repair_source(PROJECT_ROOT / "data" / "episodes-source.json", True)
    repair_published(
        PROJECT_ROOT / "public" / "data" / "episodes" / "episode-182.json"
    )
    print("Repaired and re-aligned InnerFrench episode 182 paragraphs 38–39")


if __name__ == "__main__":
    main()
