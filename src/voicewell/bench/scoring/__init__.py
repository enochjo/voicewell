"""The Bench run's scoring: playing here and the Measures (ADR 156); see CONTEXT.md. What other Bench folders may use;
`run.py` is `scripts/bench`."""

from voicewell.bench.scoring.measures import (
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
    "ScenarioResult",
    "held_to_a_limit",
    "unmarked",
]
