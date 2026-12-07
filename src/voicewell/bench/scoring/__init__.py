"""Scoring a Bench run: playing here and the Measures."""

from voicewell.bench.scoring.measures import (
    ERASURE,
    FINAL_SLOWEST,
    FINAL_TYPICAL,
    FIRST_SHOWN_SLOWEST,
    FIRST_SHOWN_TYPICAL,
    HEADLINE,
    held_to_a_limit,
    ClipResult,
    Found,
    Measure,
    NamesFound,
    NotScored,
    ScenarioResult,
    TRANSLATION_CEILING,
    TRANSLATION_CLOSENESS,
    TRANSLATION_TRUE_WORDS,
    unmarked,
)
from voicewell.bench.scoring.played_here import PlayingHere, ToPlay, playing_here
from voicewell.bench.scoring.translation_closeness import TranslatingWithReferences

__all__ = [
    "PlayingHere",
    "ToPlay",
    "TranslatingWithReferences",
    "playing_here",
    "ERASURE",
    "FINAL_SLOWEST",
    "FINAL_TYPICAL",
    "FIRST_SHOWN_SLOWEST",
    "FIRST_SHOWN_TYPICAL",
    "HEADLINE",
    "TRANSLATION_CEILING",
    "TRANSLATION_CLOSENESS",
    "TRANSLATION_TRUE_WORDS",
    "ClipResult",
    "Found",
    "Measure",
    "NamesFound",
    "NotScored",
    "ScenarioResult",
    "held_to_a_limit",
    "unmarked",
]
