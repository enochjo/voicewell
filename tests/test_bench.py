"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf,
RunPod and the clock faked, and the Listener's fake hearing a script the test writes on the GPUs the Bench rents
(ADR 150)."""

import asyncio
import contextlib
import itertools
import json
import multiprocessing
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import pytest

# The Bench's interface offers its commands with their outside systems handed in (see `voicewell.bench`): a run on the
# Mac, started from its surroundings, and the GPU end of every job it sends a rented GPU, so these tests enter where
# its commands do.
from voicewell.bench import (
    BUILDS,
    NOISY_ROOM,
    OWNERS_LIMITS,
    SCENARIOS,
    TALKING_OVER_EACH_OTHER,
    TYPICAL_TABLE,
    CheckedOut,
    Commit,
    FakeHomeShelf,
    FakeSurroundings,
    GpuRenting,
    HearingsShelf,
    KeptHearing,
    Limits,
    Mac,
    Recipe,
    Report,
    SourcePerson,
    Stopped,
    TestClip as Clip,
    ToPlay,
    Turn,
    Word,
    on_a_rented_gpu,
    open_test_clip_set,
    remake_test_clip_set,
    start_a_bench_run,
    start_a_quick_look,
    try_install,
)
from voicewell.clock import Clock
from voicewell.clock.fake import SteppedClock
from voicewell.hearing import Listener
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.renting import SESSION, BenchJob, Card
from voicewell.renting.runpod.fake import FakeRunPod, NeverEnds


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


def tiny(recipe: Recipe) -> Recipe:
    """`recipe` quick to compose: one Test clip of 10 seconds for 4 people heard by one Phone, from the meetings
    above."""
    return replace(
        recipe, clips=1, clip_seconds=10.0, people=(4, 4), phones=(1, 1), source_meetings=TINY_TABLE.source_meetings
    )


# The Card RunPod offers unless a test says otherwise, within the Bench's Price limit: 1 cent a minute.
A4000 = Card("NVIDIA RTX A4000", Decimal("0.60"))


def set_made(
    scenarios: Sequence[Recipe], people: list[SourcePerson], tmp_path: Path, shelf: FakeHomeShelf | None = None
) -> tuple[FakeHomeShelf, str]:
    """The Home shelf, by default a new one, and the fingerprint of the Test clip set of `scenarios` made there from
    `people`, on the test's remaking machine."""
    shelf = shelf or FakeHomeShelf(SteppedClock())
    return shelf, remake_test_clip_set(scenarios, people, shelf, tmp_path / "remaking machine")


def results_of(ran: Report | Stopped) -> tuple[dict[str, Any], str]:
    """The results file and the summary of the Bench run or Quick look that `ran`, which ended in a Report."""
    assert isinstance(ran, Report), ran
    return json.loads((ran.folder / "results.json").read_text()), ran.summary


def a_bench_folder(tmp_path: Path) -> Path:
    """A Mac's Bench folder of its own for one run: the stepped clock names every run alike, so each run of a test
    gets one, numbered."""
    every_run = tmp_path / "bench"
    return every_run / str(len(list(every_run.glob("*"))) if every_run.exists() else 0)


def bench_run(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
    here: Commit | None = None,
    main: Commit | CheckedOut | None = None,
    branch: str | None = None,
    open_branches: Sequence[str] | None = None,
    owner: Callable[[str], bool] = lambda question: False,
    limits: Limits = OWNERS_LIMITS,
    bench: Path | None = None,
    card_kind: str | None = None,
    main_gained: Sequence[str] = (),
    with_main: bool = False,
    holds_mains_latest: bool = True,
) -> Report | Stopped:
    """What a full Bench run ends in, started by the Bench command on `branch`, by default main, or "try-it" when
    `main` is given, of `scenarios` in the set `made` on `shelf`: its own commit `here`, beside main's latest commit
    `main` on a branch, each this checkout's code by default, while `open_branches` are open, by default main and the
    branch, main having gained the commits titled `main_gained` since main's commit, and this run's checkout holding
    main's latest commit unless `holds_mains_latest` says not; asked for the kind of Card named `card_kind` if any, and
    to play main too if `with_main`; its runs kept in the Mac's Bench folder `bench`, by default one of its own.
    Stale Recorded hearings are remade on GPUs rented from `runpod`, on its clock, asking `owner` for a yes when a
    remake's quote doesn't fit `limits`; by default no one is at the keyboard."""
    branch = branch or ("main" if main is None else "try-it")
    surroundings = FakeSurroundings(
        shelf, branch, here or Commit(), main or Commit(), open_branches, owner, main_gained, holds_mains_latest
    )
    mac = Mac(shelf, bench or a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
    to_play = ToPlay(scenarios, made, card_kind, with_main)
    return start_a_bench_run(mac, GpuRenting(runpod, {}, limits), to_play, surroundings)


class TestTheTestClipSet:
    def test_a_bench_run_on_a_set_made_from_other_recipes_than_the_code_has_plays_and_rents_nothing_and_says_how_to_put_it_right(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY_TABLE], source_meetings(), tmp_path)
        runpod = FakeRunPod([A4000], SteppedClock())

        outcome = bench_run(shelf, made, [replace(TINY_TABLE, seed=TINY_TABLE.seed + 1)], tmp_path, runpod)

        assert outcome == Stopped(
            f"The Test clip set {made[:8]} was made from other recipes than the code's for Typical table, so nothing "
            "was played. Either remake the set with scripts/bench remake and record its fingerprint as "
            "TEST_CLIP_SET, or put the recipes back."
        )
        assert runpod.ended == {}
        assert list(tmp_path.rglob("results.json")) == []


class TestTheScenarios:
    def test_remaking_the_set_composes_test_clips_for_each_of_the_six_scenarios(self, tmp_path: Path) -> None:
        scenarios = [tiny(recipe) for recipe in SCENARIOS]
        shelf, made = set_made(scenarios, source_meetings(), tmp_path)

        opened = open_test_clip_set(scenarios, made, shelf, tmp_path / "remaking machine")

        assert not isinstance(opened, Stopped), opened
        assert [(clip.scenario, clip.name) for clip in opened.test_clips()] == [
            ("Typical table", "typical-table-1"),
            ("Talking over each other", "talking-over-each-other-1"),
            ("Big table", "big-table-1"),
            ("No Phone nearby", "no-phone-nearby-1"),
            ("Noisy room", "noisy-room-1"),
            ("Echoey room", "echoey-room-1"),
        ]


# Four people from one meeting, each taking one 5-second turn: four words, half a second each, from a second into it,
# then a pause, and a fifth word at 4 seconds. Their turns are 1 second apart in the meeting.
SAID_IN_THE_MEETING = {
    "ann": "apple banana cherry damson elder",
    "bob": "fig grape hazel iris juniper",
    "cy": "kiwi lemon mango nutmeg olive",
    "dee": "peach quince radish sage thyme",
}


def table_of() -> list[SourcePerson]:
    """The people of `SAID_IN_THE_MEETING`, each saying their words in one turn of their own, as above."""
    people = []
    for number, (person, words) in enumerate(SAID_IN_THE_MEETING.items()):
        seconds = max(30, 6 * len(SAID_IN_THE_MEETING))
        speech = np.random.default_rng(number).normal(0, 0.1, 16_000 * seconds).astype(np.float32)
        start = 6.0 * number
        offsets = (1.0, 1.5, 2.0, 2.5, 4.0)
        turn = Turn(
            start,
            start + 5.0,
            tuple(
                Word(word, start + offset, start + offset + WORD_SECONDS)
                for word, offset in zip(words.split(), offsets, strict=True)
            ),
        )
        people.append(SourcePerson(person, "meeting-a", (turn,), (), partial(stretch_of, speech)))
    return people


# The four people around a table with two Phones, never talking over each other, so their four turns of 20 words fill
# the first 33 seconds of a 42-second clip. The room hums as loudly as they talk, so the Listener's fake hears a word
# wherever its script puts one; no Phone taps in late or misses audio.
TABLE_OF_FOUR = replace(
    TYPICAL_TABLE,
    clips=1,
    clip_seconds=42.0,
    source_meetings=("meeting-a",),
    people=(4, 4),
    phones=(2, 2),
    overlap_share=(0.0, 0.0),
    backchannel_share=0.0,
    reverberation_seconds=(0.1, 0.15),
    room_noise_db=(0.0, 0.0),
    late_phones_share=0.0,
    gap_share=0.0,
)
# The table of four in an 18-second clip, quicker to compose and hear, for tests of what is kept, replayed and remade
# rather than of each measure: its first two people take their turns, ten words in the first 15 seconds.
SHORT_TABLE_OF_FOUR = replace(TABLE_OF_FOUR, clip_seconds=18.0)
# The table of four, quick to compose from the twenty people above, with its two Phones, for tests of who rents what
# rather than what is heard. Its rooms echo a little longer than the tiny table's, which every room drawn for it can
# then give.
TINY_TABLE_OF_FOUR = replace(tiny(TABLE_OF_FOUR), clip_seconds=5.0, phones=(2, 2), reverberation_seconds=(0.3, 0.4))


# A new speech model build, as a branch might try.
MODEL_2 = ("speech model 2", "diarizer 1")

# How a rented GPU has a Listener hear a Test clip, given how to name the Phone a window is of.
type Hearing = Callable[[Clip], Listener]


def heard_as_said(clip: Clip, phone: str | None = None) -> list[Said]:
    """A script in which the Phone named `phone`, or every Phone of `clip` when none is given, hears every word of
    `clip`'s Answer key, from whoever said it, when they said it, every word as loud as the next on every Phone."""
    phones = [phone] if phone else list(clip.phones)
    return [
        Said(line.speaker, word.start_s, word.text, heard_by=dict.fromkeys(phones, 0.1))
        for line in clip.answer_key
        for word in line.words
    ]


def nothing(clip: Clip) -> list[Said]:
    """A script in which no Phone of `clip` hears anything."""
    return []


def hearing(script: Callable[[Clip], list[Said]], builds: tuple[str, ...] = BUILDS) -> Hearing:
    """The Listener's fake of `builds`, hearing each Test clip as `script` has it."""
    return lambda clip: FakeListener(script(clip), builds)


# The Listener's fake of `BUILDS`, hearing every word of each Test clip as it was said.
hears_every_word = hearing(heard_as_said)


def rented_gpus(
    shelf: FakeHomeShelf,
    scenarios: Sequence[Recipe],
    branchs: Hearing,
    cards: Sequence[Card] = (A4000,),
    clock: SteppedClock | None = None,
    mains: Hearing | None = None,
    branch: str = "try-it",
) -> FakeRunPod:
    """RunPod offering `cards`, on `clock`, by default a new one, whose GPUs remake the Recorded hearings asked for,
    keeping them on `shelf`, each Test clip of `scenarios` heard as its side's code hears it: the branch named
    `branch`'s by `branchs`, and main's by `mains`, by default as the branch's."""
    runpod = FakeRunPod(list(cards), clock or SteppedClock())
    runpod.runs_commands_as(on_a_rented_gpu(scenarios, shelf, {"main": mains or branchs, branch: branchs}))
    return runpod


