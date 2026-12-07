"""Recorded hearings: replaying a Test clip from its hearing, the Hearings shelf, translating, and remaking hearings on
one rented GPU (ADR 156); see CONTEXT.md. What other Bench folders may use; `run.py` is `scripts/bench
remake-hearings` and `hear.py` the GPU's half."""

from voicewell.bench.hearings.hearings_shelf import HearingsShelf, KeptHearing
from voicewell.bench.hearings.replaying import (
    BENCH,
    DOLLARS_AN_HOUR_ALLOWED,
    ROOM_PHONES,
    Here,
    PlayedBack,
    Unheard,
    replay,
    the_runs_group,
)
from voicewell.bench.hearings.translating import (
    AS_HEARD,
    KOREAN,
    AsHeard,
    Translated,
    Translating,
    TranslatingWithReferences,
    Unanswered,
    check,
    with_references,
)

__all__ = [
    "AS_HEARD",
    "BENCH",
    "DOLLARS_AN_HOUR_ALLOWED",
    "KOREAN",
    "ROOM_PHONES",
    "AsHeard",
    "HearingsShelf",
    "Here",
    "KeptHearing",
    "PlayedBack",
    "Translated",
    "Translating",
    "TranslatingWithReferences",
    "Unanswered",
    "Unheard",
    "check",
    "replay",
    "the_runs_group",
    "with_references",
]
