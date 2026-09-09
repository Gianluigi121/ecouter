#!/usr/bin/env python3
"""Apply the small set of manually reviewed full-passage translations."""

from __future__ import annotations

import json

from repair_translation_anomalies import DEFAULT_INPUT, write_atomic


REVIEWED: dict[tuple[int, int], str] = {
    (31, 13): "“— Please, draw me a sheep! — Huh?! — Draw me a sheep…”",
    (63, 16): "Hi Hugo, it’s Jim. How are you? I’m doing very well. So, congratulations in advance on the podcast’s second anniversary. And my question is: I’d like to know the difference between “quoi que” (with a space between “quoi” and “que”) and “quoique” (with no space between the two words). I’d also like you to talk about subject–verb agreement and direct and indirect object pronouns. Have a great time.",
    (101, 98): "So I always tell them: “If you find a teacher or tutor who constantly interrupts you and thinks that interrupting you all the time is the solution, you have to tell them, ‘No, I don’t want to be corrected all the time, because you’re undermining my confidence and my desire to communicate. You can give me the corrections afterward.’” For example, you can ask your teacher (your teacher or tutor) to take notes. That’s what I do. So the person talks, I take notes. Afterward, you can ask them to correct you.",
    (102, 129): "Yes, so. Célia wrote to us: “I’d like to know whether you, Hugo and Ingrid, think that the experience of living abroad has changed your views on certain French particularities. Has the distance allowed you to see French customs and ways of life differently? Has living in another country changed your opinion of immigrants? Have you become more patient, more understanding?” So, quite a few interesting questions.",
    (113, 54): "Élisabeth: “‘Huit’ /wi/, actually like ‘oui,’ the word for agreeing. So we say ‘cuit’ /wi/. Not all French speakers pronounce it quite so distinctly, but in ‘cuisine,’ as though you pronounced /kwi/ with ‘oui.’ That’s right, that’s right. Sometimes I try to correct that, but if, for example, I use voice control to ask my phone to set a timer for ‘huit minutes’ /ɥi/, I’ll always say ‘huit minutes’ /wi/, and it doesn’t understand me; it doesn’t start.”",
    (113, 59): "Hugo: “Bruxelles,” then. And not “Bruxelles”—that’s for all the French speakers from France who are going to watch us.",
    (113, 65): "Hugo: Okay, I’m thinking of the film “Dikkenek.” Is “Dikkenek” specifically a word from the Brussels dialect?",
    (113, 91): "Hugo: That’s true. I’m often surprised in my videos too because, for example, in the video I made with Geneviève about Quebec French, there were times when I would say, “Oh no, we don’t say that at all in France,” and then people from northern France, for example, would tell me in the comments, “Oh yes we do; that’s how we say it where we live,” and so on. So yes, that’s true…",
    (113, 130): "Élisabeth: But it’s funny, because this is actually a structure I hadn’t realized was a Belgianism. At school, we tend to correct lexical Belgianisms such as “dracher” or… what other ones were there that we corrected a lot? Yes, “un brol,” for example, which the singer Angèle used as the title of her first album. But we don’t often correct syntactic structures or expressions. And so a foreign student said to me, “Oh, actually, what does ‘je te dis quoi ?’ mean?” I said, “Oh, you didn’t learn that in…?” And that’s when I realized people didn’t say it in France.",
    (123, 4): "I’ve already told you about it: it’s called “Build a Strong Core,” and I’m telling you about it today because enrollment will reopen on Wednesday. “Build a Strong Core” is a course that will help you move beyond the intermediate plateau by giving you a step-by-step plan—a “roadmap”—with one lesson to complete each day, a lesson in which you’ll learn more about French society and the French-speaking world. And unlike the podcast, this course also includes grammar lessons with more than 120 practice exercises. On top of that, you’ll have a space where you can ask Ania and me all your questions and arrange conversations with the other students in the course.",
    (182, 38): "The truth, as is often the case, probably lies somewhere between the two. France is among the countries most affected in the world, certainly in the top 10, but perhaps not number one, as suggested by the Lancet study. What is certain is that there is considerable room for improvement. If we managed to reduce tobacco consumption, especially among women, if we drank less alcohol, and if we took part in screening more often, we could prevent tens of thousands of cases every year. Remember: 41% of cancers are preventable! And there are also reasons to hope. Cancer research in France is dynamic, with remarkable therapeutic innovations. The goal of reaching a 75% cure rate by 2035 is ambitious but, as I said, not unrealistic.",
    (182, 39): "And you, how are things in your country? Is cancer talked about a lot? Are there screening programs? Does your healthcare system allow everyone to access treatment? Don’t hesitate to leave a comment on the episode page to share your experience. It is always interesting to compare situations internationally. Thank you for listening all the way to the end. We’ll meet again in two weeks with Ingrid for a new episode. Until then, take care of yourself and see you soon!",
}


def main() -> None:
    payload = json.loads(DEFAULT_INPUT.read_text(encoding="utf-8"))
    seen: set[tuple[int, int]] = set()
    normalized_pairs = 0
    for episode in payload.get("episodes", []):
        for segment_index, segment in enumerate(episode.get("segments", []), 1):
            key = (episode["number"], segment_index)
            if key in REVIEWED:
                segment["english"] = REVIEWED[key]
                seen.add(key)

            pairs = segment.get("sentencePairs") or []
            pair_french = " ".join(
                str(pair.get("french", "")).strip() for pair in pairs
            ).strip()
            pair_english = " ".join(
                str(pair.get("english", "")).strip() for pair in pairs
            ).strip()
            normalized = lambda value: " ".join(str(value).split())
            if (
                normalized(pair_french) != normalized(segment.get("text", ""))
                or normalized(pair_english) != normalized(segment.get("english", ""))
            ):
                segment["sentencePairs"] = [
                    {"french": segment["text"], "english": segment["english"]}
                ]
                normalized_pairs += 1

    missing = sorted(REVIEWED.keys() - seen)
    if missing:
        raise RuntimeError(f"reviewed translation targets were not found: {missing}")
    payload["reviewedTranslationFixes"] = len(REVIEWED)
    write_atomic(DEFAULT_INPUT, payload)
    print(
        f"Applied {len(REVIEWED)} reviewed translations and normalized "
        f"{normalized_pairs} sentence-pair groups"
    )


if __name__ == "__main__":
    main()
