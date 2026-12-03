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
    SHORT_REPLIES,
    TALKING_OVER_EACH_OTHER,
    TUNING_TABLE,
    TYPICAL_TABLE,
    FIRST_OF_EACH_SCENARIO,
    CheckedOut,
    Commit,
    EveryClip,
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
    TuningClips,
    TuningValues,
    Turn,
    Word,
    compose,
    keep_test_clip_set,
    keep_tuning_clip_set,
    on_a_rented_gpu,
    open_test_clip_set,
    remake_tuning_hearings,
    start_a_bench_run,
    tune,
)
from voicewell.clock import Clock
from voicewell.clock.fake import SteppedClock
from voicewell.hearing import RECORDED_HEARING_FORMAT, Listener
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
    making = tmp_path / "remaking machine"
    return shelf, keep_test_clip_set(scenarios, partial(compose, sources=people), shelf, making)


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
    branch: str = "try-it",
    open_branches: Sequence[str] | None = None,
    limits: Limits = OWNERS_LIMITS,
    bench: Path | None = None,
    card_kind: str | None = None,
    main_gained: Sequence[str] = (),
    with_main: bool = False,
) -> Report | Stopped:
    """What a full Bench run ends in, started by the Bench command on `branch`, by default "try-it", of `scenarios` in
    the set `made` on `shelf`: its own commit `here`, beside main's latest commit `main`, each this checkout's code by
    default, while `open_branches` are open, by default main and the branch, main having gained the commits titled
    `main_gained` since main's commit; asked for the kind of Card named `card_kind` if any, and
    to play main too if `with_main`; its runs kept in the Mac's Bench folder `bench`, by default one of its own.
    Stale Recorded hearings are remade on GPUs rented from `runpod`, on its clock, within `limits`."""
    surroundings = FakeSurroundings(shelf, branch, here or Commit(), main or Commit(), open_branches, main_gained)
    mac = Mac(shelf, bench or a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
    to_play = ToPlay(scenarios, made, EveryClip(GpuRenting(runpod, {}, limits), card_kind), with_main)
    return start_a_bench_run(mac, to_play, surroundings)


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
    def test_remaking_the_set_composes_test_clips_for_each_of_the_seven_scenarios(self, tmp_path: Path) -> None:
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
            ("Short replies", "short-replies-1"),
        ]

    def test_the_short_replies_scenario_is_the_typical_table_with_more_short_replies_and_nothing_else_changed(
        self, tmp_path: Path
    ) -> None:
        # The two Scenarios played at the table of four, whose people each have a short reply to say.
        scenarios = [
            replace(TABLE_WITH_SHORT_REPLIES, scenario=recipe.scenario, backchannel_share=recipe.backchannel_share)
            for recipe in (TYPICAL_TABLE, SHORT_REPLIES)
        ]
        shelf, made = set_made(scenarios, table_with_short_replies(), tmp_path)

        opened = open_test_clip_set(scenarios, made, shelf, tmp_path / "remaking machine")

        assert not isinstance(opened, Stopped), opened
        typical, short_replies = (
            sum(line.end_s - line.start_s <= 1.0 for line in clip.answer_key) for clip in opened.test_clips()
        )
        assert typical < short_replies
        like_the_typical_table = replace(
            SHORT_REPLIES,
            scenario=TYPICAL_TABLE.scenario,
            seed=TYPICAL_TABLE.seed,
            backchannel_share=TYPICAL_TABLE.backchannel_share,
        )
        assert like_the_typical_table == TYPICAL_TABLE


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


# A short reply each of the four people says in the meeting, a word of half a second.
A_SHORT_REPLY_EACH = {"ann": "yes", "bob": "right", "cy": "sure", "dee": "true"}


def table_with_short_replies() -> list[SourcePerson]:
    """Four people from one meeting, each taking one 6-second turn, two words from its start and two to its end with a
    pause of 4 seconds between, then, after a pause, a short reply of their own from `A_SHORT_REPLY_EACH`."""
    people = []
    for number, (person, reply) in enumerate(A_SHORT_REPLY_EACH.items()):
        speech = np.random.default_rng(number).normal(0, 0.1, 16_000 * 40).astype(np.float32)
        start = 9.0 * number
        words = SAID_IN_THE_MEETING[person].split()
        turn = Turn(
            start,
            start + 6.0,
            tuple(
                Word(word, start + offset, start + offset + WORD_SECONDS)
                for word, offset in zip(words, (0.0, 0.5, 5.0, 5.5), strict=False)
            ),
        )
        said_back = Turn(start + 7.0, start + 7.5, (Word(reply, start + 7.0, start + 7.5),))
        people.append(SourcePerson(person, "meeting-a", (turn, said_back), (), partial(stretch_of, speech)))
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
# The table of four, each of whom says a short reply inside another's turn whenever one can be dealt there.
TABLE_WITH_SHORT_REPLIES = replace(TABLE_OF_FOUR, backchannel_share=1.0)
# The table of four in an 18-second clip, quicker to compose and hear, for tests of what is kept, replayed and remade
# rather than of each measure: its first two people take their turns, ten words in the first 15 seconds.
SHORT_TABLE_OF_FOUR = replace(TABLE_OF_FOUR, clip_seconds=18.0)
# The table of four, quick to compose from the twenty people above, with its two Phones, for tests of who rents what
# rather than what is heard. Its rooms echo a little longer than the tiny table's, which every room drawn for it can
# then give.
TINY_TABLE_OF_FOUR = replace(tiny(TABLE_OF_FOUR), clip_seconds=5.0, phones=(2, 2), reverberation_seconds=(0.3, 0.4))


# A new speech model build, as a branch might try, and a newer one, as another might.
MODEL_2 = ("speech model 2", "diarizer 1")
MODEL_3 = ("speech model 3", "diarizer 1")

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


# The Listener's fake of `BUILDS`, hearing every word of each Test clip as it was said, and of `MODEL_2`.
hears_every_word = hearing(heard_as_said)
model_2_hears_every_word = hearing(heard_as_said, MODEL_2)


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
    branch: str = "try-it",
    open_branches: tuple[str, ...] = ("main", "try-it"),
    clock: SteppedClock | None = None,
    script: Callable[[Clip], list[Said]] = nothing,
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Bench run of `scenarios` in the set `made`, on a machine of its own,
    on `branch`, beside main, while `open_branches` are open, at the time on `clock`, from the
    Recorded hearings on `shelf` that the Listener's fake of `builds` would make, remaking stale ones on GPUs whose
    Listener's fake of `builds` hears `script`. Each run is kept apart, and ends every GPU it rents."""
    runpod = rented_gpus(shelf, scenarios, hearing(script, builds), clock=clock, branch=branch)
    ran = bench_run(
        shelf, made, scenarios, tmp_path, runpod, Commit(builds), branch=branch, open_branches=open_branches
    )
    assert runpod.running == {}
    return results_of(ran)


