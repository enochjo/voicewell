"""Which language each Bubble of a played Test clip was given, against its speaker's by the Answer key: what the Wrong
language Flag and a run's details both read."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from voicewell.bench.timed_turns import Turn
from voicewell.intestines import BubbleLanguage, Moment


@dataclass(frozen=True)
class GivenLanguage:
    """A Bubble's language as last told or kept, its code or None for one no Phone spoke, and the Answer key turn it
    was said in, counted from 0, whose speaker's language it should be."""

    turn: int
    language: str | None
    wrong: bool


def given_languages(answer_key: Sequence[Turn], intestines: Sequence[Moment]) -> tuple[GivenLanguage, ...]:
    """Each Bubble told a language in `intestines`, in the order first told, by its last language and the turn of
    `answer_key` its speech shares most time with, else the nearest."""
    last: dict[int, BubbleLanguage] = {}
    for moment in intestines:
        if moment.bubble_language is not None:
            last[moment.bubble_language.line] = moment.bubble_language
    given = []
    for bubble in last.values():
        turn = min(range(len(answer_key)), key=lambda number: _apart(answer_key[number], bubble))
        given.append(GivenLanguage(turn, bubble.language, bubble.language != answer_key[turn].language))
    return tuple(given)


def _apart(turn: Turn, bubble: BubbleLanguage) -> tuple[float, float]:
    # Less shared time first, then the gap between them: the turn sharing most time with it, else the nearest.
    shared = min(turn.end_s, bubble.end) - max(turn.start_s, bubble.start)
    return -max(shared, 0.0), max(-shared, 0.0)


# Where results.json keeps how often a side's Bubbles were given a wrong language, in the run's details alone.
WRONG_LANGUAGE = "wrong_language"


def wrong_language_results(given: Sequence[GivenLanguage]) -> dict[str, Any]:
    """How often a side's Bubbles, `given`, were given a wrong language, as results.json keeps it."""
    return {WRONG_LANGUAGE: {"bubbles": len(given), "given_wrong": sum(each.wrong for each in given)}}


def wrong_language_said(before: dict[str, Any], after: dict[str, Any]) -> str | None:
    """A line of comparison.md on how often each side's Bubbles were given a wrong language, before → after; None when
    after's code kept no count. Code that kept none before is said so."""
    now = after.get(WRONG_LANGUAGE)
    if now is None:
        return None
    was = before.get(WRONG_LANGUAGE)
    said_before = "not counted" if was is None else f"{was['given_wrong']} of {was['bubbles']} Bubbles"
    return f"- Wrong language: {said_before} → {now['given_wrong']} of {now['bubbles']}."
