#!/usr/bin/env python3
"""Apply human-reviewed caption and translation fixes to Leo lessons.

The importer remains deterministic, so reviewed exceptions live in this small
script instead of being hand-edited into generated JSON. Each changed English
passage is re-aligned to the preserved French word timeline before publishing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict

from align_bilingual_library import write_atomic
from import_youtube_prototype import (
    DEFAULT_MODEL,
    TranslationRuntime,
    aligned_existing_english,
    load_translation_runtime,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
YOUTUBE_ROOT = PROJECT_ROOT / "public" / "data" / "youtube" / "leo"


class ReviewedFix(TypedDict, total=False):
    english: str
    french: str
    replace_word: tuple[str, str]


REVIEWED: dict[tuple[str, str], ReviewedFix] = {
    ("CmXH93oiesQ", "yt-005"): {
        "french": (
            "C'est la posture corporelle et euh les chaises, les canapés, les lits, "
            "toutes les choses modernes qui ne sont peut-être pas si bien pour nous."
        ),
        "english": (
            "It's body posture and, uh, chairs, sofas, beds—all the modern things "
            "that may not be so good for us."
        ),
        "replace_word": ("h", "euh"),
    },
    ("gmt5B9osQlY", "yt-010"): {
        "english": (
            "and throw away everything you don't use. But my God, you feel so much "
            "better when you do that, don't you? It's crazy. And you see, you throw "
            "everything away, and a month later you get another trash bag and throw "
            "more things away. And you keep throwing things away, my friend, because "
            "you didn't throw everything away the first time. And you do that every "
            "month. You throw things away, you throw things away, you throw things "
            "away. And when you buy something, the rule is that you only buy it to "
            "replace something you already have. When you buy something, you throw "
            "something else away. You are no longer a consumer; you are a"
        ),
    },
    ("gmt5B9osQlY", "yt-011"): {
        "english": (
            "minimalist. And that changes your life. You no longer need to spend "
            "hours thinking about what to wear. You choose a few high-quality clothes "
            "you love, and you place much more value on what you have."
        ),
    },
    ("tM6ho0hN7sw", "yt-015"): {
        "english": (
            "And it was terrifying—this nightmare was horrible—because it felt very, "
            "very real. In this nightmare, I would wake up during the night and call "
            "my parents. Mom, Mom! I often called for my mother, but my parents would "
            "not answer. So I would get up and go look in their bedroom, but they were "
            "no longer there. Then I would go downstairs, all the way down to the first "
            "floor of the house. And there I would see horrible monsters attacking me. "
            "At that moment I would wake up and shout Mom, Mom! again to find out "
            "whether I was still dreaming or back in reality. And"
        ),
    },
    ("tM6ho0hN7sw", "yt-016"): {
        "english": (
            "sometimes I was still in the dream. I would go back downstairs and be "
            "attacked by the monsters again. Honestly, it was traumatic."
        ),
    },
    ("PVvzzZupJ2s", "yt-009"): {
        "english": (
            "And, uh, when Harry finally discovers that he is a wizard and learns that "
            "he is adored in this other world—the wizarding world—and that he has "
            "friends and can make friends there, that he is understood and belongs to "
            "a community, his life changes. It becomes much more exciting, much more "
            "thrilling, and it is also a way to take us out of our daily lives. You see, "
            "I am putting my head in front of the lamp. It is a way to take us out of our"
        ),
    },
    ("PVvzzZupJ2s", "yt-010"): {
        "english": (
            "daily lives and let us experience extraordinary things. So when you are a "
            "child and you see Harry Potter—a misunderstood child celebrating his "
            "birthday alone in a cabin in the middle of a lake—suddenly enter this "
            "fascinating world of magic, it is extremely exciting and makes you want to "
            "be in his place. It makes you want to attend that school, discover those "
            "magical spells, and uncover all the secrets of the great castle where he "
            "moves for the school year"
        ),
    },
    ("iDLP6Hs3FMw", "yt-010"): {
        "french": (
            "Après la mort, on sera autre chose et puis encore autre chose et puis "
            "encore autre chose. Et ça ne s'arrête jamais. Et l'univers n'a jamais eu "
            "de début, il n'aura jamais de fin."
        ),
        "english": (
            "After death, we will become something else, then something else, and then "
            "something else again. And it never stops. The universe never had a "
            "beginning, and it will never have an end."
        ),
        "replace_word": ("faim.", "fin."),
    },
    ("tqSMFIlMHvg", "yt-019"): {
        "english": (
            "I have received incredible feedback. People have told me that they had "
            "tried every language app, that they had been trying to learn languages for "
            "years, and that they completely changed the way they saw things after "
            "trying my course."
        ),
    },
    ("S5nDUEw7nYc", "yt-009"): {
        "english": (
            "Uh, I had to help them sleep in the dormitories. I had to do activities "
            "with them. I had to feed them, and so on. It was a job I did every summer."
        ),
    },
    ("S5nDUEw7nYc", "yt-010"): {
        "english": (
            "Sometimes I worked at recreation centers in Paris. In the summer, French "
            "children stay at school when their parents have to work or when they cannot "
            "go on vacation, and we have to look after them. By the way, I strongly "
            "recommend a French film called Nos jours heureux. It is an incredible film "
            "about summer camps. If you want to understand a little more about the job I "
            "used to do, you can watch this film, and you will understand the atmosphere "
            "at summer camps—the activities,"
        ),
    },
}


def normalized(value: str) -> str:
    return " ".join(value.split())


def apply_reviewed_fixes(
    runtime: TranslationRuntime | None = None,
    youtube_root: Path = YOUTUBE_ROOT,
) -> int:
    """Apply every durable reviewed exception and return the number checked."""
    runtime = runtime or load_translation_runtime(DEFAULT_MODEL)
    fixes_by_video: dict[str, dict[str, ReviewedFix]] = {}
    for (video_id, segment_id), fix in REVIEWED.items():
        fixes_by_video.setdefault(video_id, {})[segment_id] = fix

    applied = 0
    for video_id, fixes in fixes_by_video.items():
        path = youtube_root / f"{video_id}.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        segments_by_id = {
            str(segment.get("id")): segment
            for segment in document.get("segments", [])
        }
        missing = sorted(set(fixes) - set(segments_by_id))
        if missing:
            raise RuntimeError(f"{video_id} is missing reviewed segments: {missing}")

        for segment_id, fix in fixes.items():
            segment = segments_by_id[segment_id]
            if "french" in fix:
                segment["french"] = fix["french"]
            if "replace_word" in fix:
                old_word, new_word = fix["replace_word"]
                old_matches = [
                    word for word in segment.get("words", [])
                    if word.get("word") == old_word
                ]
                new_matches = [
                    word for word in segment.get("words", [])
                    if word.get("word") == new_word
                ]
                if len(old_matches) == 1:
                    old_matches[0]["word"] = new_word
                elif len(old_matches) != 0 or len(new_matches) != 1:
                    raise RuntimeError(
                        f"{video_id}/{segment_id} expected one {old_word!r} or "
                        f"already-corrected {new_word!r} cue; found "
                        f"{len(old_matches)} and {len(new_matches)}"
                    )
            segment["english"] = fix["english"]
            if normalized(" ".join(word["word"] for word in segment["words"])) != normalized(segment["french"]):
                raise RuntimeError(
                    f"{video_id}/{segment_id} French text no longer matches its word cues"
                )
            segment["sentencePairs"] = [
                {"french": segment["french"], "english": segment["english"]}
            ]
            segment["englishPhrases"] = aligned_existing_english(
                [segment], runtime
            )[0]
            applied += 1

        document.setdefault("alignment", {}).update(
            {
                "englishMapping": "monotonic Marian cross-attention to French source words",
                "englishMappingUnit": "individual English word",
                "englishMappingVersion": 2,
                "englishMappingMonotonic": True,
                "translationPreserved": True,
                "reviewedTranslationFixes": len(fixes),
            }
        )
        write_atomic(path, document)

    return applied


def main() -> None:
    applied = apply_reviewed_fixes()
    print(f"Applied and re-aligned {applied} reviewed YouTube passage fixes")


if __name__ == "__main__":
    main()
