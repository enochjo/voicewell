"""Stage 3, the Bench run: playing here and scoring (ADR 152); see CONTEXT.md."""

from voicewell.bench.stage3_bench_run.measures import (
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
from voicewell.bench.stage3_bench_run.played_here import Played, played_here

__all__ = [
    "COST",
    "HEADLINE",
    "TRANSLATION_CEILING",
    "TRANSLATION_CLOSENESS",
    "TRANSLATION_TRUE_WORDS",
    "ClipResult",
    "Found",
    "Measure",
    "NamesFound",
    "NotScored",
    "Played",
    "ScenarioResult",
    "held_to_a_limit",
    "played_here",
    "unmarked",
]