def mains_hearings_kept(shelf: FakeHomeShelf, made: str, scenarios: Sequence[Recipe], tmp_path: Path) -> None:
    """Keeps on `shelf` main's Recorded hearing of each Test clip of `scenarios` in the set `made`, hearing every word,
    remade by an earlier run on GPUs of its own, so a later run on a branch at `MODEL_2` remakes only the branch's."""
    played_from(shelf, made, scenarios, tmp_path, script=heard_as_said)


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
    people: list[SourcePerson] | None = None,
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Bench run of `scenarios`, made from `people`, by default the table of
    four, each Test clip played from a Recorded hearing remade on a rented GPU by the Listener's fake hearing it as
    `script` has it."""
    shelf, made = set_made(scenarios, people or table_of(), tmp_path)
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
        # Among the numbers not marked, with no mark of a limit passed or broken.
        (line,) = [line for line in summary.splitlines() if line.startswith("- Typical table, the branch against main")]
        assert "15.0% Overheard copies against 15.0%" in line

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

    def test_short_reply_credit_is_the_share_of_turns_of_a_second_or_less_whose_words_are_credited_to_their_speakers_voice(
        self, tmp_path: Path
    ) -> None:
        # Each of the four says a short reply of one word inside another's turn. Ann's is heard as Bob's, so is not
        # credited to her voice; Bob's is misheard, but credited to his; Cy's isn't heard at all; Dee's is heard as
        # said. Two of the four are credited to their speaker's voice. The long turns' words count for nothing here.
        def replies_heard_four_ways(clip: Clip) -> list[Said]:
            heard = []
            for said in heard_as_said(clip):
                match said.words:
                    case "yes":
                        heard.append(replace(said, speaker="bob"))
                    case "right":
                        heard.append(replace(said, misheard_by=dict.fromkeys(said.heard_by, "write")))
                    case "sure":
                        pass
                    case _:
                        heard.append(said)
            return heard

        results, summary = played(
            [TABLE_WITH_SHORT_REPLIES], tmp_path, replies_heard_four_ways, table_with_short_replies()
        )

        (scenario,) = results["scenarios"]
        (clip,) = scenario["test_clips"]
        assert (clip["short_replies"], clip["short_replies_credited"], clip["short_reply_credit"]) == (4, 2, 0.5)
        assert scenario["short_reply_credit"] == 0.5
        # Among the numbers not marked, with no limit.
        (line,) = [line for line in summary.splitlines() if line.startswith("- Typical table, the branch against main")]
        assert "50.0% of short replies credited to their speaker's voice against 50.0%" in line
        assert "short replies credited" not in summary.split("Held to ADR 100's limits")[1]

    def test_final_is_how_long_after_a_words_end_a_phone_first_showed_it(self, tmp_path: Path) -> None:
        # A word is final at the beat whose Grid run heard its start in the middle of its window (ADR 121), shown on
        # its Live line. The session hears a beat once both Phones' sends 0.1 s after it arrive, and the Phones show
        # its lines at their next send, 0.2 s after the beat. Ann's words, ending at 2, 2.5, 3, 3.5 and 5 s, are shown
        # final at 4.2, 4.2, 4.2, 6.2 and 6.2 s, so 2.2, 1.7, 1.2, 2.7 and 1.2 s after; Cy's as Ann's. Bob's, ending
        # at 11, 11.5, 12, 12.5 and 14 s, are shown final at 12.2, 14.2, 14.2, 14.2 and 16.2 s, so 1.2, 2.7, 2.2, 1.7
        # and 2.2 s after; Dee's as Bob's. Bob's and Dee's first words, the 1.2 s ones, are misheard, so not counted,
        # leaving eighteen: four of 1.2 s, four of 1.7 s, six of 2.2 s and four of 2.7 s; typically 2.2 s, the ninth
        # and tenth, and the slowest one in ten 2.7 s, the sixteenth and seventeenth.
        misheard = {"fig": "fog", "peach": "pitch"}

        def first_words_misheard(clip: Clip) -> list[Said]:
            return [
                replace(said, misheard_by=dict.fromkeys(said.heard_by, misheard[said.words]))
                if said.words in misheard
                else said
                for said in heard_as_said(clip)
            ]

        results, _ = played([TABLE_OF_FOUR], tmp_path, first_words_misheard)

        (scenario,) = results["scenarios"]
        (clip,) = scenario["test_clips"]
        assert (clip["misheard_words"], clip["final_typical_s"], clip["final_slowest_s"]) == (
            2,
            pytest.approx(2.2),
            pytest.approx(2.7),
        )
        assert (scenario["final_typical_s"], scenario["final_slowest_s"]) == (pytest.approx(2.2), pytest.approx(2.7))

    def test_a_word_shown_on_a_live_line_counts_first_shown_from_its_first_showing_and_final_from_its_first_showing_as_final(
        self, tmp_path: Path
    ) -> None:
        # Only Ann's words are heard, said from 1.5 s to 3.5 s and from 4.5 s to 5 s. The Hearing grid hears a 4 s
        # window every 2 s, and a word is final once the Grid run that heard its start in the middle of its window,
        # from 3 s to 1 s before the beat, has heard it (ADR 121). The Diarizer says who talked about a second behind
        # the sound, so at the beat at 2 s no turn yet holds her first word, and nothing is shown. At the beat at 4 s
        # her first three words are final and her fourth, ending at 3.5 s, may still change: one Phone shows them at
        # its next look, 4.16375 s, the other at 4.2 s. At 6 s her fourth word and her fifth, ending at 5 s, are final,
        # shown at 6.2 s. So her words, ending at 2, 2.5, 3, 3.5 and 5 s, are first shown 2.16375, 1.66375, 1.16375,
        # 0.66375 and 1.2 s after: typically 1.2 s, and the slowest one word in ten 1.96375 s, six tenths of the way
        # from the fourth, 1.66375 s, to the fifth, 2.16375 s. They are shown final 2.16375, 1.66375, 1.16375, 2.7
        # and 1.2 s after, her fourth word only at 6.2 s: typically 1.66375 s, and the slowest one in ten 2.4855 s,
        # six tenths of the way from 2.16375 s to 2.7 s.
        def anns_words(clip: Clip) -> list[Said]:
            return [said for said in heard_as_said(clip) if said.speaker == "ann"]

        results, summary = played([replace(SHORT_TABLE_OF_FOUR, clip_seconds=10.0)], tmp_path, anns_words)

        (clip,) = results["scenarios"][0]["test_clips"]
        assert (
            clip["first_shown_typical_s"],
            clip["first_shown_slowest_s"],
            clip["final_typical_s"],
            clip["final_slowest_s"],
        ) == (pytest.approx(1.2), pytest.approx(1.96375), pytest.approx(1.66375), pytest.approx(2.4855))
        # Each beside its ADR 100 limit, 1 s for First shown and 3 s for Final, marked passed or broken.
        marked = [line for line in summary.splitlines() if "showed" in line and ("passed" in line or "broken" in line)]
        assert marked == [
            "- Typical table: Phones first showed words typically 1.20 s after they were said, against 1.20 s on "
            "main; ADR 100 allows 1.00 s: broken.",
            "- Typical table: Phones first showed the slowest one word in ten 1.96 s after it was said, against "
            "1.96 s on main; ADR 100 allows 1.00 s: broken.",
            "- Typical table: Phones showed words final typically 1.66 s after they were said, against 1.66 s on "
            "main; ADR 100 allows 3.00 s: passed.",
            "- Typical table: Phones showed the slowest one word in ten final 2.49 s after it was said, against "
            "2.49 s on main; ADR 100 allows 3.00 s: passed.",
        ]

    def test_each_scenarios_measures_held_to_a_limit_are_marked_passed_or_broken_with_no_verdict_across_scenarios(
        self, tmp_path: Path
    ) -> None:
        # The Typical table hears every word, so its Phones first show words typically 1.2 s after they were said and
        # the slowest one word in ten 2.2 s after, and show them final typically 1.95 s after and the slowest one in
        # ten 2.7 s after, as in the scoreboard's test. Talking over each other, the table of
        # four again under that Scenario's name, hears only the last word of each turn, after its pause.
        talking = replace(TABLE_OF_FOUR, scenario=TALKING_OVER_EACH_OTHER.scenario, seed=TALKING_OVER_EACH_OTHER.seed)

        def last_words_while_talking(clip: Clip) -> list[Said]:
            heard = heard_as_said(clip)
            if clip.scenario == TYPICAL_TABLE.scenario:
                return heard
            last = {line.words[-1].text for line in clip.answer_key}
            return [said for said in heard if said.words in last]

        results, summary = played([TABLE_OF_FOUR, talking], tmp_path, last_words_while_talking)

        # Talking over each other's Phones show Ann's and Cy's last words, final at once, 1.2 s after they were said,
        # and Bob's and Dee's 2.2 s after, as in the Final test: typically 1.7 s, past ADR 100's 1 s for First shown
        # and within its 3 s for Final, and the slowest one word in ten 2.2 s, likewise.
        assert [
            (
                scenario["first_shown_typical_s"],
                scenario["first_shown_slowest_s"],
                scenario["final_typical_s"],
                scenario["final_slowest_s"],
            )
            for scenario in results["scenarios"]
        ] == [
            (pytest.approx(1.2), pytest.approx(2.2), pytest.approx(1.95), pytest.approx(2.7)),
            (pytest.approx(1.7), pytest.approx(2.2), pytest.approx(1.7), pytest.approx(2.2)),
        ]
        # Each Measure held to a limit, marked passed or broken for each Scenario beside the limit, the cost as Final;
        # no other Measure carries a mark, and nothing is marked across the Scenarios.
        marked = [line for line in summary.splitlines() if "passed" in line or "broken" in line]
        assert marked[:10] == [
            "- Typical table: Phones first showed words typically 1.20 s after they were said, against 1.20 s on "
            "main; ADR 100 allows 1.00 s: broken.",
            "- Talking over each other: Phones first showed words typically 1.70 s after they were said, against "
            "1.70 s on main; ADR 100 allows 1.00 s: broken.",
            "- Typical table: Phones first showed the slowest one word in ten 2.20 s after it was said, against "
            "2.20 s on main; ADR 100 allows 1.00 s: broken.",
            "- Talking over each other: Phones first showed the slowest one word in ten 2.20 s after it was said, "
            "against 2.20 s on main; ADR 100 allows 1.00 s: broken.",
            "- Typical table: Phones showed words final typically 1.95 s after they were said, against 1.95 s on "
            "main; ADR 100 allows 3.00 s: passed.",
            "- Talking over each other: Phones showed words final typically 1.70 s after they were said, against "
            "1.70 s on main; ADR 100 allows 3.00 s: passed.",
            "- Typical table: Phones showed the slowest one word in ten final 2.70 s after it was said, against "
            "2.70 s on main; ADR 100 allows 3.00 s: passed.",
            "- Talking over each other: Phones showed the slowest one word in ten final 2.20 s after it was said, "
            "against 2.20 s on main; ADR 100 allows 3.00 s: passed.",
            "- Typical table: Phones took back 0.00 shown words for each final word, against 0.00 on main; ADR 100 "
            "allows under 0.20: passed.",
            "- Talking over each other: Phones took back 0.00 shown words for each final word, against 0.00 on main; "
            "ADR 100 allows under 0.20: passed.",
        ]
        # The cost, worked out from how much of the GPU hearing used, so near $0.30 but not to the cent.
        assert len(marked) == 12
        for scenario, line in zip(["Typical table", "Talking over each other"], marked[10:], strict=True):
            assert re.fullmatch(
                rf"- {scenario}: a room of 10 Phones costs \$0\.(2[7-9]|3[0-2]) an hour on an NVIDIA RTX A4000, "
                r"against \$0\.(2[7-9]|3[0-2]) on main; ADR 100 allows \$1\.00: passed\.",
                line,
            ), line

    def test_the_words_of_a_line_saved_only_as_the_clip_ends_are_given_their_final(self, tmp_path: Path) -> None:
        # The table of four cut to 15 s: Bob's turn ends a second before the clip does, with no pause after it long
        # enough to save his lines first. Only Bob's words are heard. The table plays every send up to the clip's end,
        # the last at 15 s, and moves on to the next, at 15.1 s, where its Phones stop recording and stay until hearing
        # has finished. That saves his first line, "fig grape hazel iris", which they show at once, at 15.1 s, so every
        # Saved line is shown. Its words were already shown final on its Live line, as in the Final test: they end at
        # 11, 11.5, 12 and 12.5 s and are shown final at 12.2, 14.2, 14.2 and 14.2 s, so 1.2, 2.7, 2.2 and 1.7 s after:
        # typically 1.95 s, midway between the second and third, and the slowest one in ten 2.55 s, seven tenths of the
        # way from the third, 2.2 s, to the fourth, 2.7 s. His last word, "juniper", ending at 14 s, is never heard, as
        # the Hearing grid's beat that would hear it falls after the clip ends; with Ann's five, six words are missed.
        def bobs_words(clip: Clip) -> list[Said]:
            return [said for said in heard_as_said(clip) if said.speaker == "bob"]

        results, _ = played([replace(SHORT_TABLE_OF_FOUR, clip_seconds=15.0)], tmp_path, bobs_words)

        (clip,) = results["scenarios"][0]["test_clips"]
        assert (clip["missed_words"], clip["final_typical_s"], clip["final_slowest_s"]) == (
            6,
            pytest.approx(1.95),
            pytest.approx(2.55),
        )

    def test_erasure_is_the_shown_words_later_lost_for_each_final_word_marked_passed_only_under_its_limit(
        self, tmp_path: Path
    ) -> None:
        # Bob's last word, "juniper", lies in the last second of the window heard at 14 s, so his Live line shows it
        # as a word that may still change. Bob says "plum" over its second half too, as loud, running past 14 s, so
        # only the window heard at 16 s hears it, and there, of the two, it hears "plum", given later: "juniper" is
        # shown, then lost, one word erased. Every other word shown as one that may still change, such as Ann's
        # "damson", only becomes final, and erases nothing. The Typical table hears every word, so its Saved lines end
        # with twenty final words: 1 / 20 = 0.05, under ADR 100's 0.2. Talking over each other, the table of four again
        # under that Scenario's name, hears only the last word of each turn: four final words, 1 / 4 = 0.25, at or
        # past it.
        talking = replace(TABLE_OF_FOUR, scenario=TALKING_OVER_EACH_OTHER.scenario, seed=TALKING_OVER_EACH_OTHER.seed)

        def juniper_lost_to_plum(clip: Clip) -> list[Said]:
            heard = heard_as_said(clip)
            if clip.scenario != TYPICAL_TABLE.scenario:
                last = {line.words[-1].text for line in clip.answer_key}
                heard = [said for said in heard if said.words in last]
            (juniper,) = [said for said in heard if said.words == "juniper"]
            return [*heard, replace(juniper, at=juniper.at + WORD_SECONDS / 2, words="plum")]

        results, summary = played([TABLE_OF_FOUR, talking], tmp_path, juniper_lost_to_plum)

        typical, talking_over = results["scenarios"]
        (clip,) = typical["test_clips"]
        assert (clip["erased_words"], clip["saved_words"], clip["erasure"]) == (1, 20, pytest.approx(0.05))
        assert (typical["erasure"], talking_over["erasure"]) == (pytest.approx(0.05), pytest.approx(0.25))
        # Shown beside its limit, marked passed or broken for each Scenario, as the cost is.
        assert (
            "- Typical table: Phones took back 0.05 shown words for each final word, against 0.05 on main; ADR 100 "
            "allows under 0.20: passed." in summary
        )
        assert (
            "- Talking over each other: Phones took back 0.25 shown words for each final word, against 0.25 on main; "
            "ADR 100 allows under 0.20: broken." in summary
        )

    def test_how_often_a_shown_lines_voice_changes_per_100_saved_lines_and_how_long_until_the_last_change(
        self, tmp_path: Path
    ) -> None:
        # Whatever the clip's people said, both Phones hear Ann alone: two short lines the voiceprint is unsure of,
        # which start a voice of their own, then four full lines. Her first full line, saved before her pooled speech
        # clearly sounds alike, starts another voice, and both Phones show it in that voice from 14.2 s; by the next
        # beat it does, the two voices are joined, and they show it in her first voice from 16.2 s, 2 s later. Every
        # line after it is shown in her first voice from the start. So of six Saved lines, one changed voice once, on
        # both Phones: 16.7 changes per 100 Saved lines, the last 2 s after its line was first shown.
        def ann_unsure_then_sure(clip: Clip) -> list[Said]:
            heard_by = dict.fromkeys(clip.phones, 0.1)
            unsure = [(1.0, "yes"), (3.5, "mm right")]
            sure = [(8.0, PLAN), (13.0, HALL), (17.5, TIME), (22.5, FOOD)]
            return [Said("ann", at, words, heard_by, voice_unsure=True) for at, words in unsure] + [
                Said("ann", at, words, heard_by) for at, words in sure
            ]

        results, summary = played([TABLE_OF_FOUR], tmp_path, ann_unsure_then_sure)

        (scenario,) = results["scenarios"]
        (clip,) = scenario["test_clips"]
        assert (clip["voice_changes"], clip["saved_lines"]) == (1, 6)
        assert (clip["voice_changes_per_100_lines"], clip["last_voice_change_s"]) == (
            pytest.approx(16.67, abs=0.01),
            pytest.approx(2.0),
        )
        assert (scenario["voice_changes_per_100_lines"], scenario["last_voice_change_s"]) == (
            pytest.approx(16.67, abs=0.01),
            pytest.approx(2.0),
        )
        # Among the numbers not marked, with no limit.
        (line,) = [line for line in summary.splitlines() if line.startswith("- Typical table, the branch against main")]
        assert "16.7 shown lines' voice changes per 100 Saved lines against 16.7" in line
        assert "2.00 s from a line first shown to its last voice change against 2.00 s" in line
        assert "voice change" not in summary.split("Held to ADR 100's limits")[1]


PLAN, HALL, TIME, FOOD = (
    "so the plan for today is simple",
    "first we book the hall",
    "then we tell everyone the time",
    "and then we bring the food",
)


class TestTheScoreboard:
    def test_the_results_file_holds_every_scenarios_score_and_every_clips_and_the_summary_has_no_average_across_them_and_shows_each_scenarios_cost_per_hour(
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
        # Every measure, per Scenario and per clip. The first clip's Phones show its words final as in the Final test,
        # all twenty counted this time: six of 1.2 s, four of 1.7 s, six of 2.2 s and four of 2.7 s after they end,
        # typically 1.95 s and the slowest one in ten 2.7 s. They first show them, final or not, on their Live lines:
        # Ann's and Cy's 2.2, 1.7, 1.2, 0.7 and 1.2 s after; Bob's 1.2, 0.7, 0.2, 1.7 and 0.2 s; Dee's 1.2, 0.7, 2.2,
        # 1.7 and 2.2 s; typically 1.2 s and the slowest one in ten 2.2 s. The second has no right words, so no First
        # shown or Final, and no Saved lines, so no Erasure. The first's Phones never take a shown word back. Both Phones hear every word, and each is taken from the Phone that heard its speaker best.
        # The Listener's fake's GPU, on an NVIDIA RTX A4000 at $0.60 an hour, is kept 10 × 0.04 busy listening to a
        # room of 10 Phones, and 0.05 more for each Phone transcribed: both while anyone talks, one otherwise, as the
        # cost test works out, so a room of 10 costs between $0.27 and $0.30 an hour.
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
            "first_shown_typical_s": pytest.approx(1.2),
            "first_shown_slowest_s": pytest.approx(2.2),
            "final_typical_s": pytest.approx(1.95),
            "final_slowest_s": pytest.approx(2.7),
            "erasure": 0.0,
            "dollars_an_hour_for_a_room": pytest.approx(0.285, abs=0.015),
            "short_reply_credit": None,
            "voice_changes_per_100_lines": 0.0,
            "last_voice_change_s": None,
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
            "first_shown_typical_s": None,
            "first_shown_slowest_s": None,
            "final_typical_s": None,
            "final_slowest_s": None,
            "erasure": None,
            "dollars_an_hour_for_a_room": pytest.approx(0.285, abs=0.015),
            "short_reply_credit": None,
            "voice_changes_per_100_lines": None,
            "last_voice_change_s": None,
            "words_said": 20,
            "wrong_words": 20,
            "missed_words": 20,
            "extra_words": 0,
            "misheard_words": 0,
            "overheard_copy_words": 0,
            "wrong_phone_words": 0,
            "short_replies": 0,
            "short_replies_credited": 0,
            "erased_words": 0,
            "saved_words": 0,
            "voice_changes": 0,
            "saved_lines": 0,
            "largest_place_gap_samples": 0,
            "place_gap_warning": False,
            "card": "NVIDIA RTX A4000",
        }
        assert "- Typical table: 50.0% of words wrong, as on main" in summary
        assert "- Typical table: Phones first showed words typically 1.20 s after they were said, as on main" in summary
        assert "- Typical table: Phones showed words final typically 1.95 s after they were said, as on main" in summary
        assert (
            "- Typical table: Phones showed the slowest one word in ten final 2.70 s after it was said, as on main"
            in summary
        )
        assert (
            "- Typical table, the branch against main: 50.0% wrong whoever said them (greedy tcORC-WER) against 50.0%, "
            "0.0% credited to the wrong person against 0.0%, 50.0% missed against 50.0%, 0.0% extra against 0.0%, "
            "0.0% misheard against 0.0%, 0.0% Overheard copies against 0.0%, 0.0% taken from a Phone other than the "
            "one that heard its speaker best against 0.0%, 0.0 shown lines' voice changes per 100 Saved lines against "
            "0.0." in summary
        )
        assert "- Talking over each other: 0.0% of words wrong, as on main" in summary
        # No short replies were said, so no score for crediting them, rather than 0.
        assert "short replies" not in summary
        # No shown line changed voice, so there is no last change to time.
        assert "last voice change" not in summary
        # No average across Scenarios, which would be 25%.
        assert "25.0% of words wrong" not in summary
        # Each Scenario's cost per hour for a room of 10 Phones, from the GPU's price and how much of it hearing used,
        # beside ADR 100's limit, as every limit-held Measure is shown.
        assert re.search(
            r"^- Typical table: a room of 10 Phones costs \$0\.(2[7-9]|30) an hour on an NVIDIA RTX A4000, against "
            r"\$0\.(2[7-9]|30) on main; ADR 100 allows \$1\.00: passed\.$",
            summary,
            re.MULTILINE,
        )


class TestCost:
    def test_a_rooms_cost_counts_listening_to_every_phone_and_transcribing_only_the_phones_chosen(
        self, tmp_path: Path
    ) -> None:
        # The table of four with three Phones, none of which hears anything, so no voice is ever talking and each beat
        # transcribes one Phone, the one for anyone starting to talk. The Listener's fake's GPU works 0.04 s listening
        # to each second of a Phone's audio, and 0.05 s transcribing it. A room of 10 Phones is listened to whole, and
        # transcribes what this table did, as GPU work follows the people talking, not the Phones: 10 × 0.04 + 0.05 =
        # 0.45 of the GPU, which on an NVIDIA RTX A4000 at $0.60 an hour costs $0.27 an hour. Counting every Phone as
        # transcribed would have cost 10 × 0.09 × $0.60 = $0.54. The first of the clip's 21 beats is a little dearer:
        # each Phone is placed by itself then, and transcribed as the one for anyone starting to talk.
        three_phones = replace(TABLE_OF_FOUR, phones=(3, 3))

        results, _ = played([three_phones], tmp_path, nothing)

        (scenario,) = results["scenarios"]
        assert scenario["dollars_an_hour_for_a_room"] == pytest.approx(0.27, abs=0.005)

    def test_the_summary_names_the_gpu_a_scenarios_cost_was_worked_out_on(self, tmp_path: Path) -> None:
        # RunPod offers only an L4, at $0.80 an hour, so every hearing is made on one.
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        runpod = rented_gpus(shelf, [SHORT_TABLE_OF_FOUR], hears_every_word, cards=(L4,))

        _, summary = results_of(bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod))

        (line,) = [line for line in summary.splitlines() if "a room of 10 Phones costs" in line]
        assert re.fullmatch(
            r"- Typical table: a room of 10 Phones costs \$\d\.\d\d an hour on an NVIDIA L4, against \$\d\.\d\d on "
            r"main; ADR 100 allows \$1\.00: passed\.",
            line,
        ), line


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


# Reaches inside the kept hearings, through Hearing's interface, because a test can't change Listening's version: this
# stands in for hearings made before Listening's rules last changed.
def made_under_another_listening_version(shelf: FakeHomeShelf) -> None:
    """Keeps every Recorded hearing on `shelf` as made under the Listening version before the one it was made under."""
    older = []
    for kept in hearings_on(shelf):
        hearing = kept.read()
        heard_with = replace(hearing.heard_with, listening=hearing.heard_with.listening - 1)
        older.append((replace(hearing, heard_with=heard_with), kept.heard_on()))
    let_go_of_every_hearing(shelf)
    for hearing, heard_on in older:
        HearingsShelf(shelf).keep(hearing, heard_on)


# Reaches inside Hearing and the Hearings shelf, because a test can't run the code of an older format: this stands in
# for hearings kept by a Bench before hearings kept listening and transcribing apart, as every hearing kept before was.
def kept_in_the_format_before(shelf: FakeHomeShelf, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keeps every Recorded hearing on `shelf` as the Bench kept hearings in the format before today's."""
    number = int(RECORDED_HEARING_FORMAT.rpartition(" ")[2])
    before = f"recorded hearing {number - 1}"
    older = [(kept.read(), kept.heard_on()) for kept in hearings_on(shelf)]
    let_go_of_every_hearing(shelf)
    with monkeypatch.context() as patched:
        patched.setattr("voicewell.hearing.listener.replay.FORMAT", before)
        patched.setattr("voicewell.bench.replaying.hearings_shelf.RECORDED_HEARING_FORMAT", before)
        for hearing, heard_on in older:
            HearingsShelf(shelf).keep(hearing, heard_on)


