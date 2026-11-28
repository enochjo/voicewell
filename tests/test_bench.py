"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf
faked (ADR 70)."""

from dataclasses import replace
from functools import partial
from pathlib import Path

import numpy as np

from voicewell.bench import (
    NOISY_ROOM,
    SCENARIOS,
    TYPICAL_TABLE,
    FakeHomeShelf,
    Ready,
    Recipe,
    SourcePerson,
    Stopped,
    TestClip as Clip,
    Turn,
    Word,
    open_test_clip_set,
    remake_test_clip_set,
)


def stretch_of(speech: np.ndarray, from_s: float, to_s: float) -> np.ndarray:
    """The stretch of a 16 kHz `speech` between two of its moments."""
    return speech[round(from_s * 16_000) : round(to_s * 16_000)]


def source_meetings() -> list[SourcePerson]:
    """Twenty people from ten meetings, two each, every one taking a 2-second turn of two words every 4 seconds and
    laughing once."""
    people = []
    for number in range(20):
        speech = np.random.default_rng(number).normal(0, 0.1, 16_000 * 40).astype(np.float32)
        turns = tuple(
            Turn(
                start,
                start + 2.0,
                (Word(f"person-{number}-said", start, start + 0.8), Word("there", start + 1.0, start + 1.8)),
            )
            for start in range(0, 36, 4)
        )
        people.append(
            SourcePerson(
                f"person-{number}",
                f"meeting-{number // 2}",
                turns,
                ((37.0, 38.5),),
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
    source_meetings=tuple(f"meeting-{number}" for number in range(10)),
)


def heard_while_the_table_is_quiet(clip: Clip) -> float:
    """How loud the first Phone is, as RMS of its 16-bit samples, wherever nobody at the table talks by the Answer
    key, leaving each turn's echo half a second to die away."""
    audio = clip.phones[0].audio().astype(float)
    quiet = np.ones(len(audio), dtype=bool)
    for line in clip.answer_key:
        quiet[round(line.start_s * 48_000) : round((line.end_s + 0.5) * 48_000)] = False
    return float(np.sqrt(np.mean(audio[quiet] ** 2)))


def tiny(recipe: Recipe) -> Recipe:
    """`recipe` quick to compose: one Test clip of 10 seconds for 4 people, from the meetings above."""
    return replace(recipe, clips=1, clip_seconds=10.0, people=(4, 4), source_meetings=TINY_TABLE.source_meetings)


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


class TestTheScenarios:
    def test_remaking_the_set_composes_test_clips_for_each_of_the_six_scenarios(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf()
        made = remake_test_clip_set([tiny(recipe) for recipe in SCENARIOS], source_meetings(), shelf, tmp_path / "m")

        opened = open_test_clip_set([tiny(recipe) for recipe in SCENARIOS], made, shelf, tmp_path / "m")

        assert isinstance(opened, Ready)
        assert [(clip.scenario, clip.name) for clip in opened.test_clips] == [
            ("Typical table", "typical-table-1"),
            ("Talking over each other", "talking-over-each-other-1"),
            ("Big table", "big-table-1"),
            ("No Phone nearby", "no-phone-nearby-1"),
            ("Noisy room", "noisy-room-1"),
            ("Echoey room", "echoey-room-1"),
        ]

    def test_other_tables_chatter_in_the_noisy_room_and_are_left_out_of_its_answer_keys(self, tmp_path: Path) -> None:
        scenarios = [tiny(TYPICAL_TABLE), tiny(NOISY_ROOM)]
        shelf = FakeHomeShelf()
        made = remake_test_clip_set(scenarios, source_meetings(), shelf, tmp_path / "m")

        opened = open_test_clip_set(scenarios, made, shelf, tmp_path / "m")

        assert isinstance(opened, Ready)
        typical, noisy = opened.test_clips
        # Each clip's loudest Phone is brought to the same level, so the two can be compared.
        assert heard_while_the_table_is_quiet(noisy) > 3 * heard_while_the_table_is_quiet(typical)
        # Only the table's 4 people speak in the Answer key, each their own words.
        assert len({line.speaker for line in noisy.answer_key}) <= 4
        for line in noisy.answer_key:
            assert {word.text for word in line.words} == {f"{line.speaker}-said", "there"}
