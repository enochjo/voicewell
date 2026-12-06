"""Replaying, inside the Bench: plays each Test clip through a session from its Recorded hearing and scores it by
tcpWER (ADRs 140 to 144). `played_here` never rents a GPU; `remade_here` remakes missing Recorded hearings on one.
It imports no adapter; the ports it uses are handed in."""

from voicewell.bench.replaying.measures import (
    COST,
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
from voicewell.bench.replaying.hearings_shelf import HearingsShelf, KeptHearing, WayOfHearing
from voicewell.bench.replaying.remaking import GpuRenting, Remaking, hear_on_this_gpu, on_a_rented_gpu
from voicewell.bench.replaying.playing_here import (
    HearingsRemade,
    Here,
    Played,
    played_here,
    remade_here,
)
from voicewell.bench.replaying.test_clip_set import Recipe, TestClip, TestClipSet, open_test_clip_set
from voicewell.bench.replaying.translating import (
    AS_HEARD,
    KOREAN,
    AsHeard,
    Translated,
    Translating,
    TranslatingWithReferences,
    check,
    with_references,
)
from voicewell.bench.replaying.turns import TurnToPlay

__all__ = [
    "AS_HEARD",
    "COST",
    "TRANSLATION_CEILING",
    "TRANSLATION_CLOSENESS",
    "TRANSLATION_TRUE_WORDS",
    "KOREAN",
    "AsHeard",
    "Translated",
    "Translating",
    "TranslatingWithReferences",
    "check",
    "with_references",
    "HEADLINE",
    "held_to_a_limit",
    "unmarked",
    "ClipResult",
    "Found",
    "GpuRenting",
    "HearingsRemade",
    "HearingsShelf",
    "Here",
    "KeptHearing",
    "Measure",
    "NamesFound",
    "NotScored",
    "Played",
    "Recipe",
    "Remaking",
    "ScenarioResult",
    "TestClip",
    "TestClipSet",
    "TurnToPlay",
    "WayOfHearing",
    "hear_on_this_gpu",
    "on_a_rented_gpu",
    "open_test_clip_set",
    "played_here",
    "remade_here",
]