def played_from(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    builds: tuple[str, ...] = BUILDS,
    branch: str = "main",
    open_branches: tuple[str, ...] = ("main",),
    clock: SteppedClock | None = None,
    script: Callable[[Clip], list[Said]] = nothing,
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Bench run of `scenarios` in the set `made`, on a machine of its own,
    on `branch`, beside main when it isn't main, while `open_branches` are open, at the time on `clock`, from the
    Recorded hearings on `shelf` that the Listener's fake of `builds` would make, remaking stale ones on GPUs whose
    Listener's fake of `builds` hears `script`. Each run is kept apart, and ends every GPU it rents."""
    runpod = rented_gpus(shelf, scenarios, hearing(script, builds), clock=clock, branch=branch)
    ran = bench_run(
        shelf, made, scenarios, tmp_path, runpod, Commit(builds), branch=branch, open_branches=open_branches
    )
    assert runpod.running == {}
    return results_of(ran)


def recorded(
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    script: Callable[[Clip], list[Said]],
    builds: tuple[str, ...] = BUILDS,
    shelf: FakeHomeShelf | None = None,
) -> tuple[FakeHomeShelf, str]:
    """The Home shelf, by default a new one, and the fingerprint of the set made there of `scenarios` from the table
    of four, once a Bench run has remade every Test clip's Recorded hearing on a rented GPU, heard by the Listener's
    fake of `builds` hearing `script`."""
    shelf, made = set_made(scenarios, table_of(), tmp_path, shelf)
    played_from(shelf, made, scenarios, tmp_path, builds, script=script)
    return shelf, made


def played(
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    script: Callable[[Clip], list[Said]],
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Bench run of `scenarios`, made from the table of four, each Test clip
    played from a Recorded hearing remade on a rented GPU by the Listener's fake hearing it as `script` has it."""
    shelf, made = set_made(scenarios, table_of(), tmp_path)
    return played_from(shelf, made, scenarios, tmp_path, script=script)


# The Recorded hearings kept on the Home shelf are the state the Bench leaves its fake shelf in, which a test may check
# (CODING_STANDARDS.md, Tests), through the Hearings shelf, as the Bench sees them.
def hearings_on(shelf: FakeHomeShelf) -> list[KeptHearing]:
    """Every Recorded hearing kept on `shelf`."""
    hearings = HearingsShelf(shelf)
    return [kept for way in hearings.ways_kept() for kept in hearings.kept_of(way)]


class TestScoring:
    def test_a_transcript_with_one_word_of_twenty_credited_to_the_wrong_person_scores_a_tcpwer_of_10_percent_and_a_greedy_tcorc_wer_of_0(
        self, tmp_path: Path
    ) -> None:
        # Bob's last word, after his pause, is heard as Ann's: missed from Bob and extra for Ann, 2 wrong of 20 said;
        # whoever said it, every word is right, so all 10% is the wrong person.
        def bobs_last_word_as_anns(clip: Clip) -> list[Said]:
            return [replace(said, speaker="ann") if said.words == "juniper" else said for said in heard_as_said(clip)]

        results, _ = played([TABLE_OF_FOUR], tmp_path, bobs_last_word_as_anns)

        (clip,) = results["scenarios"][0]["test_clips"]
        assert (clip["tcpwer"], clip["greedy_tcorc_wer"], clip["wrong_person"]) == (0.1, 0.0, 0.1)
        assert (clip["missed_words"], clip["extra_words"], clip["misheard_words"]) == (1, 1, 0)

    def test_overheard_copies_are_counted_per_scenario_and_shown_beside_the_headline_without_a_mark(
        self, tmp_path: Path
    ) -> None:
        # In each of two clips the first Phone alone hears the table, and the second hears someone who isn't at the
        # table repeat the last word of each of the first three turns as it is said, then say four words nobody said:
        # 3 Overheard copies a clip, 6 in the Scenario; the words nobody said are extra, but not copies. The first Phone
        # also credits the clip's last word to the first speaker: extra, and said by someone else then, but kept only
        # once, so not a copy. Of each clip's 20 words said, 3 are Overheard copies.
        def three_copies_and_a_word_to_the_wrong_person(clip: Clip) -> list[Said]:
            *heard, last_word = heard_as_said(clip, phone="phone-1")
            first, second, third, _ = clip.answer_key
            return [
                *heard,
                replace(last_word, speaker=first.speaker),
                *(
                    Said(
                        "nobody",
                        turn.words[-1].start_s,
                        f"{turn.words[-1].text} oak pine elm yew",
                        heard_by={"phone-2": 0.1},
                    )
                    for turn in (first, second, third)
                ),
            ]

        results, summary = played(
            [replace(TABLE_OF_FOUR, clips=2)], tmp_path, three_copies_and_a_word_to_the_wrong_person
        )

        (scenario,) = results["scenarios"]
        assert [clip["overheard_copy_words"] for clip in scenario["test_clips"]] == [3, 3]
        assert (scenario["overheard_copy_words"], scenario["overheard_copies"]) == (6, 0.15)
        # Beside the headline, with no mark of a limit passed or broken.
        (line,) = [
            line for line in summary.splitlines() if line.startswith("- Typical table: ") and "of words wrong" in line
        ]
        assert "% of words wrong, over 2 Test clips, with 6 Overheard copies. " in line

    def test_words_taken_from_a_phone_where_their_speaker_rose_less_far_above_its_own_noise_count_as_wrong_phone_choices(
        self, tmp_path: Path
    ) -> None:
        # The same quiet room played twice, its Phones each with a hiss of its own. This seed puts the first Phone
        # nearer Ann, so it hears her louder, but its hiss is far louder too: she rises about 3 dB above it there and
        # about 19 dB above the second Phone's quiet hiss. Ann sits still, so the second Phone heard her best all
        # through. Only her five words of the twenty said are heard, from the first Phone in one run and from the
        # second in the other: none are wrong Phone choices from the second, and all from the first, but for her first
        # word, which the session hears from the second Phone as she starts talking, where the fake hears nothing.
        hissing_phones = replace(TABLE_OF_FOUR, seed=0, room_noise_db=(-60.0, -60.0), phone_hiss_dbfs=(-45.0, -15.0))

        def anns_words_from(phone: str) -> Callable[[Clip], list[Said]]:
            return lambda clip: [said for said in heard_as_said(clip, phone) if said.speaker == "ann"]

        runs = [
            played([hissing_phones], tmp_path / f"phone {phone}", anns_words_from(phone))
            for phone in ("phone-1", "phone-2")
        ]

        scenarios = [results["scenarios"][0] for results, _ in runs]
        clips = [scenario["test_clips"][0] for scenario in scenarios]
        assert [(clip["wrong_phone_words"], clip["wrong_phone"]) for clip in clips] == [(4, 0.2), (0, 0.0)]
        assert [scenario["wrong_phone"] for scenario in scenarios] == [0.2, 0.0]
        assert all(
            "taken from a Phone other than the one that heard its speaker best" in summary for _, summary in runs
        )

    def test_speed_is_the_median_and_90th_percentile_delay_to_final_of_the_words_the_headline_counts_as_right(
        self, tmp_path: Path
    ) -> None:
        # Each word becomes final at the beat, every 2 s, whose Grid run heard it in the middle of its 4-second window,
        # 1 to 2.5 s after it ends. The four slowest, 2.5 s each, are misheard, leaving six right words 1 s late, four
        # 1.5 s late and six 2 s late.
        misheard = {"damson": "dragon", "grape": "grope", "nutmeg": "notmeg", "quince": "quincy"}

        def slowest_misheard(clip: Clip) -> list[Said]:
            return [
                replace(said, misheard_by=dict.fromkeys(said.heard_by, misheard[said.words]))
                if said.words in misheard
                else said
                for said in heard_as_said(clip)
            ]

        results, _ = played([TABLE_OF_FOUR], tmp_path, slowest_misheard)

        (scenario,) = results["scenarios"]
        (clip,) = scenario["test_clips"]
        assert (clip["misheard_words"], clip["speed_median_s"], clip["speed_90th_percentile_s"]) == (4, 1.5, 2.0)
        assert (scenario["speed_median_s"], scenario["speed_90th_percentile_s"]) == (1.5, 2.0)


class TestTheScoreboard:
    def test_the_results_file_holds_every_scenarios_score_and_every_clips_and_the_summary_has_no_average_across_them(
        self, tmp_path: Path
    ) -> None:
        # The Typical table's first clip is heard perfectly and its second not at all; Talking over each other's one
        # clip is heard perfectly.
        typical = replace(TABLE_OF_FOUR, clips=2)
        talking = replace(TABLE_OF_FOUR, scenario=TALKING_OVER_EACH_OTHER.scenario, seed=TALKING_OVER_EACH_OTHER.seed)

        def heard(clip: Clip) -> list[Said]:
            return [] if clip.name == "typical-table-2" else heard_as_said(clip)

        results, summary = played([typical, talking], tmp_path, heard)

        assert [
            (
                scenario["scenario"],
                scenario["tcpwer"],
                [(clip["name"], clip["tcpwer"]) for clip in scenario["test_clips"]],
            )
            for scenario in results["scenarios"]
        ] == [
            ("Typical table", 0.5, [("typical-table-1", 0.0), ("typical-table-2", 1.0)]),
            ("Talking over each other", 0.0, [("talking-over-each-other-1", 0.0)]),
        ]
        # Every measure, per Scenario and per clip. The first clip's words become final 1 to 2.5 s after they end;
        # the second has no right words, so no speed. Both Phones hear every word, and each is taken from the Phone
        # that heard its speaker best. The Listener's fake's GPU, on an NVIDIA RTX A4000 at $0.60 an hour, is kept half
        # busy by 10 Phones, so a room of 10 costs $0.30 an hour.
        typical_table, _ = results["scenarios"]
        assert {name: value for name, value in typical_table.items() if name != "test_clips"} == {
            "scenario": "Typical table",
            "tcpwer": 0.5,
            "greedy_tcorc_wer": 0.5,
            "wrong_person": 0.0,
            "missed": 0.5,
            "extra": 0.0,
            "misheard": 0.0,
            "overheard_copies": 0.0,
            "wrong_phone": 0.0,
            "speed_median_s": 1.75,
            "speed_90th_percentile_s": 2.5,
            "dollars_an_hour_for_a_room": pytest.approx(0.30),
            "overheard_copy_words": 0,
        }
        assert typical_table["test_clips"][1] == {
            "name": "typical-table-2",
            "tcpwer": 1.0,
            "greedy_tcorc_wer": 1.0,
            "wrong_person": 0.0,
            "missed": 1.0,
            "extra": 0.0,
            "misheard": 0.0,
            "overheard_copies": 0.0,
            "wrong_phone": 0.0,
            "speed_median_s": None,
            "speed_90th_percentile_s": None,
            "dollars_an_hour_for_a_room": pytest.approx(0.30),
            "words_said": 20,
            "wrong_words": 20,
            "missed_words": 20,
            "extra_words": 0,
            "misheard_words": 0,
            "overheard_copy_words": 0,
            "wrong_phone_words": 0,
            "largest_place_gap_samples": 0,
            "place_gap_warning": False,
            "card": "NVIDIA RTX A4000",
        }
        assert "Typical table: 50.0% of words wrong" in summary
        assert (
            "50.0% wrong whoever said them (greedy tcORC-WER), 0.0% credited to the wrong person; 50.0% missed, 0.0% extra "
            "(0.0% Overheard copies), 0.0% misheard; 0.0% taken from a Phone other than the one that heard its speaker best. "
            "Words became final typically 1.75 s after being said, and the slowest "
            "one in ten 2.50 s after" in summary
        )
        assert "Talking over each other: 0.0% of words wrong" in summary
        # No average across Scenarios, which would be 25%.
        assert "25.0% of words wrong" not in summary


class TestCostPerHour:
    def test_each_scenario_shows_the_cost_per_hour_for_10_phones_from_the_gpus_price_and_how_much_of_it_the_hearing_used(
        self, tmp_path: Path
    ) -> None:
        # The Listener's fake's GPU, on an NVIDIA RTX A4000 at $0.60 an hour, works 0.05 s for each second of a Phone's
        # audio: 10 Phones keep it half busy, so a room of 10 costs $0.30 an hour.
        results, summary = played([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        (scenario,) = results["scenarios"]
        (clip,) = scenario["test_clips"]
        assert (round(clip["dollars_an_hour_for_a_room"], 4), clip["card"]) == (0.30, "NVIDIA RTX A4000")
        assert round(scenario["dollars_an_hour_for_a_room"], 4) == 0.30
        assert "- Typical table: $0.30 an hour for 10 Phones, worked out on an NVIDIA RTX A4000." in summary


# A dearer Card within the Bench's Price limit, and one a cent an hour above it.
L4 = Card("NVIDIA L4", Decimal("0.80"))
OVER_THE_LIMIT = Card("NVIDIA H100 80GB HBM3", OWNERS_LIMITS.price + Decimal("0.01"))


def compared(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    branchs_builds: tuple[str, ...] = BUILDS,
    branchs_script: Callable[[Clip], list[Said]] = nothing,
    mains_script: Callable[[Clip], list[Said]] = nothing,
) -> tuple[dict[str, Any], str, FakeRunPod]:
    """The results file and the summary of a Bench run of `scenarios` in the set `made` on the branch "try-it",
    compared with main, each played on a machine of its own from the Recorded hearings on `shelf` that the Listener's
    fake of its builds would make: main's `BUILDS`, the branch's `branchs_builds`. Stale hearings are remade on GPUs
    whose Listener's fake hears `mains_script` for main and `branchs_script` for the branch; and RunPod, once every
    GPU it rented has ended."""
    runpod = rented_gpus(shelf, scenarios, hearing(branchs_script, branchs_builds), mains=hearing(mains_script))
    ran = bench_run(shelf, made, scenarios, tmp_path, runpod, Commit(branchs_builds), branch="try-it")
    assert runpod.running == {}
    return *results_of(ran), runpod


def let_go_of_every_hearing(shelf: FakeHomeShelf) -> None:
    """Lets go of every Recorded hearing kept on `shelf`."""
    hearings = HearingsShelf(shelf)
    for way in hearings.ways_kept():
        hearings.let_go(way)


# Reaches inside the kept hearings, through Hearing's interface, because nothing at the seam makes a hearing whose
# Phone was placed differently while its audio stays the same: remaking the Test clip set changes both. This stands in
# for a hearing kept by an older Bench that placed Phones another way.
def with_phone_moved(shelf: FakeHomeShelf, phone: str, samples: int) -> None:
    """Moves every place kept for the Phone named `phone` by `samples` in each Recorded hearing on `shelf`, which is
    kept in its place, as a hearing made at other places is."""
    moved = []
    for kept in hearings_on(shelf):
        hearing = kept.read()
        beats = tuple(
            replace(beat, place=beat.place + samples) if beat.phone == phone else beat for beat in hearing.beats
        )
        moved.append((replace(hearing, beats=beats), kept.heard_on()))
    let_go_of_every_hearing(shelf)
    for hearing, heard_on in moved:
        HearingsShelf(shelf).keep(hearing, heard_on)


class TestRecordedHearings:
    def test_a_recorded_hearing_whose_places_are_within_the_place_limit_replays_and_one_a_sample_beyond_it_is_remade(
        self, tmp_path: Path
    ) -> None:
        # The place limit is a tuned value, open to change with measurements (ADR 141), so it is read from the results
        # file the first run keeps.
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        first, _ = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, script=heard_as_said)
        limit = first["place_limit_samples"]
        with_phone_moved(shelf, phone="phone-2", samples=limit)

        within, within_summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)
        with_phone_moved(shelf, phone="phone-2", samples=1)
        beyond, beyond_summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, script=heard_as_said)

        # At the limit it replays, recording the gap and warning past half the limit, with the Card that heard it,
        # and rents nothing.
        (clip,) = within["scenarios"][0]["test_clips"]
        assert (clip["tcpwer"], clip["largest_place_gap_samples"], clip["place_gap_warning"]) == (0.0, limit, True)
        assert clip["card"] == "NVIDIA RTX A4000"
        assert within["not_scored"] == []
        assert within["remake"] is None
        assert "Remade" not in within_summary
        # A sample beyond refuses the whole clip, which is remade on a rented GPU, every Phone in it, and scored.
        (clip,) = beyond["scenarios"][0]["test_clips"]
        assert (clip["tcpwer"], clip["largest_place_gap_samples"]) == (0.0, 0)
        assert "Remade 1 of 1 Test clips on 1 rented GPU" in beyond_summary

    def test_a_stale_test_clip_is_remade_on_a_rented_gpu_kept_on_the_home_shelf_and_scored_with_what_it_cost(
        self, tmp_path: Path
    ) -> None:
        # A new model build, and then new audio, each make the clip's hearing stale.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        quieter_room = replace(SHORT_TABLE_OF_FOUR, room_noise_db=(-1.0, -1.0))
        _, remade = set_made([quieter_room], table_of(), tmp_path, shelf)
        before = hearings_on(shelf)

        new_build, summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, MODEL_2, script=heard_as_said)
        new_audio, _ = played_from(shelf, remade, [quieter_room], tmp_path, script=heard_as_said)

        # Each is heard afresh on the rented Card, kept on the Home shelf beside the hearing it replaces, and scored.
        for results in (new_build, new_audio):
            (clip,) = results["scenarios"][0]["test_clips"]
            assert (clip["name"], clip["tcpwer"], clip["card"]) == ("typical-table-1", 0.0, "NVIDIA RTX A4000")
            assert results["not_scored"] == []
            # The GPU ran a minute at $0.60 an hour.
            remake = results["remake"]
            assert (remake["test_clips_remade"], remake["test_clips"], remake["gpus"], remake["cost_dollars"]) == (
                1,
                1,
                1,
                "0.01",
            )
            assert remake["stopped_at_its_quote"] is False
        assert len(hearings_on(shelf)) == len(before) + 2
        assert set(before) < set(hearings_on(shelf))
        assert "Remade 1 of 1 Test clips on 1 rented GPU, about $0.01 by price × time." in summary

    def test_a_remake_keeps_one_hearing_for_each_way_of_hearing_and_card_and_never_a_duplicate(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)

        # Main and a branch on the same model builds both find the clip unheard, so one remake hears it twice on the
        # A4000, once by each side's code on a GPU of its own, alike.
        same_way, _, _ = compared(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, branchs_script=heard_as_said, mains_script=heard_as_said
        )
        once = hearings_on(shelf)
        # A branch with a new model build hears it a way of its own.
        compared(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, MODEL_2, heard_as_said, heard_as_said)
        twice = hearings_on(shelf)

        # A run asking for hearings made on an L4 hears it again there, beside the A4000's, and a second such run
        # finds it kept.
        runpod = rented_gpus(shelf, [SHORT_TABLE_OF_FOUR], hears_every_word, (A4000, L4))
        on_an_l4 = []
        for _ in range(2):
            run = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, card_kind=L4.name)
            assert isinstance(run, Report), run
            on_an_l4.append(run)
        thrice = hearings_on(shelf)

        assert same_way["remake"]["gpus"] == 2
        assert len(once) == 1
        assert len(twice) == 2
        assert set(once) < set(twice)
        assert len({kept.way for kept in twice}) == 2
        assert [kept.heard_on().card.name for kept in twice] == ["NVIDIA RTX A4000"] * 2
        assert ["Remade" in run.summary for run in on_an_l4] == [True, False]
        assert len(thrice) == 3
        assert set(twice) < set(thrice)
        assert len({kept.way for kept in thrice}) == 2
        assert sorted(kept.heard_on().card.name for kept in thrice) == [
            "NVIDIA L4",
            "NVIDIA RTX A4000",
            "NVIDIA RTX A4000",
        ]
        assert runpod.running == {}

    def test_a_branchs_remade_hearings_never_overwrite_mains_on_the_home_shelf(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        mains = hearings_on(shelf)

        # A branch with a new model build remakes its hearings, on a Card that hears nothing.
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, builds=MODEL_2)

        assert set(mains) <= set(hearings_on(shelf))
        results, summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)
        (clip,) = results["scenarios"][0]["test_clips"]
        assert clip["tcpwer"] == 0.0
        assert "Remade" not in summary