class TestRecordedHearings:
    def test_a_recorded_hearing_kept_in_the_format_before_is_stale_and_remade_within_the_owners_limits(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        kept_in_the_format_before(shelf, monkeypatch)
        before = hearings_on(shelf)

        results, summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, script=heard_as_said)

        # Never read, the clip is heard afresh on one GPU each for main and the branch, quoted and paid within the
        # owner's limits as any remake is, a minute each at $0.60 an hour, kept beside the old one, and scored.
        (clip,) = results["scenarios"][0]["test_clips"]
        assert (clip["tcpwer"], results["not_scored"]) == (0.0, [])
        remake = results["remake"]
        assert (remake["test_clips_remade"], remake["gpus"], remake["cost_dollars"]) == (1, 2, "0.02")
        assert "Remade on 2 rented GPUs the Recorded hearings of 1 of 1 Test clips for try-it and 1 for main" in summary
        assert set(before) < set(hearings_on(shelf))
        assert len(hearings_on(shelf)) == len(before) + 1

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
        assert "Remade on 2 rented GPUs the Recorded hearings of 1 of 1 Test clips for try-it and 1 for main" in (
            beyond_summary
        )

    def test_a_recorded_hearing_replays_with_word_statistics_choosing_the_likelier_word_and_nothing_is_remade(
        self, tmp_path: Path
    ) -> None:
        # The speech model is a little surer of "banena", no word at all, than of Ann's "banana".
        def banana_misheard(clip: Clip) -> list[Said]:
            return [
                replace(said, misheard_by=dict.fromkeys(said.heard_by, "banena"), unsure=True)
                if said.words == "banana"
                else said
                for said in heard_as_said(clip)
            ]

        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, banana_misheard)

        replayed, summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)

        (clip,) = replayed["scenarios"][0]["test_clips"]
        assert (clip["tcpwer"], clip["misheard_words"]) == (0.0, 0)
        assert replayed["remake"] is None
        assert "Remade" not in summary

    def test_a_stale_test_clip_is_remade_on_a_rented_gpu_kept_on_the_home_shelf_and_scored_with_what_it_cost(
        self, tmp_path: Path
    ) -> None:
        # A new model build, and then new audio, each make the clip's hearing stale; so does a hearing made under
        # another Listening version, on a shelf of its own.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        quieter_room = replace(SHORT_TABLE_OF_FOUR, room_noise_db=(-1.0, -1.0))
        _, remade = set_made([quieter_room], table_of(), tmp_path, shelf)
        before = hearings_on(shelf)
        older_shelf, older_made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        made_under_another_listening_version(older_shelf)
        older = hearings_on(older_shelf)

        new_build, summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, MODEL_2, script=heard_as_said)
        new_audio, _ = played_from(shelf, remade, [quieter_room], tmp_path, script=heard_as_said)
        new_listening, _ = played_from(older_shelf, older_made, [SHORT_TABLE_OF_FOUR], tmp_path, script=heard_as_said)

        # Each is heard afresh on the rented Card, kept on the Home shelf beside the hearing it replaces, and scored. A
        # new build is the branch's alone; new audio and a new Listening version are main's too, heard alike, so they
        # are kept once.
        for results, gpus in ((new_build, 1), (new_audio, 2), (new_listening, 2)):
            (clip,) = results["scenarios"][0]["test_clips"]
            assert (clip["name"], clip["tcpwer"], clip["card"]) == ("typical-table-1", 0.0, "NVIDIA RTX A4000")
            assert results["not_scored"] == []
            # Each GPU ran a minute at $0.60 an hour.
            remake = results["remake"]
            assert (remake["test_clips_remade"], remake["test_clips"], remake["gpus"], remake["cost_dollars"]) == (
                1,
                1,
                gpus,
                f"0.0{gpus}",
            )
            assert remake["stopped_at_its_quote"] is False
        assert len(hearings_on(shelf)) == len(before) + 2
        assert set(before) < set(hearings_on(shelf))
        assert len(hearings_on(older_shelf)) == len(older) + 1
        assert set(older) < set(hearings_on(older_shelf))
        assert (
            "Remade on 1 rented GPU the Recorded hearings of 1 of 1 Test clips for try-it and 0 for main, about $0.01 "
            "by price × time." in summary
        )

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
    def test_up_to_4_gpus_on_the_cheapest_cards_under_the_highest_affordable_price_share_a_remake_going_ahead_on_fewer_if_fewer_are_free(
        self, tmp_path: Path
    ) -> None:
        four_clips = replace(TINY_TABLE_OF_FOUR, clips=4)
        shelf, made = set_made([four_clips], source_meetings(), tmp_path)
        mains_hearings_kept(shelf, made, [four_clips], tmp_path)
        # The branch's remake on 4 GPUs takes a little over 4 starts of 3 minutes, 0.2 GPU hours, so a $0.18 Rental limit
        # affords at most about $0.90 an hour: the L40S, under the $1.00 Price limit, is over it.
        l40s = Card("NVIDIA L40S", Decimal("0.95"))
        limits = replace(OWNERS_LIMITS, rental=Decimal("0.18"))

        def remade_on(*free: tuple[Card, int]) -> tuple[dict[str, Any], list[Card]]:
            """The results file of a Bench run on a fresh Home shelf holding the set, with only `free` GPUs of each
            Card under the highest affordable price free and any number above it, and the Card of each GPU it
            rented."""
            fresh = FakeHomeShelf(SteppedClock())
            for name, content in shelf.files.items():
                fresh.put(name, content)
            offered = [OVER_THE_LIMIT, l40s, *(card for card, _ in free)]
            runpod = rented_gpus(fresh, [four_clips], model_2_hears_every_word, offered)
            for card, gpus in free:
                runpod.has_free(card, gpus)
            ran = bench_run(fresh, made, [four_clips], tmp_path, runpod, Commit(MODEL_2), limits=limits)
            results, _ = results_of(ran)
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
        mains_hearings_kept(shelf, made, [two_clips], tmp_path)
        mains = hearings_on(shelf)

        # One GPU hears the first clip and the other fails on the second, each after a minute at $0.60 an hour.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-2":
                raise RuntimeError("the GPU ran out of memory")
            return model_2_hears_every_word(clip)

        runpod = rented_gpus(shelf, [two_clips], listener_for)
        outcome = bench_run(shelf, made, [two_clips], tmp_path, runpod, Commit(MODEL_2))

        assert isinstance(outcome, Stopped)
        assert "the GPU ran out of memory" in outcome.reason
        assert "about $0.02 spent by price × time" in outcome.reason
        assert runpod.running == {}
        # A stopped run's result doesn't say which clips' hearings it kept, so the kept hearing is read through
        # Hearing's interface to see that it is the finished clip's, heard on the A4000.
        (kept,) = set(hearings_on(shelf)) - set(mains)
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
        assert set(runpod.ended) == {"gpu-1", "gpu-2", "gpu-3", "gpu-4"}
        assert (scoreboard.folder / "gpu-1.runpod.log").exists()
        assert not (scoreboard.folder / "gpu-2.runpod.log").exists()
        assert results["remake"]["runpod_logs_not_kept"] == ["gpu-2"]
        assert "The Runpod log of gpu-2 couldn't be kept" in summary

    def test_a_remake_that_reaches_its_quote_from_each_gpus_rental_ends_every_gpu_keeps_its_finished_clips_and_names_the_rest_unscored(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(SHORT_TABLE_OF_FOUR, clips=2)
        shelf, made = set_made([two_clips], table_of(), tmp_path)
        mains_hearings_kept(shelf, made, [two_clips], tmp_path)

        # The first GPU rented never finishes the first clip; the second hears the second. RunPod takes a minute to
        # answer each rental, billing from the ask.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-1":
                raise NeverEnds
            return model_2_hears_every_word(clip)

        runpod = rented_gpus(shelf, [two_clips], listener_for)
        runpod.answers_rentals_after(60)
        results, summary = results_of(bench_run(shelf, made, [two_clips], tmp_path, runpod, Commit(MODEL_2)))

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
        assert "Remade on 2 rented GPUs the Recorded hearings of 1 of 2 Test clips for try-it and 0 for main" in summary
        assert "Not scored on try-it: typical-table-1" in summary

    def test_a_second_bench_run_remaking_at_the_same_time_leaves_the_first_runs_gpu_running(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        commands = itertools.count()
        running_once_the_second_run_ended: list[str] = []
        second_runs: list[Report | Stopped] = []

        # While the first run's GPU hears its clip, a second run, on a branch with a newer model build, remakes its own.
        def hear(sent: Mapping[str, bytes], secrets: Mapping[str, str]) -> str | None:
            builds = MODEL_2 if next(commands) == 0 else MODEL_3
            if builds == MODEL_2:
                second = tmp_path / "second"
                second_runs.append(bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], second, runpod, Commit(MODEL_3)))
                running_once_the_second_run_ended.extend(runpod.running)
            return on_a_rented_gpu([SHORT_TABLE_OF_FOUR], shelf, {"try-it": hearing(nothing, builds)})(sent, secrets)

        runpod.runs_commands_as(hear)
        first = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, Commit(MODEL_2))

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
        mains_hearings_kept(shelf, made, [two_clips], tmp_path)
        runpod = FakeRunPod([A4000], SteppedClock())

        # While both rented GPUs work, the owner presses Ctrl-C, and neither GPU's work ever ends on its own.
        def stopped_while_working(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            if len(runpod.running) == 2 and not runpod.ended:
                os.kill(os.getpid(), signal.SIGINT)
            raise NeverEnds

        runpod.runs_commands_as(stopped_while_working)

        with ctrl_c_at_the_keyboard(), pytest.raises(KeyboardInterrupt):
            bench_run(shelf, made, [two_clips], tmp_path, runpod, Commit(MODEL_2))

        assert runpod.running == {}
        assert set(runpod.ended) == {"gpu-1", "gpu-2"}


# A Card far dearer than the Bench's Price limit, $100 a minute, so any remake on it is quoted past the owner's Rental
# and Day limits.
B200 = Card("NVIDIA B200", Decimal("6000.00"))
# The owner's limits with the Price limit raised to the B200's price, so only the Rental and Day limits stop it.
LIMITS_FOR_THE_B200 = replace(OWNERS_LIMITS, price=B200.dollars_per_hour)
# A Card a session's GPU runs on, above the Bench's Price limit: $3 an hour.
H100 = Card("NVIDIA H100 80GB HBM3", Decimal("3.00"))


class TestTheOwnersLimits:
    def test_a_quote_past_a_limit_rents_nothing_and_names_the_limit_and_by_how_much(self, tmp_path: Path) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        # Main's hearings were remade the day before, so what that cost isn't today's.
        mains_hearings_kept(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)

        def quoted(reason: str) -> Decimal:
            """The quote a stopped remake names, in dollars."""
            found = re.search(r"quoted at \$([0-9.]+) on 1 GPU on the cheapest Card", reason)
            assert found, reason
            return Decimal(found[1])

        # The Rental and Day limits: nothing has been charged today, so the quote on the B200 passes the $5 Rental
        # limit by itself less $5, and the $10 Day limit by itself less $10.
        runpod = rented_gpus(shelf, [SHORT_TABLE_OF_FOUR], model_2_hears_every_word, (B200,))
        asyncio.run(runpod.clock.sleep(DAY))
        over_the_rental = bench_run(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, Commit(MODEL_2), limits=LIMITS_FOR_THE_B200
        )
        assert isinstance(over_the_rental, Stopped)
        quote = quoted(over_the_rental.reason)
        assert (
            f"A remake of 1 Test clip is quoted at ${quote:.2f} on 1 GPU on the cheapest Card, the NVIDIA B200: "
            f"${quote - 5:.2f} over the $5 Rental limit; ${quote - 10:.2f} over the $10 Day limit, with the $0.00 "
            "RunPod has charged the account today. So nothing was rented." in over_the_rental.reason
        )
        assert runpod.ended == {}

        # The Price limit: the B200 costs $5,999.00 an hour more than the owner's $1.00.
        over_the_price = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, Commit(MODEL_2))
        assert isinstance(over_the_price, Stopped)
        assert "$5999.00 an hour over the $1.00 Price limit" in over_the_price.reason
        assert runpod.ended == {}

        # The Day limit: a session has run 3 hours 20 minutes today on a $3 Card, $10 charged, the whole Day limit, so
        # a remake on the A4000 passes it by its whole quote, and nothing else.
        runpod = rented_gpus(shelf, [SHORT_TABLE_OF_FOUR], model_2_hears_every_word)
        asyncio.run(runpod.clock.sleep(DAY))
        session = asyncio.run(runpod.rent(H100, SESSION))
        asyncio.run(runpod.clock.sleep(200 * 60))
        over_the_day = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, Commit(MODEL_2))
        assert isinstance(over_the_day, Stopped)
        quote = quoted(over_the_day.reason)
        assert quote > 0
        assert (
            f"the NVIDIA RTX A4000: ${quote:.2f} over the $10 Day limit, with the $10.00 RunPod has charged the account "
            "today. So nothing was rented." in over_the_day.reason
        )
        assert list(runpod.running) == [session]

        # What the Bench's own rentals cost by price and time counts towards the Day limit before RunPod bills it: a
        # first remake on the B200, held to no limit it meets, runs its whole quote, which RunPod hasn't billed. A
        # second like it, held to a Day limit of what the first cost, passes it by its own whole quote.
        runpod = FakeRunPod([B200], SteppedClock())
        asyncio.run(runpod.clock.sleep(DAY))
        runpod.posts_billing_no_further()

        def never_ends(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            raise NeverEnds

        runpod.runs_commands_as(never_ends)
        no_limit_met = Limits(price=B200.dollars_per_hour, rental=Decimal(10**9), day=Decimal(10**9))
        first = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, Commit(MODEL_2), limits=no_limit_met)
        results, summary = results_of(first)
        remake = results["remake"]
        first_quote = remake["quote_dollars"]
        assert (remake["cost_dollars"], remake["runpod_billed_dollars_so_far"]) == (first_quote, "0.00")
        assert (
            "Remade on 1 rented GPU the Recorded hearings of 0 of 1 Test clips for try-it and 0 for main, about "
            f"${first_quote} by price × time, stopping at its ${first_quote} quote." in summary
        )

        second = bench_run(
            shelf,
            made,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            runpod,
            Commit(MODEL_3),
            limits=replace(no_limit_met, day=Decimal(first_quote)),
        )
        assert isinstance(second, Stopped)
        second_quote = quoted(second.reason)
        assert (
            f"${second_quote:.2f} over the ${first_quote} Day limit, with the ${first_quote} the Bench's own rentals "
            "have cost today" in second.reason
        )


