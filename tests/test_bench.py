"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf
faked (ADR 70)."""

from dataclasses import replace
from functools import partial
from pathlib import Path

import numpy as np

from voicewell.bench import (
    TYPICAL_TABLE,
    FakeHomeShelf,
    Ready,
    SourcePerson,
    Stopped,
    Turn,
    Word,
    open_test_clip_set,
    remake_test_clip_set,
)


def stretch_of(speech: np.ndarray, from_s: float, to_s: float) -> np.ndarray:
    """The stretch of a 16 kHz `speech` between two of its moments."""
    return speech[round(from_s * 16_000) : round(to_s * 16_000)]


def source_meetings() -> list[SourcePerson]:
    """Ten people from five meetings, two each, every one taking a 2-second turn of two words every 4 seconds."""
    people = []
    for number in range(10):
        speech = np.random.default_rng(number).normal(0, 0.1, 16_000 * 40).astype(np.float32)
        turns = tuple(
            Turn(start, start + 2.0, (Word("hello", start, start + 0.8), Word("there", start + 1.0, start + 1.8)))
            for start in range(0, 36, 4)
        )
        people.append(
            SourcePerson(
                f"person-{number}",
                f"meeting-{number // 2}",
                turns,
                partial(stretch_of, speech),
            )
        )
    return people


# A tiny Typical table, quick to compose: one Test clip of 10 seconds in a room with little echo, from the meetings above.
TINY_TABLE = replace(
    TYPICAL_TABLE,
    clips=1,
    clip_seconds=10.0,
    reverberation_seconds=(0.1, 0.15),
    source_meetings=tuple(f"meeting-{number}" for number in range(5)),
)


class TestTheTestClipSet:
    def test_the_bench_stops_when_the_recipes_no_longer_match_the_stored_set(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf()
        made = remake_test_clip_set([TINY_TABLE], source_meetings(), shelf, tmp_path / "remaking machine")

        outcome = open_test_clip_set(
            [replace(TINY_TABLE, seed=TINY_TABLE.seed + 1)], made, shelf, tmp_path / "bench machine"
        )

        assert isinstance(outcome, Stopped)
        assert "Typical table" in outcome.reason

    def test_a_machine_without_the_source_meetings_fetches_the_set_and_plays_its_own_copy(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf()
        made = remake_test_clip_set([TINY_TABLE], source_meetings(), shelf, tmp_path / "remaking machine")

        fetched = open_test_clip_set([TINY_TABLE], made, shelf, tmp_path / "fresh machine")
        offline = open_test_clip_set([TINY_TABLE], made, FakeHomeShelf(), tmp_path / "fresh machine")

        assert isinstance(fetched, Ready)
        assert isinstance(offline, Ready)
        assert [clip.name for clip in offline.test_clips] == ["typical-table-1"]
        assert offline.test_clips == fetched.test_clips
        for clip in offline.test_clips:
            # The first Phone is on the clip's own clock and records all 10 seconds at 48 kHz (ADR 67).
            assert len(clip.phones[0].audio()) == 480_000

    def test_remaking_the_set_from_the_same_recipes_and_source_meetings_makes_the_same_set(
        self, tmp_path: Path
    ) -> None:
        first = remake_test_clip_set([TINY_TABLE], source_meetings(), FakeHomeShelf(), tmp_path / "first")
        second = remake_test_clip_set([TINY_TABLE], source_meetings(), FakeHomeShelf(), tmp_path / "second")

        assert first == second