class TestRemaking:
    def test_up_to_4_gpus_on_the_cheapest_cards_under_the_price_limit_share_a_remake_going_ahead_on_fewer_if_fewer_are_free(
        self, tmp_path: Path
    ) -> None:
        four_clips = replace(TINY_TABLE_OF_FOUR, clips=4)
        shelf, made = set_made([four_clips], source_meetings(), tmp_path)

        def remade_on(*free: tuple[Card, int]) -> tuple[dict[str, Any], list[Card]]:
            """The results file of a Bench run on a fresh Home shelf holding the set, with only `free` GPUs of each
            Card under the Price limit free and any number above it, and the Card of each GPU it rented."""
            fresh = FakeHomeShelf(SteppedClock())
            for name, content in shelf.files.items():
                fresh.put(name, content)
            runpod = rented_gpus(fresh, [four_clips], hears_every_word, [OVER_THE_LIMIT, *(card for card, _ in free)])
            for card, gpus in free:
                runpod.has_free(card, gpus)
            results, _ = results_of(bench_run(fresh, made, [four_clips], tmp_path, runpod))
            assert runpod.running == {}
            return results, list(runpod.ended.values())

        four_free, four_rented = remade_on((L4, 5), (A4000, 4))
        two_free, two_rented = remade_on((L4, 1), (A4000, 1))

        assert four_rented == [A4000] * 4
        assert sorted(card.name for card in two_rented) == ["NVIDIA L4", "NVIDIA RTX A4000"]
        for results in (four_free, two_free):
            assert results["not_scored"] == []
            assert len(results["scenarios"][0]["test_clips"]) == 4
            assert results["remake"]["test_clips_remade"] == 4
        assert (four_free["remake"]["gpus"], two_free["remake"]["gpus"]) == (4, 2)

    def test_every_gpu_is_ended_when_a_remake_fails_partway_and_the_clips_it_finished_are_kept(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY_TABLE_OF_FOUR, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)

        # One GPU hears the first clip and the other fails on the second, each after a minute at $0.60 an hour.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-2":
                raise RuntimeError("the GPU ran out of memory")
            return hears_every_word(clip)

        runpod = rented_gpus(shelf, [two_clips], listener_for)
        outcome = bench_run(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(outcome, Stopped)
        assert "the GPU ran out of memory" in outcome.reason
        assert "about $0.02 spent by price × time" in outcome.reason
        assert runpod.running == {}
        # A stopped run's result doesn't say which clips' hearings it kept, so the kept hearing is read through
        # Hearing's interface to see that it is the finished clip's, heard on the A4000.
        (kept,) = hearings_on(shelf)
        assert kept.heard_on().card.name == "NVIDIA RTX A4000"

    def test_a_gpu_whose_runpod_log_cant_be_read_is_still_ended_and_the_runs_results_say_its_runpod_log_wasnt_kept(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY_TABLE_OF_FOUR, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [two_clips], hears_every_word)
        # RunPod won't give the second GPU's Runpod log, as when its logs request fails or times out.
        runpod.cant_read_runpod_log("gpu-2")
        scoreboard = bench_run(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(scoreboard, Report), scoreboard
        results, summary = results_of(scoreboard)
        assert runpod.running == {}
        assert set(runpod.ended) == {"gpu-1", "gpu-2"}
        assert (scoreboard.folder / "gpu-1.runpod.log").exists()
        assert not (scoreboard.folder / "gpu-2.runpod.log").exists()
        assert results["remake"]["runpod_logs_not_kept"] == ["gpu-2"]
        assert "The Runpod log of gpu-2 couldn't be kept" in summary

    def test_a_remake_that_reaches_its_quote_from_each_gpus_rental_ends_every_gpu_keeps_its_finished_clips_and_names_the_rest_unscored(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(SHORT_TABLE_OF_FOUR, clips=2)
        shelf, made = set_made([two_clips], table_of(), tmp_path)

        # The first GPU rented never finishes the first clip; the second hears the second. RunPod takes a minute to
        # answer each rental, billing from the ask.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-1":
                raise NeverEnds
            return hears_every_word(clip)

        runpod = rented_gpus(shelf, [two_clips], listener_for)
        runpod.answers_rentals_after(60)
        results, summary = results_of(bench_run(shelf, made, [two_clips], tmp_path, runpod))

        # The finished clip is scored; the other is named, unscored.
        assert runpod.running == {}
        assert [clip["name"] for clip in results["scenarios"][0]["test_clips"]] == ["typical-table-2"]
        (unheard,) = results["not_scored"]
        assert unheard["name"] == "typical-table-1"
        assert "quote" in unheard["why"]
        # It wants remaking, not fixing: only a Transcript that couldn't be scored is marked a Bench bug.
        assert unheard["bench_bug"] is False
        remake = results["remake"]
        assert (remake["test_clips_remade"], remake["test_clips"], remake["stopped_at_its_quote"]) == (1, 2, True)
        # What RunPod billed, counted from when each GPU was asked for, stays within the quote the run reports.
        spent = sum(asyncio.run(runpod.spent(gpu)) for gpu in runpod.ended)
        assert spent <= Decimal(remake["quote_dollars"])
        assert f"stopping at its ${remake['quote_dollars']} quote." in summary
        assert "Remade 1 of 2 Test clips on 2 rented GPUs" in summary
        assert "Not scored on main: typical-table-1" in summary

    def test_a_second_bench_run_remaking_at_the_same_time_leaves_the_first_runs_gpu_running(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        runpod = FakeRunPod([A4000], SteppedClock())
        commands = itertools.count()
        running_once_the_second_run_ended: list[str] = []
        second_runs: list[Report | Stopped] = []

        # While the first run's GPU hears its clip, a second run, on a branch with a new model build, remakes its own.
        def hear(sent: Mapping[str, bytes], secrets: Mapping[str, str]) -> str | None:
            builds = BUILDS if next(commands) == 0 else MODEL_2
            if builds == BUILDS:
                second = tmp_path / "second"
                second_runs.append(bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], second, runpod, Commit(MODEL_2)))
                running_once_the_second_run_ended.extend(runpod.running)
            return on_a_rented_gpu([SHORT_TABLE_OF_FOUR], shelf, {"main": hearing(nothing, builds)})(sent, secrets)

        runpod.runs_commands_as(hear)
        first = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)

        assert isinstance(first, Report), first
        assert [type(run) for run in second_runs] == [Report]
        assert running_once_the_second_run_ended == ["gpu-1"]
        assert runpod.running == {}

    def test_a_remake_first_ends_any_bench_gpu_left_running_by_an_earlier_run_and_leaves_sessions_gpus_alone(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        runpod = rented_gpus(shelf, [SHORT_TABLE_OF_FOUR], hears_every_word)
        # An earlier run was killed outright while its GPU worked, and a session is live.
        asyncio.run(runpod.rent(A4000, BenchJob("killed")))
        session = asyncio.run(runpod.rent(H100, SESSION))

        outcome = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)

        assert isinstance(outcome, Report), outcome
        assert list(runpod.running) == [session]


@contextlib.contextmanager
def ctrl_c_at_the_keyboard() -> Iterator[None]:
    """While it lasts, Ctrl-C stops what runs as it does at the keyboard, by raising KeyboardInterrupt."""
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, before)