class TestComparingWithMain:
    def test_a_branch_that_changes_nothing_shows_no_real_move(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        results, summary, _ = compared(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)

        # Both sides replay main's hearing, every word right, so every clip's difference is none.
        (scenario,) = results["comparison"]["scenarios"]
        assert scenario["tcpwer"] == {"main": 0.0, "branch": 0.0, "difference": 0.0, "range": [0.0, 0.0], "real": False}
        assert not scenario["final_typical_s"]["real"]
        assert not scenario["final_slowest_s"]["real"]
        assert results["remake"] is None
        assert "Better beyond what the Test clips can tell apart: nothing." in summary
        assert "Worse beyond what the Test clips can tell apart: nothing." in summary
        assert "- Typical table: 0.0% of words wrong, as on main" in summary

    def test_a_branch_that_makes_one_scenario_clearly_worse_marks_that_move_real_and_the_summary_lists_it_with_what_stayed_within_and_the_warnings(
        self, tmp_path: Path
    ) -> None:
        # Main hears every word. The branch's new model build hears 2 words nobody said in the Noisy room's first clip
        # and 4 in its second, 10% and 20% of their 20 words said, after everyone has finished talking, so every word
        # said is shown as soon as on main. The Home shelf is past 15 GB.
        noisy = replace(TABLE_OF_FOUR, scenario=NOISY_ROOM.scenario, seed=NOISY_ROOM.seed, clips=2)
        extra = {"noisy-room-1": "oak pine", "noisy-room-2": "oak pine elm yew"}

        def extra_words_in_the_noisy_room(clip: Clip) -> list[Said]:
            nobody = [Said("nobody", 35.0, extra[clip.name], heard_by=dict.fromkeys(clip.phones, 0.1))]
            return heard_as_said(clip) + (nobody if clip.name in extra else [])

        shelf, made = set_made([noisy], table_of(), tmp_path)
        shelf.elsewhere_bytes = 16_000_000_000
        results, summary, _ = compared(
            shelf, made, [noisy], tmp_path, MODEL_2, extra_words_in_the_noisy_room, heard_as_said
        )

        (noisy_room,) = results["comparison"]["scenarios"]
        assert noisy_room["test_clips"] == 2
        assert noisy_room["tcpwer"]["real"]
        assert noisy_room["tcpwer"]["range"] == [0.1, 0.2]
        assert not noisy_room["final_slowest_s"]["real"]
        assert noisy_room["differences_by_test_clip"]["noisy-room-2"]["tcpwer"] == 0.2
        # The other numbers have no mark.
        assert "real" not in noisy_room["extra"]
        assert (
            "Worse beyond what the Test clips can tell apart:\n\n- Noisy room: 15.0% of words wrong, up from 0.0% on "
            "main (+15.0 points; 95% range +10.0 to +20.0 points)" in summary
        )
        assert "Better beyond what the Test clips can tell apart: nothing." in summary
        assert (
            "Within what the Test clips can tell apart:\n\n- Noisy room: Phones first showed words typically 1.20 s "
            "after they were said, as on main" in summary
        )
        assert (
            "- Noisy room: Phones showed the slowest one word in ten final 2.70 s after it was said, as on main"
            in summary
        )
        assert "15.0% extra against 0.0%" in summary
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


def mains_newest_kept(shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod) -> dict[str, Any]:
    """Main's side in the results file of a run of the table of four on the branch "try-it" with main's latest commit
    played beside it, kept as main's newest result, a second after the test's last, on the machine `ONE_MACHINE`,
    remaking stale hearings on GPUs rented from `runpod`."""
    results, _ = beside_main(shelf, made, tmp_path, runpod, with_main=True)
    mains: dict[str, Any] = results["main"]
    assert mains["kept_as_mains_newest_result"]
    return mains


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


# Main's commit, as the Surroundings' fake names it.
MAINS_COMMIT = "main's commit"
# What a summary's first line says when a branch's run played main for want of a usable main result.
NO_MAIN_RESULT = "Main was played: no earlier full run on this Mac played main's code."


def nothing_kept(shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod) -> None:
    """No earlier run on the Mac played main's code."""


def kept_in_an_older_layout(shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod) -> None:
    """Main's newest result kept by an earlier run, its results file then rewritten in an older layout."""
    mains_newest_kept(shelf, made, tmp_path, runpod)
    written_in_an_older_layout(tmp_path / ONE_MACHINE)


def kept_by_code_with_other_measures(shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod) -> None:
    """Main's newest result kept by an earlier run, its results file then rewritten as code with other Measures would
    have written it."""
    mains_newest_kept(shelf, made, tmp_path, runpod)
    written_by_code_with_other_measures(tmp_path / ONE_MACHINE)


def kept_on_another_set(shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod) -> None:
    """Main's newest result kept by an earlier run on another Test clip set, its hearings remade on the same shelf."""
    other = replace(SHORT_TABLE_OF_FOUR, seed=SHORT_TABLE_OF_FOUR.seed + 1)
    _, other_made = recorded([other], tmp_path, heard_as_said, shelf=shelf)
    beside_main(shelf, other_made, tmp_path, runpod, scenarios=[other], with_main=True)


def kept_by_a_quick_look_alone(shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod) -> None:
    """Main's newest result kept only by a Quick look, which holds too few clips for a full run."""
    results_of(quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod.clock, with_main=True))


