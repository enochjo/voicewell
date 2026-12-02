"""Remaking the Test clip set (ADRs 22, 64, 67): composing every Scenario's Test clips from the Source meetings, in a
simulated room heard by simulated Phones, and keeping them as the set Replaying opens. It is here, outside Replaying,
so a change to composing changes no side's label (ADR 72): it can only move a score through a new set's fingerprint.
"""

from collections.abc import Sequence
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.test_clip_set import Recipe, keep_test_clip_set
from voicewell.bench.test_clip_set_remaking.composing import compose
from voicewell.bench.test_clip_set_remaking.definitions import SOURCE_RATE, SourcePerson, Turn

__all__ = ["SOURCE_RATE", "SourcePerson", "Turn", "remake_test_clip_set"]


def remake_test_clip_set(
    scenarios: Sequence[Recipe], sources: list[SourcePerson], shelf: HomeShelf, local_copies: Path
) -> str:
    """Composes every Test clip of `scenarios` from `sources` and keeps the set as `keep_test_clip_set` keeps it,
    returning its fingerprint. The same recipes and Source meetings make the same set on the same machine (ADR 22)."""
    return keep_test_clip_set(scenarios, lambda recipe, seed: compose(recipe, seed, sources), shelf, local_copies)