class TestStoppingARun:
    def test_a_bench_run_stopped_by_ctrl_c_while_its_gpus_work_ends_every_gpu_it_rented(self, tmp_path: Path) -> None:
        two_clips = replace(SHORT_TABLE_OF_FOUR, clips=2)
        shelf, made = set_made([two_clips], table_of(), tmp_path)
        runpod = FakeRunPod([A4000], SteppedClock())

        # While both rented GPUs work, the owner presses Ctrl-C, and neither GPU's work ever ends on its own.
        def stopped_while_working(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            if len(runpod.running) == 2 and not runpod.ended:
                os.kill(os.getpid(), signal.SIGINT)
            raise NeverEnds

        runpod.runs_commands_as(stopped_while_working)

        with ctrl_c_at_the_keyboard(), pytest.raises(KeyboardInterrupt):
            bench_run(shelf, made, [two_clips], tmp_path, runpod)

        assert runpod.running == {}
        assert set(runpod.ended) == {"gpu-1", "gpu-2"}


# A Card far dearer than the Bench's Price limit, $100 a minute, so any remake on it, however its quote is tuned, is
# quoted past the Rental limit, and twice past the Day limit.
B200 = Card("NVIDIA B200", Decimal("6000.00"))
# The owner's limits with the Price limit raised to the B200's price, so the Bench may rent one.
LIMITS_FOR_THE_B200 = replace(OWNERS_LIMITS, price=B200.dollars_per_hour)
# A Card a session's GPU runs on, above the Bench's Price limit: $3 an hour.
H100 = Card("NVIDIA H100 80GB HBM3", Decimal("3.00"))


class Owner:
    """The owner at the keyboard, who answers every question put to them with `says`, as `asked` remembers."""

    def __init__(self, says: bool) -> None:
        self.says = says
        self.asked: list[str] = []

    def __call__(self, question: str) -> bool:
        self.asked.append(question)
        return self.says


class TestTheOwnersLimits:
    def test_a_remake_quoted_over_the_5_dollar_rental_limit_rents_nothing_without_the_owners_yes(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        runpod = rented_gpus(shelf, [SHORT_TABLE_OF_FOUR], hears_every_word, (B200,))
        no = Owner(says=False)

        declined = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, owner=no, limits=LIMITS_FOR_THE_B200)

        assert isinstance(declined, Stopped)
        assert "typical-table-1" in declined.reason
        assert "$5 Rental limit" in declined.reason
        (question,) = no.asked
        assert "$5 Rental limit" in question
        # Nothing was rented, so nothing was charged.
        assert asyncio.run(runpod.charged_today()) == 0
        # With the owner's yes, it rents and the clip is scored.
        yes = Owner(says=True)
        _, summary = results_of(
            bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, owner=yes, limits=LIMITS_FOR_THE_B200)
        )
        assert "Remade 1 of 1 Test clips on 1 rented GPU" in summary
        assert runpod.running == {}

    def test_a_remake_that_would_take_todays_charges_past_the_10_dollar_day_limit_rents_nothing_without_the_owners_yes(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        runpod = rented_gpus(shelf, [SHORT_TABLE_OF_FOUR], hears_every_word)
        # A session has run 3 hours 20 minutes today on a $3 Card: $10 charged, so any remake would pass the limit.
        session = asyncio.run(runpod.rent(H100, SESSION))
        asyncio.run(runpod.clock.sleep(200 * 60))
        charged = asyncio.run(runpod.charged_today())
        no = Owner(says=False)

        outcome = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, owner=no)

        assert isinstance(outcome, Stopped)
        assert "$10 Day limit" in outcome.reason
        (question,) = no.asked
        assert "$10 Day limit" in question
        # Nothing more was rented: only the session runs on.
        assert asyncio.run(runpod.charged_today()) == charged
        assert list(runpod.running) == [session]

    def test_what_a_remake_cost_is_its_price_by_its_time_and_counts_towards_the_day_limit_before_runpod_bills_it(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        # RunPod posts nothing more today, and every GPU's command runs until its time is up.
        runpod = FakeRunPod([B200], SteppedClock())
        runpod.posts_billing_no_further()

        def never_ends(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            raise NeverEnds

        runpod.runs_commands_as(never_ends)
        no = Owner(says=False)

        first = bench_run(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, owner=Owner(says=True), limits=LIMITS_FOR_THE_B200
        )
        second = bench_run(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, Commit(MODEL_2), owner=no, limits=LIMITS_FOR_THE_B200
        )

        # The first GPU ran its whole quote, which RunPod hasn't billed yet.
        results, summary = results_of(first)
        remake = results["remake"]
        assert remake["cost_dollars"] == remake["quote_dollars"]
        assert remake["runpod_billed_dollars_so_far"] == "0.00"
        assert (
            f"Remade 0 of 1 Test clips on 1 rented GPU, about ${remake['cost_dollars']} by price × time, stopping at "
            f"its ${remake['quote_dollars']} quote." in summary
        )
        # With what that cost, another remake like it passes the $10 Day limit, though RunPod has charged nothing
        # today, so the owner is asked.
        assert isinstance(second, Stopped)
        (question,) = no.asked
        assert "$10 Day limit" in question


def install_trial(
    runpod: FakeRunPod,
    shelf: FakeHomeShelf,
    tmp_path: Path,
    owner: Callable[[str], bool] = lambda question: False,
    rental_limit: Decimal = OWNERS_LIMITS.rental,
) -> bool:
    """Whether an Install trial on GPUs rented from `runpod`, on its clock, keeping its rental's record on `shelf`
    within the owner's limits, its Rental limit `rental_limit`, asking `owner` for a yes when its quote doesn't fit
    them, succeeded; its logs kept in the Mac's Bench folder `tmp_path`. By default no one is at the keyboard."""
    mac = Mac(shelf, tmp_path, tmp_path / "bench machine", runpod.clock)
    renting = GpuRenting(runpod, {"HF_TOKEN": "the owner's key"}, replace(OWNERS_LIMITS, rental=rental_limit))
    return try_install(mac, renting, owner)


def fails_with(failure: Exception, _files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> str:
    """A GPU's command that raises `failure`."""
    raise failure


class TestTheInstallTrial:
    def test_an_install_trial_past_the_rental_and_day_limits_rents_nothing_without_the_owners_yes_and_only_within_the_price_limit(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        runpod = FakeRunPod([H100, A4000], SteppedClock())
        # A session has run 3 hours 20 minutes today on a $3 Card: $10 charged, so any trial would pass the Day limit;
        # and a Rental limit of 10 cents is passed too.
        asyncio.run(runpod.rent(H100, SESSION))
        asyncio.run(runpod.clock.sleep(200 * 60))
        no = Owner(says=False)

        assert not install_trial(runpod, shelf, tmp_path, no, Decimal("0.10"))

        (question,) = no.asked
        assert re.match(
            r"An Install trial is quoted at \$\d+\.\d\d on a GPU on the cheapest Card, a NVIDIA RTX A4000, over the \$0\.10 "
            r"Rental limit, and which with the \$10\.00 RunPod has charged the account today passes the \$10 Day limit",
            question,
        ), question
        assert runpod.running == {"gpu-1": H100}
        assert runpod.ended == {}
        # With the owner's yes it rents, on the A4000 alone: the H100 is above the Price limit.
        assert install_trial(runpod, shelf, tmp_path, lambda _: True, Decimal("0.10"))
        assert runpod.running == {"gpu-1": H100}
        assert runpod.ended == {"gpu-2": A4000}

    @pytest.mark.parametrize(
        ("on_the_gpu", "succeeded", "said", "gpu_log_holds"),
        [
            (lambda _files, _secrets: "both models loaded\n", True, "both models loaded", "both models loaded\n"),
            (
                partial(fails_with, RuntimeError("PyTorch sees no GPU")),
                False,
                "RuntimeError: PyTorch sees no GPU",
                "PyTorch sees no GPU",
            ),
            (partial(fails_with, NeverEnds()), False, "The trial didn't finish within ", ""),
        ],
        ids=["succeeds", "fails", "runs out of time"],
    )
    def test_an_install_trials_gpu_is_always_ended_and_its_logs_kept_in_a_folder_of_its_own(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        on_the_gpu: Callable[[Mapping[str, bytes], Mapping[str, str]], str],
        succeeded: bool,
        said: str,
        gpu_log_holds: str,
    ) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        runpod.has_runpod_log("gpu-1", "System: started the container\n")
        runpod.runs_commands_as(on_the_gpu)

        assert install_trial(runpod, FakeHomeShelf(SteppedClock()), tmp_path) == succeeded

        assert runpod.running == {}
        assert list(runpod.ended) == ["gpu-1"]
        # Its own folder, apart from the runs folder, named for when it ran.
        folder = tmp_path / "install-trials" / "2026-01-01-000000"
        assert (folder / "gpu-1.runpod.log").read_text() == "System: started the container\n"
        assert gpu_log_holds in (folder / "gpu-1.log").read_text()
        printed = capsys.readouterr().out
        assert said in printed
        assert "Ended GPU gpu-1 after " in printed
        assert f"Each GPU's logs are kept in {folder}." in printed

    def test_an_install_trial_stopped_by_ctrl_c_while_its_gpu_works_ends_it_and_names_its_logs_and_any_runpod_log_not_kept(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        runpod.cant_read_runpod_log("gpu-1")

        # While the trial's GPU works, the owner presses Ctrl-C.
        def stopped_while_working(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            os.kill(os.getpid(), signal.SIGINT)
            raise NeverEnds

        runpod.runs_commands_as(stopped_while_working)

        with ctrl_c_at_the_keyboard(), pytest.raises(KeyboardInterrupt):
            install_trial(runpod, FakeHomeShelf(SteppedClock()), tmp_path)

        assert runpod.running == {}
        assert list(runpod.ended) == ["gpu-1"]
        folder = tmp_path / "install-trials" / "2026-01-01-000000"
        assert (
            f"Stopped, and its GPU ended. Each GPU's logs are kept in {folder}. The Runpod log of gpu-1 couldn't be "
            "kept: RunPod didn't give it before the GPU was ended, or it couldn't be saved on this machine."
        ) in capsys.readouterr().out

    def test_a_remake_leaves_a_live_install_trials_gpu_alone_and_ends_it_once_the_trial_could_no_longer_hold_it(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        runpod = FakeRunPod([A4000], SteppedClock())
        remakes: list[Report | Stopped] = []
        running_after_each_remake: list[list[str]] = []

        # While the trial's GPU works, a remake runs beside it. Then the trial hangs as one killed outright would,
        # never ending its GPU, for 6 hours, far past any time limit a trial is held to, and another remake, of a new
        # model build, runs.
        def trial() -> None:
            for builds in (BUILDS, MODEL_2):
                if builds == MODEL_2:
                    asyncio.run(runpod.clock.sleep(6 * 60 * 60))
                runs_here = tmp_path / str(builds)
                remakes.append(bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], runs_here, runpod, Commit(builds)))
                running_after_each_remake.append(list(runpod.running))

        def each_remakes(clip: Clip) -> Listener:
            return FakeListener([], MODEL_2 if remakes else BUILDS)

        runpod.runs_commands_as(on_a_rented_gpu([SHORT_TABLE_OF_FOUR], shelf, {"main": each_remakes}, trial))
        runpod.has_runpod_log("gpu-1", "Container: the trial hung\n")

        install_trial(runpod, shelf, tmp_path)

        assert [type(remake) for remake in remakes] == [Report, Report]
        beside, later = remakes
        assert isinstance(later, Report)
        # The remake beside the live trial left its GPU running; the later one ended it, keeping its Runpod log.
        assert running_after_each_remake == [["gpu-1"], []]
        assert (later.folder / "left-over-gpu-1.runpod.log").read_text() == "Container: the trial hung\n"
        assert runpod.running == {}


class TestComparingWithMain:
    def test_a_branch_that_changes_nothing_shows_no_real_move(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        results, summary, _ = compared(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)

        # Both sides replay main's hearing, every word right, so every clip's difference is none.
        (scenario,) = results["comparison"]["scenarios"]
        assert scenario["tcpwer"] == {"main": 0.0, "branch": 0.0, "difference": 0.0, "range": [0.0, 0.0], "real": False}
        assert not scenario["speed_median_s"]["real"]
        assert not scenario["speed_90th_percentile_s"]["real"]
        assert results["remake"] is None
        assert "Better beyond what the Test clips can tell apart: nothing." in summary
        assert "Worse beyond what the Test clips can tell apart: nothing." in summary
        assert "- Typical table: 0.0% of words wrong, as on main" in summary

    def test_a_branch_that_makes_one_scenario_clearly_worse_marks_that_move_real_and_the_summary_lists_it_with_what_stayed_within_and_the_warnings(
        self, tmp_path: Path
    ) -> None:
        # Main hears every word. The branch's new model build misses the last 2 words of the Noisy room's first clip
        # and the last 4 of its second, 10% and 20% of their 20 words, and hears them as quickly. The Home shelf is
        # past 15 GB.
        noisy = replace(TABLE_OF_FOUR, scenario=NOISY_ROOM.scenario, seed=NOISY_ROOM.seed, clips=2)
        missed = {"noisy-room-1": 2, "noisy-room-2": 4}

        def misses_in_the_noisy_room(clip: Clip) -> list[Said]:
            said = heard_as_said(clip)
            return said[: len(said) - missed.get(clip.name, 0)]

        shelf, made = set_made([noisy], table_of(), tmp_path)
        shelf.elsewhere_bytes = 16_000_000_000
        results, summary, _ = compared(shelf, made, [noisy], tmp_path, MODEL_2, misses_in_the_noisy_room, heard_as_said)

        (noisy_room,) = results["comparison"]["scenarios"]
        assert noisy_room["test_clips"] == 2
        assert noisy_room["tcpwer"]["real"]
        assert noisy_room["tcpwer"]["range"] == [0.1, 0.2]
        assert not noisy_room["speed_90th_percentile_s"]["real"]
        assert noisy_room["differences_by_test_clip"]["noisy-room-2"]["tcpwer"] == 0.2
        # The other numbers have no mark.
        assert "real" not in noisy_room["missed"]
        assert (
            "Worse beyond what the Test clips can tell apart:\n\n- Noisy room: 15.0% of words wrong, up from 0.0% on "
            "main (+15.0 points; 95% range +10.0 to +20.0 points)" in summary
        )
        assert "Better beyond what the Test clips can tell apart: nothing." in summary
        assert "Within what the Test clips can tell apart:\n\n- Noisy room: words became final typically" in summary
        assert "- Noisy room: the slowest one word in ten became final 2.50 s after being said, as on main" in summary
        assert "15.0% missed against 0.0%" in summary
        assert "Warnings:\n\n- The Home shelf holds 16.0 GB, past 15 GB" in summary

    def test_clips_refused_on_either_side_are_remade_in_one_rental_each_by_its_own_sides_code(
        self, tmp_path: Path
    ) -> None:
        # Neither side has a Recorded hearing yet. Main's code hears every word; the branch's hears none.
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)

        results, summary, runpod = compared(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, MODEL_2, mains_script=heard_as_said
        )

        (scenario,) = results["comparison"]["scenarios"]
        assert (scenario["tcpwer"]["main"], scenario["tcpwer"]["branch"]) == (0.0, 1.0)
        # Each side's clip on a GPU of its own, a minute each at $0.60 an hour.
        assert asyncio.run(runpod.spent("gpu-1")) == asyncio.run(runpod.spent("gpu-2")) == Decimal("0.01")
        assert set(runpod.ended) == {"gpu-1", "gpu-2"}
        assert {key: results["remake"][key] for key in ("test_clips_remade", "test_clips", "gpus", "cost_dollars")} == {
            "test_clips_remade": 1,
            "test_clips": 1,
            "gpus": 2,
            "cost_dollars": "0.02",
        }
        # Main's side of the one rental, in the branch's format.
        assert results["main"]["remake"] == results["remake"]
        assert (
            "Remade on 2 rented GPUs the Recorded hearings of 1 of 1 Test clips for try-it and 1 for main, about "
            "$0.02 by price × time." in summary
        )


# This code's own checkout, which every checkout a test edits is copied from.
THIS_CHECKOUT = Path(__file__).parents[1]


def checkout_in(folder: Path) -> Path:
    """`folder`, made the first time it is asked for: a copy of this code, its Python project, lock file and source
    as a Bench run plays them, for a test that edits it."""
    if not folder.exists():
        folder.mkdir(parents=True)
        for name in ("pyproject.toml", "uv.lock"):
            shutil.copy(THIS_CHECKOUT / name, folder / name)
        shutil.copytree(THIS_CHECKOUT / "src", folder / "src", ignore=shutil.ignore_patterns("__pycache__"))
    return folder


def mains_checkout(tmp_path: Path) -> Path:
    """Main's checkout, shared by a test's runs, for a test that edits main's code."""
    return checkout_in(tmp_path / "main's code")


def edit(checkout: Path, name: str) -> None:
    """Edits the file `name` in `checkout`, as a change that moves nothing it does would."""
    with (checkout / name).open("r+") as file:
        file.seek(0, 2)
        file.write("\n# edited\n")


# The Mac's Bench folder, in a test's folder, of the runs that see each other's: they take turns on one machine and
# keep their results there, so main's kept scores are found. Every other run gets a Bench folder of its own.
ONE_MACHINE = "one machine"


class TestMainsCodeOlderThanTheBranchs:
    def test_a_measure_main_doesnt_have_yet_shows_as_a_dash_with_a_note_and_the_rest_compare_as_usual_from_its_answer_or_its_kept_scores_of_any_age(
        self, tmp_path: Path
    ) -> None:
        # Main hears every word; the branch's new model build misses the last 2 of each clip's.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)
        hearings = hearings_on(shelf)
        runpod = FakeRunPod([A4000], SteppedClock())
        branch = changed_branch(tmp_path)

        # First from main's own answer, then from the results file that run kept.
        runs = [beside_main(shelf, made, tmp_path, runpod, branch, MODEL_2, mains_lacking=("greedy_tcorc_wer",))]
        runs.append(beside_main(shelf, made, tmp_path, runpod, branch, MODEL_2))

        for (results_file, said), mains_scores in zip(runs, ["played", "reused"], strict=True):
            # Main's code doesn't have greedy tcORC-WER yet; everything else is compared as usual.
            assert results_file["main"]["scores"] == mains_scores
            assert "main doesn't measure greedy tcORC-WER yet; its column shows —" in said
            assert "wrong whoever said them (greedy tcORC-WER) against —" in said
            assert "20.0% missed against 0.0%" in said
            assert "- Typical table: 20.0% of words wrong, up from 0.0% on main" in said
            (scenario,) = results_file["comparison"]["scenarios"]
            assert scenario["tcpwer"]["main"] == 0.0
            assert scenario["greedy_tcorc_wer"]["main"] is None
            # The results file holds the same gap on main's side.
            (mains,) = results_file["main"]["scenarios"]
            assert mains["greedy_tcorc_wer"] is None
            assert [clip["greedy_tcorc_wer"] for clip in mains["test_clips"]] == [None]
            assert results_file["main"]["not_measured"] == ["greedy_tcorc_wer"]
            assert results_file["scenarios"][0]["greedy_tcorc_wer"] is not None
            # Nothing was remade or rented for it.
            assert results_file["remake"] is None
        assert runpod.ended == {}
        assert hearings_on(shelf) == hearings


DAY = 24 * 60 * 60


class TestHomeShelfHousekeeping:
    def test_hearings_no_open_branch_has_needed_for_30_days_are_deleted_and_an_open_branchs_are_kept(
        self, tmp_path: Path
    ) -> None:
        days = SteppedClock()
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said, shelf=FakeHomeShelf(days))
        mains = hearings_on(shelf)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said, builds=MODEL_2, shelf=shelf)
        both = ("main", "try-model-2")
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, open_branches=both, clock=days)
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, MODEL_2, "try-model-2", both, days)

        # 31 days on, the branch is still open and not played since: its hearings stay.
        asyncio.run(days.sleep(31 * DAY))
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, open_branches=both, clock=days)
        assert len(hearings_on(shelf)) == 2
        # Then it closes. 29 days after a run last saw it open, its hearings stay; 31 days after, they go, and
        # main's stay and still play.
        asyncio.run(days.sleep(29 * DAY))
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, clock=days)
        assert len(hearings_on(shelf)) == 2
        asyncio.run(days.sleep(2 * DAY))
        results, summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, clock=days)
        assert hearings_on(shelf) == mains
        assert len(results["hearing_versions_deleted"]) == 1
        assert "Deleted 1 version of Recorded hearings" in summary
        (clip,) = results["scenarios"][0]["test_clips"]
        assert clip["tcpwer"] == 0.0