class TestMainsNewestResult:
    def test_a_branch_run_plays_only_the_branch_against_mains_newest_result_naming_its_commit_and_the_commits_main_has_gained_since(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        # No GPU is offered, so a side with no Recorded hearing kept couldn't be played.
        runpod = FakeRunPod([], SteppedClock())
        first = mains_newest_kept(shelf, made, tmp_path, runpod)

        # Main's code is now at a model build with no Recorded hearing, which it couldn't play.
        gained = ["Hear with speech model 2", "Tidy the Front desk"]
        second, summary = beside_main(shelf, made, tmp_path, runpod, mains_builds=MODEL_2, main_gained=gained)
        # Then main has gained nothing since.
        _, current_summary = beside_main(shelf, made, tmp_path, runpod, mains_builds=MODEL_2)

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
        assert (
            f"Main's scores are main's newest result, played from {MAINS_COMMIT}, main's latest commit."
            in current_summary
        )
        assert runpod.ended == {}

    @pytest.mark.parametrize(
        ("kept", "why"),
        [
            (nothing_kept, NO_MAIN_RESULT),
            (
                kept_in_an_older_layout,
                "Main was played: main's newest result is in an older layout of the results file, which is no longer "
                "read.",
            ),
            (
                kept_by_code_with_other_measures,
                "Main was played: main's newest result was made by code with other Measures than this code's, so it "
                "isn't read.",
            ),
            (kept_on_another_set, "Main was played: main's newest result was played on another Test clip set."),
            (kept_by_a_quick_look_alone, NO_MAIN_RESULT),
        ],
    )
    def test_without_a_usable_main_result_a_branch_run_plays_main_says_why_first_and_the_next_run_reuses_it(
        self, tmp_path: Path, kept: Callable[[FakeHomeShelf, str, Path, FakeRunPod], None], why: str
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        kept(shelf, made, tmp_path, runpod)

        played, played_summary = beside_main(shelf, made, tmp_path, runpod)
        later, later_summary = beside_main(shelf, made, tmp_path, runpod)

        assert (played["main"]["scores"], played["scores"]) == ("played", "played")
        assert played_summary.startswith(f"{why}\n\n# The Bench on try-it against main, ")
        assert later["main"]["scores"] == "reused"
        assert later["main"]["scenarios"] == played["main"]["scenarios"]
        assert not later_summary.startswith("Main was played")
        assert runpod.ended == {}

    def test_a_branch_run_that_reused_mains_newest_result_is_never_itself_taken_as_mains_newest_result(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        mains_newest_kept(shelf, made, tmp_path, runpod)
        reused, _ = beside_main(shelf, made, tmp_path, runpod)

        # The run that played main's code is gone; only the branch run that reused its result is left.
        mains_run, _ = sorted((tmp_path / ONE_MACHINE / "runs").iterdir())
        shutil.rmtree(mains_run)
        later, summary = beside_main(shelf, made, tmp_path, runpod)

        assert reused["main"]["scores"] == "reused"
        assert later["main"]["scores"] == "played"
        assert summary.startswith(f"{NO_MAIN_RESULT}\n\n")

    def test_with_main_plays_mains_current_code_beside_the_branch_and_the_next_run_reuses_its_result(
        self, tmp_path: Path
    ) -> None:
        # Main's newest result heard every word; main's code now hears with speech model 2, which misses the last 2 of
        # each clip's.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)
        runpod = FakeRunPod([A4000], SteppedClock())
        mains_newest_kept(shelf, made, tmp_path, runpod)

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

    def test_a_branchs_scores_are_never_used_as_mains(self, tmp_path: Path) -> None:
        # Main hears every word; the branch "try-model-2"'s new model build misses the last 2 of each clip's.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)
        runpod = FakeRunPod([A4000], SteppedClock())
        mains = mains_newest_kept(shelf, made, tmp_path, runpod)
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
    return start_a_bench_run(mac, ToPlay(scenarios, made, FIRST_OF_EACH_SCENARIO, with_main), surroundings)


class TestQuickLook:
    def test_a_quick_look_plays_the_first_clip_of_each_scenario_on_both_sides_fetching_no_other(
        self, tmp_path: Path
    ) -> None:
        typical = replace(SHORT_TABLE_OF_FOUR, clips=2)
        noisy = replace(typical, scenario=NOISY_ROOM.scenario, seed=NOISY_ROOM.seed)
        shelf, made = recorded([typical, noisy], tmp_path, heard_as_said)
        # The Mac lets its copy of the set go, as a new Mac has none.
        shutil.rmtree(tmp_path / "bench machine")
        shelf.fetched.clear()

        results, _ = results_of(quick_look_at(shelf, made, [typical, noisy], tmp_path, SteppedClock()))

        played = [[clip["name"] for clip in scenario["test_clips"]] for scenario in results["scenarios"]]
        mains = [[clip["name"] for clip in scenario["test_clips"]] for scenario in results["main"]["scenarios"]]
        assert played == mains == [["typical-table-1"], ["noisy-room-1"]]
        fetched = {name.split("/")[2] for name in shelf.fetched if name.startswith(f"test-clip-sets/{made}/")}
        assert fetched == {"set.json", "typical-table-1", "noisy-room-1"}

    def test_a_quick_look_with_a_stale_hearing_says_the_change_needs_a_full_bench_run_and_never_rents(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        hearings = hearings_on(shelf)

        # The branch's new model build has no Recorded hearing yet.
        ran = quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, SteppedClock(), builds=MODEL_2)

        assert isinstance(ran, Stopped)
        assert "this change needs a full Bench run" in ran.reason
        assert hearings_on(shelf) == hearings

    def test_a_quick_look_against_a_full_runs_main_result_says_how_many_got_better_as_a_hint_with_no_real_move(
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
        # A full run keeps main's newest result, which the Quick look reads for its few clips.
        runpod = FakeRunPod([], SteppedClock())
        beside_main(shelf, made, tmp_path, runpod, scenarios=scenarios, with_main=True)

        results, summary = results_of(quick_look_at(shelf, made, scenarios, tmp_path, runpod.clock, builds=MODEL_2))

        assert results["main"]["scores"] == "reused"
        assert summary.startswith(f"{HINT}\n\n# Quick look on try-it against main, ")
        assert f"Main's scores are main's newest result, played from {MAINS_COMMIT}, main's latest commit." in summary
        assert "- Noisy room: 0.0% of words wrong, down from 20.0% on main" in summary
        assert "1 of 2 Scenarios better." in summary
        assert "beyond what the Test clips can tell apart" not in summary
        assert "95% range" not in summary
        assert summary.endswith(f"{HINT}\n")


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
    @pytest.mark.parametrize("with_main", [False, True])
    def test_a_full_bench_run_or_a_quick_look_on_main_is_refused_saying_to_run_it_on_a_branch(
        self, tmp_path: Path, with_main: bool
    ) -> None:
        shelf, made = set_made([SHORT_TABLE_OF_FOUR], table_of(), tmp_path)
        runpod = FakeRunPod([A4000], SteppedClock())

        full_run = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, branch="main", with_main=with_main)
        quick_look = quick_look_at(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod.clock, with_main=with_main, branch="main"
        )

        refused = Stopped("A Bench run compares a branch with main: run it on a branch.")
        assert (full_run, quick_look) == (refused, refused)
        # Refused at start-up: the set wasn't even fetched, so nothing was played or rented.
        assert not (tmp_path / "bench machine").exists()
        assert runpod.running == {}

    def test_when_mains_code_cant_open_the_branchs_test_clip_set_the_branch_is_played_alone_saying_why_first_with_a_dash_for_main_and_nothing_kept_as_mains(
        self, tmp_path: Path
    ) -> None:
        # The branch remade the set from a recipe main's code doesn't have, as when it adds a Scenario.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        older_recipe = replace(SHORT_TABLE_OF_FOUR, seed=SHORT_TABLE_OF_FOUR.seed + 1)
        main = CheckedOut([older_recipe], tmp_path / "checkouts", mains_checkout(tmp_path))
        here = Commit(code=changed_branch(tmp_path))

        alone = bench_run(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, here, main, bench=tmp_path / ONE_MACHINE
        )
        # Main's code can open the set again, as once the branch has merged.
        later, _ = results_of(started_on_a_branch(shelf, made, tmp_path, runpod))

        results, summary = results_of(alone)
        assert summary.startswith(
            "Main wasn't played: its code can't open this Test clip set, as when the branch adds a Scenario, so the "
            "branch is shown alone, with — for main. Main's own Bench said: "
        )
        assert "was made from other recipes than the code's for Typical table" in summary.split("\n\n")[0]
        assert "- Typical table: 0.0% of words wrong against — on main" in summary
        assert "against — on main; ADR 100 allows $1.00: passed." in summary
        assert "Not scored on main" not in summary
        assert (results["main"]["scores"], results["main"]["kept_as_mains_newest_result"]) == ("not played", False)
        assert results["main"]["scenarios"][0]["test_clips"] == []
        assert later["main"]["scores"] == "played"
        assert runpod.ended == {}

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


# A tiny Typical table whose one Test clip seats the four people of meeting-0 and meeting-1 of the twenty above.
OF_MEETINGS_0_AND_1 = replace(tiny(TYPICAL_TABLE), source_meetings=("meeting-0", "meeting-1"))


def tuning_from(*meetings: str) -> Recipe:
    """The Tuning clip set's recipe, quick to compose: two tiny clips of four people from `meetings`."""
    return replace(tiny(TUNING_TABLE), clips=2, source_meetings=meetings)


def a_tuning_clip_set(tmp_path: Path) -> tuple[FakeHomeShelf, str, Recipe, str]:
    """A new Home shelf holding a Test clip set of `OF_MEETINGS_0_AND_1` and, kept beside it by its own command, a
    Tuning clip set of two tiny clips from meeting-2 to meeting-4: the shelf, the Test clip set's fingerprint, and the
    Tuning clip set's recipe and fingerprint."""
    shelf, made = set_made([OF_MEETINGS_0_AND_1], source_meetings(), tmp_path)
    making = tmp_path / "remaking machine"
    test_clip_set = open_test_clip_set([OF_MEETINGS_0_AND_1], made, shelf, making)
    assert not isinstance(test_clip_set, Stopped), test_clip_set
    tuning = tuning_from("meeting-2", "meeting-3", "meeting-4")
    kept = keep_tuning_clip_set([tuning], source_meetings(), test_clip_set, shelf, making)
    assert isinstance(kept, str), kept
    return shelf, made, tuning, kept


def tuning_hearings_remade(
    shelf: FakeHomeShelf,
    tuning: Recipe,
    made: str,
    tmp_path: Path,
    runpod: FakeRunPod,
    limits: Limits = OWNERS_LIMITS,
) -> str | Stopped:
    """What the Bench's command that remakes the Tuning clip set's Recorded hearings says, started on the branch
    "try-it" of this checkout's code, of the set `made` from `tuning` on `shelf`, remaking those it lacks on GPUs
    rented from `runpod`, on its clock, within `limits`, on a Mac of its own."""
    surroundings = FakeSurroundings(shelf, "try-it")
    mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
    return remake_tuning_hearings(mac, TuningClips([tuning], made, GpuRenting(runpod, {}, limits)), surroundings)


class TestTheTuningClipSet:
    def test_the_tuning_clip_set_is_kept_only_from_source_meetings_whose_people_are_in_no_test_clip(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([OF_MEETINGS_0_AND_1], source_meetings(), tmp_path)
        making = tmp_path / "remaking machine"
        test_clip_set = open_test_clip_set([OF_MEETINGS_0_AND_1], made, shelf, making)
        assert not isinstance(test_clip_set, Stopped), test_clip_set
        overlapping, apart = tuning_from("meeting-1", "meeting-2", "meeting-3"), tuning_from("meeting-2", "meeting-4")

        refused = keep_tuning_clip_set([overlapping], source_meetings(), test_clip_set, shelf, making)
        kept = keep_tuning_clip_set([apart], source_meetings(), test_clip_set, shelf, making)

        assert refused == Stopped(
            "The Tuning clip set wasn't made: meeting-1's people person-2 and person-3 are in a Test clip. Its Source "
            "meetings must be from AMI sets none of whose people are in any Test clip."
        )
        assert isinstance(kept, str), kept
        tuning = open_test_clip_set([apart], kept, shelf, making)
        assert not isinstance(tuning, Stopped), tuning
        heard = {line.speaker for clip in tuning.test_clips() for line in clip.answer_key}
        assert heard == {"person-4", "person-5", "person-8", "person-9"}

    def test_the_tuning_clip_sets_recorded_hearings_are_remade_once_quoted_first_within_the_owners_limits_every_gpu_ended(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        shelf, _, tuning, made = a_tuning_clip_set(tmp_path)
        runpod = rented_gpus(shelf, [tuning], hears_every_word)
        # Another Mac, sharing the Home shelf, whose RunPod offers only a Card past the owner's limits.
        dear = rented_gpus(shelf, [tuning], hears_every_word, (B200,))
        printed = tmp_path / "printed"
        printing_to(printed, monkeypatch)

        first = tuning_hearings_remade(shelf, tuning, made, tmp_path, runpod)
        quoted = printed_line(printed, "A remake of")
        second = tuning_hearings_remade(shelf, tuning, made, tmp_path, runpod)
        on_the_dear_card = tuning_hearings_remade(shelf, tuning, made, tmp_path, dear, LIMITS_FOR_THE_B200)

        assert isinstance(first, str), first
        assert re.fullmatch(
            r"Remade on 2 rented GPUs the Recorded hearings of 2 of 2 Tuning clips, about \$0\.\d\d by price × time\.",
            first,
        ), first
        assert (
            second
            == on_the_dear_card
            == (
                "Every one of the 2 Tuning clips already has a Recorded hearing that replays with this code, so nothing "
                "was rented."
            )
        )
        assert quoted is not None and re.fullmatch(
            r"A remake of 2 Tuning clips is quoted at \$0\.\d\d on 2 GPUs on the cheapest Card, the NVIDIA RTX A4000, "
            r"and at most \$\d+\.\d\d on any Card it may rent, within the owner's limits; renting now\.",
            quoted,
        ), quoted
        assert [line for line in printed.read_text().splitlines() if line.startswith("A remake of")] == [quoted]
        assert (len(runpod.ended), runpod.running, dear.ended) == (2, {}, {})
        assert len(hearings_on(shelf)) == 2

    def test_a_remake_of_the_tuning_clip_sets_recorded_hearings_quoted_past_a_limit_rents_nothing(
        self, tmp_path: Path
    ) -> None:
        shelf, _, tuning, made = a_tuning_clip_set(tmp_path)
        runpod = rented_gpus(shelf, [tuning], hears_every_word, (B200,))

        stopped = tuning_hearings_remade(shelf, tuning, made, tmp_path, runpod, LIMITS_FOR_THE_B200)

        assert isinstance(stopped, Stopped)
        assert "A remake of 2 Tuning clips is quoted at $" in stopped.reason
        assert "over the $5 Rental limit" in stopped.reason
        assert "So nothing was rented." in stopped.reason
        assert (runpod.ended, hearings_on(shelf)) == ({}, [])

    def test_a_bench_run_of_the_test_clips_or_a_quick_look_never_plays_the_tuning_clip_set(
        self, tmp_path: Path
    ) -> None:
        shelf, made, tuning, tuning_set = a_tuning_clip_set(tmp_path)
        tuning_hearings_remade(shelf, tuning, tuning_set, tmp_path, rented_gpus(shelf, [tuning], hears_every_word))
        shelf.fetched.clear()

        runpod = rented_gpus(shelf, [OF_MEETINGS_0_AND_1], hears_every_word)
        full_run = bench_run(shelf, made, [OF_MEETINGS_0_AND_1], tmp_path, runpod)
        quick_look = quick_look_at(shelf, made, [OF_MEETINGS_0_AND_1], tmp_path, runpod.clock)

        for ran in (full_run, quick_look):
            results, _ = results_of(ran)
            played = [clip["name"] for scenario in results["scenarios"] for clip in scenario["test_clips"]]
            assert played == ["typical-table-1"]
        assert not [name for name in shelf.fetched if name.startswith(f"test-clip-sets/{tuning_set}/")]


def tuned(shelf: FakeHomeShelf, tuning: Recipe, made: str, tmp_path: Path, *values: str) -> str | Stopped:
    """What the Bench's tuning command says, started on the branch "try-it" of this checkout's code, of the Tuning
    clip set `made` from `tuning` on `shelf`, given `values` as its arguments, on a Mac of its own, which rents
    nothing."""
    surroundings = FakeSurroundings(shelf, "try-it")
    mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", SteppedClock())
    return tune(mac, TuningValues([tuning], made, values), surroundings)


def a_tuning_clip_set_heard(tmp_path: Path) -> tuple[FakeHomeShelf, Recipe, str]:
    """A new Home shelf holding a Tuning clip set of two tiny clips, each with a Recorded hearing in which every word is
    heard as said, as `remake_tuning_hearings` made it: the shelf, the set's recipe and its fingerprint."""
    shelf, _, tuning, made = a_tuning_clip_set(tmp_path)
    remade = tuning_hearings_remade(shelf, tuning, made, tmp_path, rented_gpus(shelf, [tuning], hears_every_word))
    assert isinstance(remade, str), remade
    return shelf, tuning, made


def at(report: str, value: str) -> str:
    """The part of a tuning `report` under the heading naming the dial at `value`, as "Word bonus 0.25", with today's
    value beside it, whatever today's is, up to the next heading."""
    part = re.search(rf"\n## {re.escape(value)} \(today's[^)]*\)\n(.*?)(?=\n## |\Z)", report, re.DOTALL)
    assert part, report
    return part[1]


class TestTuning:
    def test_the_tuning_command_reports_each_values_measures_and_limits(self, tmp_path: Path) -> None:
        shelf, tuning, made = a_tuning_clip_set_heard(tmp_path)

        report = tuned(shelf, tuning, made, tmp_path, "word-bonus=0.25,0.75")

        assert isinstance(report, str), report
        assert report.startswith("# Tuning on try-it, ")
        for value in ("Word bonus 0.25", "Word bonus 0.75"):
            part = at(report, value)
            assert re.search(r"- Typical table for tuning: \d+\.\d% of words wrong\.", part), part
            for unmarked in (
                "wrong whoever said them",
                "taken from a Phone other than the one that heard its speaker best",
                "Overheard copies",
                "of short replies credited to their speaker's voice",
                "shown lines' voice changes per 100 Saved lines",
            ):
                assert unmarked in part, part
            for limited in (
                r"Phones first showed words typically \d\.\d\d s after they were said; ADR 100 allows 1\.00 s: "
                r"(passed|broken)",
                r"Phones showed words final typically \d\.\d\d s after they were said; ADR 100 allows 3\.00 s: "
                r"(passed|broken)",
                r"Phones took back \d\.\d\d shown words for each final word; ADR 100 allows under 0\.20: "
                r"(passed|broken)",
                r"a room of 10 Phones costs \$\d+\.\d\d an hour on an NVIDIA RTX A4000; ADR 100 allows \$1\.00: "
                r"(passed|broken)",
            ):
                assert re.search(limited, part), part
            assert "main" not in part

    def test_a_value_given_reaches_the_replay_so_two_values_give_their_own_reports(self, tmp_path: Path) -> None:
        shelf, tuning, made = a_tuning_clip_set_heard(tmp_path)

        report = tuned(shelf, tuning, made, tmp_path, "joining-line=1,-1")

        assert isinstance(report, str), report
        headline = r"- Typical table for tuning: (\d+\.\d)% of words wrong\."
        never_joined = re.search(headline, at(report, "Joining line 1"))
        # Every voice is at least -1 like any other, so all are joined into one, and most words credited to the wrong
        # person.
        all_joined = re.search(headline, at(report, "Joining line -1"))
        assert never_joined and all_joined, report
        assert float(all_joined[1]) > float(never_joined[1]), report

    def test_values_the_recorded_hearings_cant_be_replayed_at_are_refused_with_a_plain_reason(
        self, tmp_path: Path
    ) -> None:
        shelf, tuning, made = a_tuning_clip_set_heard(tmp_path)

        too_many = tuned(shelf, tuning, made, tmp_path, "kept-guesses=1,1000")
        no_such_dial = tuned(shelf, tuning, made, tmp_path, "loudness=2")
        not_a_number = tuned(shelf, tuning, made, tmp_path, "word-bonus=lots")

        assert isinstance(too_many, Stopped)
        assert re.fullmatch(
            r"Kept guesses can't be 1000: each Recorded hearing keeps only the speech model's \d+ likeliest guesses, so "
            r"no more can be kept without remaking every one\.",
            too_many.reason,
        ), too_many
        assert isinstance(no_such_dial, Stopped) and no_such_dial.reason.startswith("The Bench can't tune loudness=2.")
        assert isinstance(not_a_number, Stopped) and not_a_number.reason.startswith("Word bonus can't be lots")

    def test_the_tuning_command_never_rents_and_stops_when_the_tuning_clips_have_no_recorded_hearings(
        self, tmp_path: Path
    ) -> None:
        shelf, _, tuning, made = a_tuning_clip_set(tmp_path)

        stopped = tuned(shelf, tuning, made, tmp_path, "beam=50,100")

        assert isinstance(stopped, Stopped)
        assert stopped.reason.startswith("Not every Tuning clip has a Recorded hearing that replays with this code: ")
        assert stopped.reason.endswith(
            "Remake them first with scripts/bench remake-tuning-hearings. Nothing was tuned, and nothing rented."
        )
        assert hearings_on(shelf) == []