# A file every replay loads, which the branch "try-it" changes.
LOADED = "src/voicewell/bench/replaying/scoring/__init__.py"


def changed_branch(tmp_path: Path) -> Path:
    """The checkout of the branch "try-it", which changes a file every replay loads."""
    checkout = checkout_in(tmp_path / "try-it's code")
    if (checkout / LOADED).read_text().endswith("# edited\n"):
        return checkout
    edit(checkout, LOADED)
    return checkout


def beside_main(
    shelf: FakeHomeShelf,
    made: str,
    tmp_path: Path,
    runpod: FakeRunPod,
    checkout: Path | None = None,
    builds: tuple[str, ...] = BUILDS,
    mains_lacking: Sequence[str] = (),
    scenarios: Sequence[Recipe] = (SHORT_TABLE_OF_FOUR,),
    branch: str = "try-it",
    main_gained: Sequence[str] = (),
    mains_builds: tuple[str, ...] = BUILDS,
    with_main: bool = False,
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a run of `scenarios`, by default the table of four, on `branch`, by default
    "try-it", of `checkout`, by default `changed_branch`, its side played from the Recorded hearings the Listener's
    fake of `builds` would make, compared with main's checkout, whose Listener's models are at `mains_builds`,
    answering lacking the measures named in `mains_lacking` when it plays, main having gained the commits titled
    `main_gained` since main's commit, main played too if `with_main`, a second after the test's last, on the machine
    `ONE_MACHINE`, remaking stale hearings on GPUs rented from `runpod`."""
    asyncio.run(runpod.clock.sleep(1))
    here = Commit(builds, checkout or changed_branch(tmp_path))
    main = Commit(mains_builds, mains_checkout(tmp_path), mains_lacking)
    ran = bench_run(
        shelf,
        made,
        scenarios,
        tmp_path,
        runpod,
        here,
        main,
        branch,
        bench=tmp_path / ONE_MACHINE,
        main_gained=main_gained,
        with_main=with_main,
    )
    return results_of(ran)


def on_main(
    shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod, holds_mains_latest: bool = True
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a run of the table of four on main, from a checkout holding main's latest
    commit unless `holds_mains_latest` says not, a second after the test's last, on the machine `ONE_MACHINE`,
    remaking stale hearings on GPUs rented from `runpod`."""
    asyncio.run(runpod.clock.sleep(1))
    ran = bench_run(
        shelf,
        made,
        [SHORT_TABLE_OF_FOUR],
        tmp_path,
        runpod,
        bench=tmp_path / ONE_MACHINE,
        holds_mains_latest=holds_mains_latest,
    )
    return results_of(ran)


# Where a results file says which layout it is written in.
LAYOUT = "layout"


def written_in_an_older_layout(bench: Path) -> None:
    """Rewrites each results file kept in the Mac's Bench folder `bench` as one written in an older layout: the same,
    with a layout number before any the Bench writes now. Nothing at the seam writes a results file as older code did,
    so this stands in for one kept on the Mac before."""
    for results_file in (bench / "runs").glob("*/results.json"):
        results = json.loads(results_file.read_text())
        results[LAYOUT] -= 1
        results_file.write_text(json.dumps(results, indent=1))


def written_by_code_with_other_measures(bench: Path) -> None:
    """Rewrites each results file kept in the Mac's Bench folder `bench` as code with other measures would have written
    it in this layout: the same, without greedy tcORC-WER anywhere, and with a measure the Bench no longer has,
    "retired_measure", in each clip's results. Nothing at the seam plays code with other measures, so this stands in
    for a results file kept by such code."""

    def without(written: object) -> object:
        match written:
            case dict() if "words_said" in written:
                kept = {key: value for key, value in written.items() if key != "greedy_tcorc_wer"}
                return kept | {"retired_measure": 0.5}
            case dict():
                return {key: without(value) for key, value in written.items() if key != "greedy_tcorc_wer"}
            case list():
                return [without(value) for value in written if value != "greedy_tcorc_wer"]
            case _:
                return written

    for results_file in (bench / "runs").glob("*/results.json"):
        results_file.write_text(json.dumps(without(json.loads(results_file.read_text())), indent=1))


# What a summary's first line says when a branch's run played main for want of a usable main result.
NO_MAIN_RESULT = "Main was played: no earlier full run on this Mac played main's code."
IN_AN_OLDER_LAYOUT = (
    "Main was played: main's newest result is in an older layout of the results file, which is no longer read."
)
ON_ANOTHER_SET = "Main was played: main's newest result was played on another Test clip set."
MADE_WITH_OTHER_MEASURES = (
    "Main was played: main's newest result was made by code with other Measures than this code's, so it isn't read."
)
# What a run on main's summary's first line says when its checkout isn't main's latest commit on GitHub.
NOT_MAINS_LATEST = (
    "This run isn't kept as main's newest result: this checkout isn't main's latest commit on GitHub, as it has "
    "commits or edits main doesn't."
)
# Main's commit, as the Surroundings' fake names it.
MAINS_COMMIT = "main's commit"


class TestMainsNewestResult:
    def test_a_branch_run_plays_only_the_branch_against_mains_newest_result_naming_its_commit_and_the_commits_since(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        # No GPU is offered, so a side with no Recorded hearing kept couldn't be played.
        runpod = FakeRunPod([], SteppedClock())
        first, _ = on_main(shelf, made, tmp_path, runpod)

        # Main's code is now at a model build with no Recorded hearing, which it couldn't play.
        gained = ["Hear with speech model 2", "Tidy the Front desk"]
        second, summary = beside_main(shelf, made, tmp_path, runpod, mains_builds=MODEL_2, main_gained=gained)

        assert first["scores"] == "played"
        assert (second["main"]["scores"], second["scores"]) == ("reused", "played")
        assert second["main"]["played_with"]["commit"] == MAINS_COMMIT
        assert second["main"]["scenarios"] == first["scenarios"]
        assert second["comparison"]["scenarios"][0]["tcpwer"]["main"] == 0.0
        assert (
            f"Main's scores are main's newest result, played from {MAINS_COMMIT}; main has gained 2 commits since:\n\n"
            "- Hear with speech model 2\n- Tidy the Front desk\n" in summary
        )
        assert "Main was played" not in summary
        assert runpod.ended == {}

    def test_a_branch_run_against_mains_latest_commit_says_main_has_gained_nothing_since(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        on_main(shelf, made, tmp_path, runpod)

        _, summary = beside_main(shelf, made, tmp_path, runpod)

        assert f"Main's scores are main's newest result, played from {MAINS_COMMIT}, main's latest commit." in summary

    def test_with_no_main_result_a_branch_run_plays_main_says_why_first_and_keeps_it_for_the_next_run(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())

        first, first_summary = beside_main(shelf, made, tmp_path, runpod)
        second, second_summary = beside_main(shelf, made, tmp_path, runpod)

        assert (first["main"]["scores"], first["scores"]) == ("played", "played")
        assert first_summary.startswith(f"{NO_MAIN_RESULT}\n\n# The Bench on try-it against main, ")
        assert second["main"]["scores"] == "reused"
        assert second["main"]["scenarios"] == first["main"]["scenarios"]
        assert not second_summary.startswith("Main was played")
        assert runpod.ended == {}

    def test_mains_newest_result_in_an_older_layout_isnt_read_so_main_is_played_and_the_summary_says_why_first(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        first, _ = beside_main(shelf, made, tmp_path, runpod)

        written_in_an_older_layout(tmp_path / ONE_MACHINE)
        second, second_summary = beside_main(shelf, made, tmp_path, runpod)
        third, third_summary = beside_main(shelf, made, tmp_path, runpod)

        assert second["main"]["scores"] == "played"
        assert second_summary.startswith(f"{IN_AN_OLDER_LAYOUT}\n\n")
        assert second["main"]["scenarios"] == first["main"]["scenarios"]
        # The second run's results file is in this layout, so the next run reuses it and has nothing to explain.
        assert third["main"]["scores"] == "reused"
        assert not third_summary.startswith("Main was played")

    def test_mains_newest_result_made_by_code_with_other_measures_isnt_read_so_main_is_played_once_and_says_why_first(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        first, _ = beside_main(shelf, made, tmp_path, runpod)

        written_by_code_with_other_measures(tmp_path / ONE_MACHINE)
        second, second_summary = beside_main(shelf, made, tmp_path, runpod)
        third, third_summary = beside_main(shelf, made, tmp_path, runpod)

        assert second["main"]["scores"] == "played"
        assert second_summary.startswith(f"{MADE_WITH_OTHER_MEASURES}\n\n")
        assert second["main"]["scenarios"] == first["main"]["scenarios"]
        # The second run's results file holds this code's Measures, so the next run reuses it.
        assert third["main"]["scores"] == "reused"
        assert not third_summary.startswith("Main was played")

    def test_a_branch_run_that_reused_mains_newest_result_is_never_itself_taken_as_mains_newest_result(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        on_main(shelf, made, tmp_path, runpod)
        reused, _ = beside_main(shelf, made, tmp_path, runpod)

        # The run on main that played main's code is gone; only the branch run that reused its result is left.
        (mains_run,) = [
            folder for folder in (tmp_path / ONE_MACHINE / "runs").iterdir() if folder.name.endswith("-main")
        ]
        shutil.rmtree(mains_run)
        later, summary = beside_main(shelf, made, tmp_path, runpod)

        assert reused["main"]["scores"] == "reused"
        assert later["main"]["scores"] == "played"
        assert summary.startswith(f"{NO_MAIN_RESULT}\n\n")

    def test_mains_newest_result_on_another_test_clip_set_isnt_used_so_main_is_played_and_the_summary_says_why_first(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        other = replace(SHORT_TABLE_OF_FOUR, seed=SHORT_TABLE_OF_FOUR.seed + 1)
        _, other_made = recorded([other], tmp_path, heard_as_said, shelf=shelf)
        runpod = FakeRunPod([A4000], SteppedClock())
        beside_main(shelf, made, tmp_path, runpod)

        results, summary = beside_main(shelf, other_made, tmp_path, runpod, scenarios=[other])

        assert results["main"]["scores"] == "played"
        assert summary.startswith(f"{ON_ANOTHER_SET}\n\n")

    def test_with_main_plays_mains_current_code_beside_the_branch_and_the_next_run_reuses_its_result(
        self, tmp_path: Path
    ) -> None:
        # Main's newest result heard every word; main's code now hears with speech model 2, which misses the last 2 of
        # each clip's.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)
        runpod = FakeRunPod([A4000], SteppedClock())
        on_main(shelf, made, tmp_path, runpod)

        played, played_summary = beside_main(shelf, made, tmp_path, runpod, mains_builds=MODEL_2, with_main=True)
        later, later_summary = beside_main(shelf, made, tmp_path, runpod, mains_builds=MODEL_2)

        assert (played["main"]["scores"], played["scores"]) == ("played", "played")
        assert played["comparison"]["scenarios"][0]["tcpwer"]["main"] == 0.2
        assert played_summary.startswith("# The Bench on try-it against main, ")
        assert later["main"]["scores"] == "reused"
        assert later["main"]["scenarios"] == played["main"]["scenarios"]
        assert later["comparison"]["scenarios"][0]["tcpwer"]["main"] == 0.2
        assert f"Main's scores are main's newest result, played from {MAINS_COMMIT}" in later_summary
        assert runpod.ended == {}

    def test_a_run_on_main_from_a_checkout_that_isnt_mains_latest_commit_isnt_kept_and_says_so_first(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())

        mains, mains_summary = on_main(shelf, made, tmp_path, runpod, holds_mains_latest=False)
        later, later_summary = beside_main(shelf, made, tmp_path, runpod)

        assert mains["scores"] == "played"
        assert mains_summary.startswith(f"{NOT_MAINS_LATEST}\n\n# The Bench on main, ")
        assert later["main"]["scores"] == "played"
        assert later_summary.startswith(f"{NO_MAIN_RESULT}\n\n")

    def test_a_branchs_scores_are_never_used_as_mains(self, tmp_path: Path) -> None:
        # Main hears every word; the branch "try-model-2"'s new model build misses the last 2 of each clip's.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)
        runpod = FakeRunPod([A4000], SteppedClock())
        mains, _ = on_main(shelf, made, tmp_path, runpod)
        branchs, _ = beside_main(shelf, made, tmp_path, runpod, builds=MODEL_2, branch="try-model-2")

        # Merged, the branch's code is main's; another branch's run still compares with what main itself played.
        later, summary = beside_main(shelf, made, tmp_path, runpod, builds=MODEL_2, mains_builds=MODEL_2)

        assert branchs["scenarios"][0]["tcpwer"] == 0.2
        assert later["main"]["scores"] == "reused"
        assert later["main"]["scenarios"] == mains["scenarios"]
        assert later["comparison"]["scenarios"][0]["tcpwer"]["main"] == 0.0
        assert f"played from {MAINS_COMMIT}" in summary


def try_it_paused(shelf: FakeHomeShelf, made: str, tmp_path: Path, paused: str, signals: Path) -> Report | Stopped:
    """A run on the branch "try-it" compared with main's checkout, of the table of four in the set `made` on `shelf`,
    on the machine `ONE_MACHINE`, whose `paused` side, "main" or "try-it", fetches its Recorded hearings from the Home
    shelf held as `holding_fetches` holds it, with `signals`: it makes `fetching` there once it plays, and waits for
    `go`."""

    def side(name: str) -> Commit:
        # The run opens the set, and fetches its files, from the Home shelf `shelf` itself, never held, so the only
        # fetches held are the paused side's Recorded hearings'.
        return Commit(shelf=shelf.holding_fetches(signals) if name == paused else shelf)

    runpod = FakeRunPod([A4000], SteppedClock())
    one_machine = tmp_path / ONE_MACHINE
    return bench_run(
        shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, side("try-it"), side("main"), bench=one_machine
    )


def holds_its_turn_until_killed(shelf: FakeHomeShelf, made: str, tmp_path: Path, signals: Path) -> None:
    """A run on the branch "try-it" that, once it starts playing its own side, makes `fetching` in `signals` and
    waits to be killed."""
    try_it_paused(shelf, made, tmp_path, "try-it", signals)


def waited_for(found: Callable[[], object], seconds: float = 60) -> bool:
    """Whether `found` comes true within `seconds`, asked every tenth of a second, as a run in a thread or process of
    its own gets there."""
    deadline = time.monotonic() + seconds
    while not found():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.1)
    return True


def started_by(pid: int) -> set[int]:
    """The processes the process `pid` started, and those they started, that are running now."""
    parents = {}
    for line in subprocess.run(
        ["ps", "-Ao", "pid=,ppid="], capture_output=True, text=True, check=True
    ).stdout.splitlines():
        child, parent = map(int, line.split())
        parents[child] = parent
    started: set[int] = set()
    found = {pid}
    while found:
        found = {child for child, parent in parents.items() if parent in found} - started
        started |= found
    return started


def is_running(pid: int) -> bool:
    """Whether the process `pid` is running."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def printing_to(printed: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """What runs print goes to the file `printed` through a large buffer, as a background command's output does, so
    only what is flushed reaches the file while they run."""
    monkeypatch.setattr(sys, "stdout", printed.open("w", buffering=1 << 16))


def printed_line(printed: Path, starting: str) -> str | None:
    """The first line in the file `printed` starting `starting`; None while there is none."""
    return next((line for line in printed.read_text().splitlines() if line.startswith(starting)), None)


# What a run waiting behind `try_it_paused`'s prints at once.
WAITING = "Waiting for try-it's run, started 1 January 2026 at 00:00 UTC, to end; this run then plays by itself."


class TestTakingTurns:
    def test_a_full_run_started_while_another_plays_says_at_once_whose_run_it_waits_for_then_plays_once_that_ends(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        signals = tmp_path / "signals"
        signals.mkdir()
        printed = tmp_path / "printed"
        printing_to(printed, monkeypatch)

        # The first run holds its one turn while main's side plays, before its own.
        with ThreadPoolExecutor(2) as runs:
            try:
                first = runs.submit(try_it_paused, shelf, made, tmp_path, "main", signals)
                assert waited_for((signals / "fetching").exists)
                runpod = FakeRunPod([A4000], SteppedClock())
                one_machine = tmp_path / ONE_MACHINE
                second = runs.submit(
                    partial(bench_run, bench=one_machine), shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod
                )
                assert waited_for(lambda: printed_line(printed, "Waiting for") is not None or second.done())
                waiting = printed_line(printed, "Waiting for")
                still_waiting = not second.done()
            finally:
                (signals / "go").touch()

        assert waiting == WAITING, second.result()
        assert still_waiting
        assert isinstance(first.result(), Report)
        results, _ = results_of(second.result())
        assert results["scenarios"][0]["tcpwer"] == 0.0

    def test_a_turn_held_by_a_run_that_was_killed_doesnt_hold_up_the_next(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        # A run in a process of its own, killed while it plays.
        processes = multiprocessing.get_context("spawn")
        signals = tmp_path / "signals"
        signals.mkdir()
        killed = processes.Process(target=holds_its_turn_until_killed, args=(shelf, made, tmp_path, signals))
        killed.start()
        assert waited_for((signals / "fetching").exists)
        assert killed.pid is not None
        started = started_by(killed.pid)
        killed.kill()
        killed.join()
        printed = tmp_path / "printed"
        printing_to(printed, monkeypatch)

        runpod = FakeRunPod([A4000], SteppedClock())
        results_of(bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, bench=tmp_path / ONE_MACHINE))

        sys.stdout.flush()
        assert "Waiting for" not in printed.read_text()
        # Its clip players, one of them in the middle of a clip, end themselves, and so all it started ends (#141).
        assert started
        assert waited_for(lambda: not any(is_running(pid) for pid in started), seconds=10)


# What a Quick look's output opens and closes with.
HINT = "Quick look: a hint, not a verdict. Only a full Bench run judges a change."
# What a Quick look's summary says after its first hint line when it played main for want of a usable main result.
QUICK_LOOK_NO_MAIN_RESULT = "Main was played: no earlier full run or Quick look on this Mac played main's code."


def quick_look_at(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    clock: Clock,
    builds: tuple[str, ...] = BUILDS,
    mains_builds: tuple[str, ...] = BUILDS,
    main_gained: Sequence[str] = (),
    with_main: bool = False,
    branch: str = "try-it",
) -> Report | Stopped:
    """A Quick look on `branch`, by default "try-it", of `changed_branch`, whose Listener's models are at `builds`,
    against main's checkout, whose Listener's models are at `mains_builds`, main having gained the commits titled
    `main_gained` since main's commit, main played too if `with_main`, of `scenarios` in the set `made` on `shelf`, a
    second after the test's last run on `clock`, on the machine `ONE_MACHINE`."""
    asyncio.run(clock.sleep(1))
    here, main = Commit(builds, changed_branch(tmp_path)), Commit(mains_builds, mains_checkout(tmp_path))
    surroundings = FakeSurroundings(shelf, branch, here, main, main_gained=main_gained)
    mac = Mac(shelf, tmp_path / ONE_MACHINE, tmp_path / "bench machine", clock)
    return start_a_quick_look(mac, scenarios, made, surroundings, with_main)


class TestQuickLook:
    def test_a_quick_look_plays_the_first_clip_of_each_scenario_on_both_sides_and_says_how_many_got_better_as_a_hint_with_no_real_move(
        self, tmp_path: Path
    ) -> None:
        typical = replace(SHORT_TABLE_OF_FOUR, clips=2)
        noisy = replace(typical, scenario=NOISY_ROOM.scenario, seed=NOISY_ROOM.seed)
        scenarios = [typical, noisy]

        # Main's models miss the last 2 words of every Noisy room clip; the branch's new build hears every word.
        def misses_in_the_noisy_room(clip: Clip) -> list[Said]:
            said = heard_as_said(clip)
            return said[:-2] if clip.scenario == NOISY_ROOM.scenario else said

        shelf, made = recorded(scenarios, tmp_path, misses_in_the_noisy_room)
        recorded(scenarios, tmp_path, heard_as_said, MODEL_2, shelf)

        results, summary = results_of(quick_look_at(shelf, made, scenarios, tmp_path, SteppedClock(), builds=MODEL_2))

        assert [scenario["test_clip"] for scenario in results["scenarios"]] == ["typical-table-1", "noisy-room-1"]
        assert results["main"]["scores"] == "played"
        assert "1 of 2 better." in summary
        assert "beyond what the Test clips can tell apart" not in summary
        assert summary.startswith(f"{HINT}\n")
        assert summary.endswith(f"{HINT}\n")

    def test_a_quick_look_with_a_stale_hearing_says_the_change_needs_a_full_bench_run_and_remakes_nothing(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        hearings = hearings_on(shelf)

        # The branch's new model build has no Recorded hearing yet.
        ran = quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, SteppedClock(), builds=MODEL_2)

        assert isinstance(ran, Stopped)
        assert "this change needs a full Bench run" in ran.reason
        assert hearings_on(shelf) == hearings

    def test_a_quick_look_reuses_mains_newest_result_for_its_clips_naming_its_commit_and_the_commits_since(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        # No GPU is offered, and a Quick look never rents.
        runpod = FakeRunPod([], SteppedClock())
        mains, _ = on_main(shelf, made, tmp_path, runpod)

        # Main's code is now at a model build with no Recorded hearing, which it couldn't play.
        gained = ["Hear with speech model 2"]
        looked = quick_look_at(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod.clock, mains_builds=MODEL_2, main_gained=gained
        )
        results, summary = results_of(looked)

        assert results["main"]["scores"] == "reused"
        assert results["main"]["played_with"]["commit"] == MAINS_COMMIT
        assert results["scenarios"][0]["main"] == mains["scenarios"][0]["test_clips"][0]
        assert (
            f"Main's scores are main's newest result, played from {MAINS_COMMIT}; main has gained 1 commit since:\n\n"
            "- Hear with speech model 2\n" in summary
        )
        assert "Main was played" not in summary

    def test_with_main_a_quick_look_plays_mains_clips_and_the_next_quick_look_reuses_them(self, tmp_path: Path) -> None:
        # Main's newest full run heard every word; main's code now hears with speech model 2, which misses the last 2
        # of each clip's.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)
        runpod = FakeRunPod([], SteppedClock())
        on_main(shelf, made, tmp_path, runpod)

        def looked(with_main: bool) -> tuple[dict[str, Any], str]:
            return results_of(
                quick_look_at(
                    shelf,
                    made,
                    [SHORT_TABLE_OF_FOUR],
                    tmp_path,
                    runpod.clock,
                    mains_builds=MODEL_2,
                    with_main=with_main,
                )
            )

        played, played_summary = looked(with_main=True)
        later, later_summary = looked(with_main=False)

        assert played["main"]["scores"] == "played"
        assert played["scenarios"][0]["main"]["tcpwer"] == 0.2
        assert "Main was played" not in played_summary
        assert later["main"]["scores"] == "reused"
        assert later["scenarios"][0]["main"] == played["scenarios"][0]["main"]
        assert f"Main's scores are main's newest result, played from {MAINS_COMMIT}" in later_summary

    def test_with_no_main_result_a_quick_look_plays_main_says_why_and_keeps_it_for_the_next(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        clock = SteppedClock()

        first, first_summary = results_of(quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, clock))
        second, second_summary = results_of(quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, clock))

        assert first["main"]["scores"] == "played"
        assert first_summary.startswith(
            f"{HINT}\n\n{QUICK_LOOK_NO_MAIN_RESULT}\n\n# Quick look on try-it against main, "
        )
        assert second["main"]["scores"] == "reused"
        assert "Main was played" not in second_summary

    def test_a_quick_looks_branch_scores_are_never_used_as_mains(self, tmp_path: Path) -> None:
        # Main hears every word; the branch "try-model-2"'s new model build misses the last 2 of each clip's.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)
        clock = SteppedClock()
        branchs, _ = results_of(
            quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, clock, builds=MODEL_2, branch="try-model-2")
        )

        # Merged, the branch's code is main's; another Quick look still compares with what main itself played.
        later, _ = results_of(
            quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, clock, builds=MODEL_2, mains_builds=MODEL_2)
        )

        assert branchs["scenarios"][0]["branch"]["tcpwer"] == 0.2
        assert later["main"]["scores"] == "reused"
        assert later["scenarios"][0]["main"]["tcpwer"] == 0.0


def started_on_a_branch(shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod) -> Report | Stopped:
    """What a full Bench run ends in, started by the Bench command on the branch "try-it" of `changed_branch`, a
    second after the test's last, of the Typical table of four, with main's latest commit in main's checkout, played
    for real by its own `bench-side` in a checkout of its own, made in the test's folder "checkouts", as `bench_run`
    runs one, on the machine `ONE_MACHINE`."""
    asyncio.run(runpod.clock.sleep(1))
    here = Commit(code=changed_branch(tmp_path))
    main = CheckedOut([SHORT_TABLE_OF_FOUR], tmp_path / "checkouts", mains_checkout(tmp_path))
    return bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, here, main, bench=tmp_path / ONE_MACHINE)


class TestStartingABenchRun:
    def test_a_branch_run_with_a_usable_main_result_never_checks_main_out(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        first = started_on_a_branch(shelf, made, tmp_path, runpod)

        # Were main checked out again, there would be no code to check out.
        shutil.rmtree(mains_checkout(tmp_path))
        second = started_on_a_branch(shelf, made, tmp_path, runpod)

        (first_results, _), (second_results, _) = results_of(first), results_of(second)
        assert second_results["main"]["scores"] == "reused"
        assert second_results["main"]["scenarios"] == first_results["main"]["scenarios"]

    def test_on_a_branch_mains_latest_commit_is_played_in_a_checkout_of_its_own_beside_the_branch_and_the_checkout_removed_once_played(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        results, summary = results_of(started_on_a_branch(shelf, made, tmp_path, FakeRunPod([A4000], SteppedClock())))

        assert results["branch"] == "try-it"
        assert results["played_with"]["commit"] == "try-it's commit"
        # Main played its own Recorded hearings, every word right, as the branch did, and kept its scores.
        assert results["main"]["played_with"]["commit"] == "main's commit"
        assert (results["main"]["scores"], results["scores"]) == ("played", "played")
        (clip,) = results["main"]["scenarios"][0]["test_clips"]
        assert clip["tcpwer"] == 0.0
        assert results["remake"] is None
        assert summary.startswith(f"{NO_MAIN_RESULT}\n\n# The Bench on try-it against main, ")
        assert "- Typical table: 0.0% of words wrong, as on main" in summary
        assert list((tmp_path / "checkouts").iterdir()) == []
