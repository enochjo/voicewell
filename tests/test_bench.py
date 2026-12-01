"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf,
RunPod and the clock faked, and the Listener's fake hearing a script the test writes on the GPUs the Bench rents
(ADR 70)."""

import asyncio
import itertools
import json
import multiprocessing
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import pytest

# The Bench's interface offers its commands with their outside systems handed in (see `voicewell.bench`): a run on the
# Mac, main's side of a comparison and the command a rented GPU runs, so these tests enter where its commands do.
from voicewell.bench import (
    NOISY_ROOM,
    OWNERS_LIMITS,
    SCENARIOS,
    TALKING_OVER_EACH_OTHER,
    TYPICAL_TABLE,
    BenchRentals,
    FakeHomeShelf,
    FakeSide,
    HearingsShelf,
    KeptHearing,
    Limits,
    Machine,
    Recipe,
    Remaking,
    Scoreboard,
    SourcePerson,
    Stopped,
    Commit,
    FakeSurroundings,
    TestClip as Clip,
    Turn,
    Word,
    PlayedHere,
    SideHere,
    compare_with_main,
    hear_on_this_gpu,
    open_test_clip_set,
    play_the_scenarios,
    quick_look,
    remake_test_clip_set,
    start_a_bench_run,
    try_install,
)
from voicewell.clock import Clock, SteppedClock
from voicewell.hearing import Listener
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.renting import SESSION, BenchJob, Card, FakeRunPod, NeverEnds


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


class TestTheTestClipSet:
    def test_a_bench_run_on_a_set_made_from_other_recipes_than_the_code_has_plays_and_rents_nothing_and_says_how_to_put_it_right(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([TINY_TABLE], source_meetings(), shelf, tmp_path / "remaking machine")
        runpod = FakeRunPod([A4000], SteppedClock())

        outcome = bench_run(shelf, made, [replace(TINY_TABLE, seed=TINY_TABLE.seed + 1)], tmp_path, runpod)

        assert outcome == Stopped(
            f"The Test clip set {made[:8]} was made from other recipes than the code's for Typical table, so nothing "
            "was played. Either remake the set with scripts/remake-test-clip-set and record its fingerprint as "
            "TEST_CLIP_SET, or put the recipes back."
        )
        assert runpod.ended == {}
        assert not (tmp_path / "runs").exists()


class TestTheScenarios:
    def test_remaking_the_set_composes_test_clips_for_each_of_the_six_scenarios(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([tiny(recipe) for recipe in SCENARIOS], source_meetings(), shelf, tmp_path / "m")

        opened = open_test_clip_set([tiny(recipe) for recipe in SCENARIOS], made, shelf, tmp_path / "m")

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


DAY = 24 * 60 * 60


def heard_as_said(clip: Clip, phone: int | None = None) -> list[Said]:
    """A script in which Phone `phone`, or every Phone of `clip` when none is given, hears every word of `clip`'s
    Answer key, from whoever said it, when they said it, every word as loud as the next on every Phone."""
    phones = [phone] if phone else range(1, len(clip.phones) + 1)
    return [
        Said(line.speaker, word.start_s, word.text, heard_by=dict.fromkeys(phones, 0.1))
        for line in clip.answer_key
        for word in line.words
    ]


# The models' builds the Listener's fake gives, unless a test stands in for others.
BUILDS = ("speech model 1", "diarizer 1")
# A new speech model build, as a branch might try.
MODEL_2 = ("speech model 2", "diarizer 1")
# The Card RunPod offers unless a test says otherwise, within the Bench's Price limit: 1 cent a minute.
A4000 = Card("NVIDIA RTX A4000", Decimal("0.60"))
# A dearer Card within the Bench's Price limit, and one a cent an hour above it.
L4 = Card("NVIDIA L4", Decimal("0.80"))
OVER_THE_LIMIT = Card("NVIDIA H100 80GB HBM3", OWNERS_LIMITS.price + Decimal("0.01"))
# This code's own checkout, which every checkout a test plays is copied from.
THIS_CHECKOUT = Path(__file__).parents[1]
# A file a checkout of main holds, and a branch's doesn't, so a rented GPU can tell which side's code it was sent.
MAINS_MARK = "src/main.txt"


def checkout_in(folder: Path, mains: bool = False) -> Path:
    """`folder`, made the first time it is asked for: a checkout of this code, its Python project, lock file and source
    as a Bench run plays them; main's when `mains` says, holding `MAINS_MARK`."""
    if not folder.exists():
        for name in ("pyproject.toml", "uv.lock"):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes((THIS_CHECKOUT / name).read_bytes())
        shutil.copytree(THIS_CHECKOUT / "src", folder / "src", ignore=shutil.ignore_patterns("__pycache__"))
        if mains:
            (folder / MAINS_MARK).write_text("main's code")
    return folder


def mains_checkout(tmp_path: Path) -> Path:
    """Main's checkout, shared by a test's runs."""
    return checkout_in(tmp_path / "main's code", mains=True)


def edit(checkout: Path, name: str) -> None:
    """Edits the file `name` in `checkout`, as a change that moves nothing it does would."""
    with (checkout / name).open("a") as file:
        file.write("\n# edited\n")


def rented_gpus(
    clock: SteppedClock,
    shelf: FakeHomeShelf,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    listener_for: Callable[[Clip], Listener],
    cards: Sequence[Card] = (A4000,),
    mains_listener_for: Callable[[Clip], Listener] | None = None,
) -> FakeRunPod:
    """RunPod offering `cards`, on `clock`, whose GPUs each remake the Recorded hearings they are asked for in this
    process, in a folder of their own, keeping them on `shelf`, each Test clip of `scenarios` heard by its Listener
    from `listener_for`; or, when a GPU is sent main's code, from `mains_listener_for`."""
    runpod = FakeRunPod(list(cards), clock)
    gpus = itertools.count(1)
    runpod.runs_commands_as(
        lambda files, _secrets: hear_on_this_gpu(
            files,
            scenarios,
            shelf,
            tmp_path / f"gpu-{next(gpus)}",
            mains_listener_for if mains_listener_for and MAINS_MARK in files else listener_for,
        )
    )
    return runpod


def played_here(
    shelf: FakeHomeShelf,
    tmp_path: Path,
    builds: tuple[str, ...] = BUILDS,
    branch: str = "main",
    checkout: Path | None = None,
) -> PlayedHere:
    """The branch named `branch`, played in the test's process from the Recorded hearings on `shelf` that the
    Listener's fake of `builds` would make; its code is `checkout`, by default one shared by the test's runs."""
    checkout = checkout or checkout_in(tmp_path / "branch's checkout")
    return PlayedHere(branch, "the branch's commit", shelf, builds, checkout)


def mains_side(shelf: FakeHomeShelf, tmp_path: Path, lacking: Sequence[str] = ()) -> FakeSide:
    """Main's side, its code main's checkout, from the Recorded hearings on `shelf` that the Listener's fake of
    `BUILDS` would make, answering lacking the measures named in `lacking`, as main's code would before it has them."""
    return FakeSide("main", "main's commit", shelf, BUILDS, mains_checkout(tmp_path), lacking)


def bench_run(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
    here: PlayedHere | None = None,
    main: PlayedHere | None = None,
    open_branches: Sequence[str] | None = None,
    owner: Callable[[str], bool] = lambda question: False,
    limits: Limits = OWNERS_LIMITS,
    runs: Path | None = None,
    card_kind: str | None = None,
) -> Scoreboard | Stopped:
    """A Bench run of `scenarios` in the set `made`, on a machine of its own, on `runpod`'s clock, of `here`, by
    default main as `played_here` plays it, compared with `main` when given, while `open_branches` are open, by default
    main and `here`'s branch. Stale Recorded hearings on `shelf` are remade on GPUs rented from `runpod` within the
    owner's `limits`, asking `owner` for a yes when a remake's quote doesn't fit the limits; by default no one is at the
    keyboard. Asked for the kind of Card named `card_kind`, by default none. Each run is kept apart, unless it is given
    the folder of `runs` to keep its results in beside others'. Every run of a test takes turns on one machine."""
    if runs is None:
        # The stepped clock names every run alike, so each run of a test gets a folder of its own, numbered.
        every_run = tmp_path / "runs"
        runs = every_run / str(len(list(every_run.glob("*"))) if every_run.exists() else 0)
    machine = Machine(shelf, tmp_path / "bench machine", runs, runpod.clock, tmp_path / "bench machine" / "turns")
    here = here or played_here(shelf, tmp_path)
    open_branches = open_branches or sorted({"main", here.name})
    remaking = Remaking(BenchRentals(runpod, shelf, runpod.clock, limits, owner), {})
    if main is None:
        return play_the_scenarios(machine, scenarios, made, card_kind, here, open_branches, remaking)
    return compare_with_main(machine, scenarios, made, card_kind, here, main, open_branches, remaking)


def played_from(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    builds: tuple[str, ...] = BUILDS,
    branch: str = "main",
    open_branches: tuple[str, ...] = ("main",),
    clock: SteppedClock | None = None,
    script: Callable[[Clip], list[Said]] = lambda clip: [],
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Bench run of `scenarios` in the set `made`, on a machine of its own,
    on `branch` while `open_branches` are open, at the time on `clock`, from the Recorded hearings on `shelf` that the
    Listener's fake of `builds` would make, remaking stale ones on GPUs whose Listener's fake of `builds` hears
    `script`. Each run is kept apart, and ends every GPU it rents."""
    runpod = rented_gpus(
        clock or SteppedClock(), shelf, scenarios, tmp_path, lambda clip: FakeListener(script(clip), builds)
    )
    here = played_here(shelf, tmp_path, builds, branch)
    scoreboard = bench_run(shelf, made, scenarios, tmp_path, runpod, here, open_branches=open_branches)
    assert isinstance(scoreboard, Scoreboard), scoreboard
    assert runpod.running == {}
    return json.loads((scoreboard.folder / "results.json").read_text()), scoreboard.summary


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
    shelf = shelf or FakeHomeShelf(SteppedClock())
    made = remake_test_clip_set(scenarios, table_of(), shelf, tmp_path / "remaking machine")
    played_from(shelf, made, scenarios, tmp_path, builds, script=script)
    return shelf, made


def played(
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    script: Callable[[Clip], list[Said]],
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Bench run of `scenarios`, made from the table of four, each Test clip
    played from a Recorded hearing remade on a rented GPU by the Listener's fake hearing it as `script` has it."""
    shelf = FakeHomeShelf(SteppedClock())
    made = remake_test_clip_set(scenarios, table_of(), shelf, tmp_path / "remaking machine")
    return played_from(shelf, made, scenarios, tmp_path, script=script)


# The Recorded hearings kept on the Home shelf are the state the Bench leaves its fake shelf in, which a test may check
# (CODING_STANDARDS.md, Tests), through the Hearings shelf, as the Bench sees them.
def hearings_on(shelf: FakeHomeShelf) -> list[KeptHearing]:
    """Every Recorded hearing kept on `shelf`."""
    hearings = HearingsShelf(shelf)
    return [kept for way in hearings.ways_kept() for kept in hearings.kept_of(way)]


def let_go_of_every_hearing(shelf: FakeHomeShelf) -> None:
    """Lets go of every Recorded hearing kept on `shelf`."""
    hearings = HearingsShelf(shelf)
    for way in hearings.ways_kept():
        hearings.let_go(way)


# Reaches inside the kept hearings, through Hearing's interface, because nothing at the seam makes a hearing whose
# Phone was placed differently while its audio stays the same: remaking the Test clip set changes both. This stands in
# for a hearing kept by an older Bench that placed Phones another way.
def with_phone_moved(shelf: FakeHomeShelf, phone: int, samples: int) -> None:
    """Moves every place kept for Phone `phone`, numbered in the order the Phones tapped to record, by `samples` in
    each Recorded hearing on `shelf`, which is kept in its place, as a hearing made at other places is."""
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


def compared(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    branchs_builds: tuple[str, ...] = BUILDS,
    branchs_script: Callable[[Clip], list[Said]] = lambda clip: [],
    mains_script: Callable[[Clip], list[Said]] = lambda clip: [],
    mains_lacking: Sequence[str] = (),
) -> tuple[dict[str, Any], str, FakeRunPod]:
    """The results file and the summary of a Bench run of `scenarios` in the set `made` on the branch "try-it",
    compared with main, each played on a machine of its own from the Recorded hearings on `shelf` that the Listener's
    fake of its builds would make: main's `BUILDS`, the branch's `branchs_builds`. Stale hearings are remade on GPUs
    whose Listener's fake hears `mains_script` when sent main's code and `branchs_script` when sent the branch's; and
    RunPod, once every GPU it rented has ended. Main's side answers lacking the measures named in `mains_lacking`, as
    main's code would before it has them."""
    runpod = rented_gpus(
        SteppedClock(),
        shelf,
        scenarios,
        tmp_path,
        lambda clip: FakeListener(branchs_script(clip), branchs_builds),
        mains_listener_for=lambda clip: FakeListener(mains_script(clip), BUILDS),
    )
    here = played_here(shelf, tmp_path, branchs_builds, "try-it")
    main = mains_side(shelf, tmp_path, mains_lacking)
    scoreboard = bench_run(shelf, made, scenarios, tmp_path, runpod, here, main)
    assert isinstance(scoreboard, Scoreboard), scoreboard
    assert runpod.running == {}
    return json.loads((scoreboard.folder / "results.json").read_text()), scoreboard.summary, runpod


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
            *heard, last_word = heard_as_said(clip, phone=1)
            first, second, third, _ = clip.answer_key
            return [
                *heard,
                replace(last_word, speaker=first.speaker),
                *(
                    Said("nobody", turn.words[-1].start_s, f"{turn.words[-1].text} oak pine elm yew", heard_by={2: 0.1})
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

        def anns_words_from(phone: int) -> Callable[[Clip], list[Said]]:
            return lambda clip: [said for said in heard_as_said(clip, phone) if said.speaker == "ann"]

        runs = [played([hissing_phones], tmp_path / f"phone {phone}", anns_words_from(phone)) for phone in (1, 2)]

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
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        runpod = rented_gpus(
            SteppedClock(),
            shelf,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            lambda clip: FakeListener(heard_as_said(clip), BUILDS),
            cards=(A4000,),
        )

        scoreboard = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)

        assert isinstance(scoreboard, Scoreboard), scoreboard
        results = json.loads((scoreboard.folder / "results.json").read_text())
        (scenario,) = results["scenarios"]
        (clip,) = scenario["test_clips"]
        assert (round(clip["dollars_an_hour_for_a_room"], 4), clip["card"]) == (0.30, "NVIDIA RTX A4000")
        assert round(scenario["dollars_an_hour_for_a_room"], 4) == 0.30
        assert "- Typical table: $0.30 an hour for 10 Phones, worked out on an NVIDIA RTX A4000." in scoreboard.summary


class TestRecordedHearings:
    def test_a_recorded_hearing_whose_places_are_within_8_samples_replays_and_one_9_samples_off_is_remade(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        with_phone_moved(shelf, phone=2, samples=8)

        within, within_summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)
        with_phone_moved(shelf, phone=2, samples=1)
        beyond, beyond_summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, script=heard_as_said)

        # 8 samples replays, recording the gap and warning past half the 8-sample limit, with the Card that heard it,
        # and rents nothing.
        (clip,) = within["scenarios"][0]["test_clips"]
        assert (clip["tcpwer"], clip["largest_place_gap_samples"], clip["place_gap_warning"]) == (0.0, 8, True)
        assert clip["card"] == "NVIDIA RTX A4000"
        assert within["not_scored"] == []
        assert within["remake"] is None
        assert "Remade" not in within_summary
        # 9 samples refuses the whole clip, which is remade on a rented GPU, every Phone in it, and scored.
        (clip,) = beyond["scenarios"][0]["test_clips"]
        assert (clip["tcpwer"], clip["largest_place_gap_samples"]) == (0.0, 0)
        assert "Remade 1 of 1 Test clips on 1 rented GPU" in beyond_summary

    def test_a_stale_test_clip_is_remade_on_a_rented_gpu_kept_on_the_home_shelf_and_scored_with_what_it_cost(
        self, tmp_path: Path
    ) -> None:
        # A new model build, and then new audio, each make the clip's hearing stale.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        quieter_room = replace(SHORT_TABLE_OF_FOUR, room_noise_db=(-1.0, -1.0))
        remade = remake_test_clip_set([quieter_room], table_of(), shelf, tmp_path / "remaking machine")
        before = hearings_on(shelf)

        new_build, summary = played_from(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, builds=("speech model 2", "diarizer 1"), script=heard_as_said
        )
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
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")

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
        runpod = rented_gpus(
            SteppedClock(),
            shelf,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            lambda clip: FakeListener(heard_as_said(clip), BUILDS),
            cards=(A4000, L4),
        )
        on_an_l4 = []
        for _ in range(2):
            run = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, card_kind=L4.name)
            assert isinstance(run, Scoreboard), run
            on_an_l4.append(run)
        thrice = hearings_on(shelf)

        assert same_way["remake"]["gpus"] == 2
        assert len(once) == 1
        assert len(twice) == 2
        assert set(once) < set(twice)
        assert len({kept.way for kept in twice}) == 2
        assert [kept.heard_on().card for kept in twice] == ["NVIDIA RTX A4000"] * 2
        assert ["Remade" in run.summary for run in on_an_l4] == [True, False]
        assert len(thrice) == 3
        assert set(twice) < set(thrice)
        assert len({kept.way for kept in thrice}) == 2
        assert sorted(kept.heard_on().card for kept in thrice) == ["NVIDIA L4", "NVIDIA RTX A4000", "NVIDIA RTX A4000"]
        assert runpod.running == {}

    def test_a_branchs_remade_hearings_never_overwrite_mains_on_the_home_shelf(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        mains = hearings_on(shelf)

        # A branch with a new model build remakes its hearings, on a Card that hears nothing.
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, builds=("speech model 2", "diarizer 1"))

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
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([four_clips], source_meetings(), shelf, tmp_path / "remaking machine")

        def remade_on(*free: tuple[Card, int]) -> tuple[dict[str, Any], list[Card]]:
            """The results file of a Bench run on a fresh Home shelf holding the set, with only `free` GPUs of each
            Card under the Price limit free and any number above it, and the Card of each GPU it rented."""
            fresh = FakeHomeShelf(SteppedClock())
            for name, content in shelf.files.items():
                fresh.put(name, content)
            runpod = rented_gpus(
                SteppedClock(),
                fresh,
                [four_clips],
                tmp_path,
                lambda clip: FakeListener(heard_as_said(clip), BUILDS),
                [OVER_THE_LIMIT, *(card for card, _ in free)],
            )
            for card, gpus in free:
                runpod.has_free(card, gpus)
            scoreboard = bench_run(fresh, made, [four_clips], tmp_path, runpod)
            assert isinstance(scoreboard, Scoreboard), scoreboard
            assert runpod.running == {}
            return json.loads((scoreboard.folder / "results.json").read_text()), list(runpod.ended.values())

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
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([two_clips], source_meetings(), shelf, tmp_path / "remaking machine")

        # One GPU hears the first clip and the other fails on the second, each after a minute at $0.60 an hour.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-2":
                raise RuntimeError("the GPU ran out of memory")
            return FakeListener(heard_as_said(clip), BUILDS)

        runpod = rented_gpus(SteppedClock(), shelf, [two_clips], tmp_path, listener_for)
        outcome = bench_run(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(outcome, Stopped)
        assert "the GPU ran out of memory" in outcome.reason
        assert "about $0.02 spent by price × time" in outcome.reason
        assert runpod.running == {}
        # A stopped run's result doesn't say which clips' hearings it kept, so the kept hearing is read through
        # Hearing's interface to see that it is the finished clip's, heard on the A4000.
        (kept,) = hearings_on(shelf)
        assert kept.heard_on().card == "NVIDIA RTX A4000"

    def test_a_gpu_whose_runpod_log_cant_be_read_is_still_ended_and_the_runs_results_say_its_runpod_log_wasnt_kept(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY_TABLE_OF_FOUR, clips=2)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([two_clips], source_meetings(), shelf, tmp_path / "remaking machine")
        runpod = rented_gpus(
            SteppedClock(), shelf, [two_clips], tmp_path, lambda clip: FakeListener(heard_as_said(clip), BUILDS)
        )
        # RunPod won't give the second GPU's Runpod log, as when its logs request fails or times out.
        runpod.cant_read_runpod_log("gpu-2")
        scoreboard = bench_run(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(scoreboard, Scoreboard), scoreboard
        assert runpod.running == {}
        assert set(runpod.ended) == {"gpu-1", "gpu-2"}
        assert (scoreboard.folder / "gpu-1.runpod.log").exists()
        assert not (scoreboard.folder / "gpu-2.runpod.log").exists()
        results = json.loads((scoreboard.folder / "results.json").read_text())
        assert results["remake"]["runpod_logs_not_kept"] == ["gpu-2"]
        assert "The Runpod log of gpu-2 couldn't be kept" in scoreboard.summary

    def test_a_remake_that_reaches_its_quote_from_each_gpus_rental_ends_every_gpu_keeps_its_finished_clips_and_names_the_rest_unscored(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(SHORT_TABLE_OF_FOUR, clips=2)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([two_clips], table_of(), shelf, tmp_path / "remaking machine")

        # The first GPU rented never finishes the first clip; the second hears the second. RunPod takes a minute to
        # answer each rental, billing from the ask.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-1":
                raise NeverEnds
            return FakeListener(heard_as_said(clip), BUILDS)

        runpod = rented_gpus(SteppedClock(), shelf, [two_clips], tmp_path, listener_for)
        runpod.answers_rentals_after(60)
        stopped = bench_run(shelf, made, [two_clips], tmp_path, runpod)

        # The finished clip is scored; the other is named, unscored, and what was spent is no more than the quote.
        assert isinstance(stopped, Scoreboard), stopped
        assert runpod.running == {}
        results = json.loads((stopped.folder / "results.json").read_text())
        assert [clip["name"] for clip in results["scenarios"][0]["test_clips"]] == ["typical-table-2"]
        (unheard,) = results["not_scored"]
        assert unheard["name"] == "typical-table-1"
        assert "quote" in unheard["why"]
        # It wants remaking, not fixing: only a Transcript that couldn't be scored is marked a Bench bug.
        assert unheard["bench_bug"] is False
        remake = results["remake"]
        assert (remake["test_clips_remade"], remake["test_clips"], remake["stopped_at_its_quote"]) == (1, 2, True)
        # The GPU that never finished is stopped at its share of the quote, counted from when it was asked for: a
        # 3-minute start and its clip's two Phones of up to 18 seconds at 0.08 GPU seconds a second, about 182.7 s, or
        # 3.04 cents.
        assert Decimal("0.030") < asyncio.run(runpod.spent("gpu-1")) < Decimal("0.031")
        assert "Remade 1 of 2 Test clips on 2 rented GPUs" in stopped.summary
        assert "Not scored on main: typical-table-1" in stopped.summary

    def test_a_second_bench_run_remaking_at_the_same_time_leaves_the_first_runs_gpu_running(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        runpod = FakeRunPod([A4000], SteppedClock())
        commands = itertools.count()
        running_once_the_second_run_ended: list[str] = []
        second_runs: list[Scoreboard | Stopped] = []

        # While the first run's GPU hears its clip, a second run, on a branch with a new model build, remakes its own.
        def hear(files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            builds = BUILDS if next(commands) == 0 else MODEL_2
            if builds == BUILDS:
                second = tmp_path / "second"
                here = played_here(shelf, second, MODEL_2, "try-it")
                second_runs.append(bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], second, runpod, here))
                running_once_the_second_run_ended.extend(runpod.running)
            listener = FakeListener([], builds)
            hear_on_this_gpu(files, [SHORT_TABLE_OF_FOUR], shelf, tmp_path / f"gpu-{builds}", lambda clip: listener)

        runpod.runs_commands_as(hear)
        first = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)

        assert isinstance(first, Scoreboard), first
        assert [type(run) for run in second_runs] == [Scoreboard]
        assert running_once_the_second_run_ended == ["gpu-1"]
        assert runpod.running == {}

    def test_a_remake_first_ends_any_bench_gpu_left_running_by_an_earlier_run_and_leaves_sessions_gpus_alone(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        runpod = rented_gpus(
            SteppedClock(),
            shelf,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            lambda clip: FakeListener(heard_as_said(clip), BUILDS),
        )
        # An earlier run was killed outright while its GPU worked, and a session is live.
        asyncio.run(runpod.rent(A4000, BenchJob("killed")))
        session = asyncio.run(runpod.rent(H100, SESSION))

        outcome = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)

        assert isinstance(outcome, Scoreboard), outcome
        assert list(runpod.running) == [session]


class TestStoppingARun:
    @pytest.mark.parametrize(
        ("stop", "in_the_background"),
        [
            # Ctrl-C at the keyboard.
            ([signal.SIGINT], False),
        ],
    )
    def test_a_bench_run_stopped_while_its_gpus_work_ends_every_gpu_it_rented(
        self, tmp_path: Path, stop: list[signal.Signals], in_the_background: bool
    ) -> None:
        two_clips = replace(SHORT_TABLE_OF_FOUR, clips=2)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([two_clips], table_of(), shelf, tmp_path / "remaking machine")
        runpod = FakeRunPod([A4000], SteppedClock())

        # While both rented GPUs work, the run is stopped, and neither GPU's work ever ends on its own.
        def stopped_while_working(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            if len(runpod.running) == 2 and not runpod.ended:
                for stop_signal in stop:
                    os.kill(os.getpid(), stop_signal)
            raise NeverEnds

        runpod.runs_commands_as(stopped_while_working)

        ctrl_c = signal.signal(signal.SIGINT, signal.SIG_IGN if in_the_background else signal.default_int_handler)
        try:
            with pytest.raises(KeyboardInterrupt):
                bench_run(shelf, made, [two_clips], tmp_path, runpod)
        finally:
            signal.signal(signal.SIGINT, ctrl_c)

        assert runpod.running == {}
        assert set(runpod.ended) == {"gpu-1", "gpu-2"}


# A Card dearer than the Bench's Price limit lets a remake of the tiny set be quoted past the Rental limit: two
# dollars a minute, so the 3 minutes a start is quoted alone cost $6.
B200 = Card("NVIDIA B200", Decimal("120.00"))
# A Card a session's GPU runs on, above the Bench's Price limit: $3 an hour.
H100 = Card("NVIDIA H100 80GB HBM3", Decimal("3.00"))


class TestTheOwnersLimits:
    def test_a_remake_quoted_over_the_5_dollar_rental_limit_rents_nothing_without_the_owners_yes(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        runpod = FakeRunPod([B200], SteppedClock())
        runpod.runs_commands_as(
            lambda files, _secrets: hear_on_this_gpu(
                files,
                [SHORT_TABLE_OF_FOUR],
                shelf,
                tmp_path / "gpu",
                lambda clip: FakeListener(heard_as_said(clip), BUILDS),
            )
        )
        asked: list[str] = []

        def no(question: str) -> bool:
            asked.append(question)
            return False

        declined = bench_run(
            shelf,
            made,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            runpod,
            owner=no,
            limits=replace(OWNERS_LIMITS, price=B200.dollars_per_hour),
        )

        assert isinstance(declined, Stopped)
        assert "typical-table-1" in declined.reason
        assert "$5 Rental limit" in declined.reason
        (question,) = asked
        assert "$5 Rental limit" in question
        # Nothing was rented, so nothing was charged.
        assert asyncio.run(runpod.charged_today()) == 0
        # With the owner's yes, it rents and the clip is scored.
        agreed = bench_run(
            shelf,
            made,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            runpod,
            owner=lambda _: True,
            limits=replace(OWNERS_LIMITS, price=B200.dollars_per_hour),
        )
        assert isinstance(agreed, Scoreboard), agreed
        assert "Remade 1 of 1 Test clips on 1 rented GPU" in agreed.summary
        assert runpod.running == {}

    def test_a_remake_that_would_take_todays_charges_past_the_10_dollar_day_limit_rents_nothing_without_the_owners_yes(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        clock = SteppedClock()
        runpod = rented_gpus(
            clock, shelf, [SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: FakeListener(heard_as_said(clip), BUILDS)
        )
        # A session has run 3 hours 20 minutes today on a $3 Card: $10 charged, so any remake would pass the limit.
        session = asyncio.run(runpod.rent(H100, SESSION))
        asyncio.run(clock.sleep(200 * 60))
        charged = asyncio.run(runpod.charged_today())
        asked: list[str] = []

        def no(question: str) -> bool:
            asked.append(question)
            return False

        outcome = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, owner=no)

        assert isinstance(outcome, Stopped)
        assert "$10 Day limit" in outcome.reason
        (question,) = asked
        assert "$10 Day limit" in question
        # Nothing more was rented: only the session runs on.
        assert asyncio.run(runpod.charged_today()) == charged
        assert list(runpod.running) == [session]

    def test_what_a_remake_cost_is_its_price_by_its_time_and_counts_towards_the_day_limit_before_runpod_bills_it(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        # RunPod posts nothing more today, and every GPU's command runs until its time is up.
        runpod = FakeRunPod([B200], SteppedClock())
        runpod.posts_billing_no_further()

        def never_ends(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            raise NeverEnds

        runpod.runs_commands_as(never_ends)
        on_the_b200 = replace(OWNERS_LIMITS, price=B200.dollars_per_hour)
        asked: list[str] = []

        def no(question: str) -> bool:
            asked.append(question)
            return False

        first = bench_run(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, owner=lambda _: True, limits=on_the_b200
        )
        second = bench_run(
            shelf,
            made,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            runpod,
            played_here(shelf, tmp_path, MODEL_2),
            owner=no,
            limits=on_the_b200,
        )

        # The first GPU ran its whole quote, about 182.7 s at $120 an hour, which RunPod hasn't billed yet.
        assert isinstance(first, Scoreboard), first
        assert "Remade 0 of 1 Test clips on 1 rented GPU, about $6.09 by price × time, stopping at its" in first.summary
        remake = json.loads((first.folder / "results.json").read_text())["remake"]
        assert (remake["cost_dollars"], remake["runpod_billed_dollars_so_far"]) == ("6.09", "0.00")
        # With that $6.09, another $6.09 passes the $10 Day limit, though RunPod has charged nothing today.
        assert isinstance(second, Stopped)
        (question,) = asked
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
    them, succeeded; its logs kept in the Mac's Bench folder in `tmp_path`. By default no one is at the keyboard."""
    rentals = BenchRentals(runpod, shelf, runpod.clock, replace(OWNERS_LIMITS, rental=rental_limit), owner)
    return try_install(rentals, runpod.clock, "the owner's Hugging Face key", tmp_path / "install-trials")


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
        asked: list[str] = []

        def no(question: str) -> bool:
            asked.append(question)
            return False

        assert not install_trial(runpod, shelf, tmp_path, no, Decimal("0.10"))

        (question,) = asked
        assert question.startswith(
            "An Install trial is quoted at $0.30 on a GPU on the cheapest Card, a NVIDIA RTX A4000, over the $0.10 "
            "Rental limit, and which with the $10.00 RunPod has charged the account today passes the $10 Day limit"
        )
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
            (partial(fails_with, NeverEnds()), False, "The trial didn't finish within 0:30:00.", ""),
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

    @pytest.mark.parametrize(
        ("stop", "in_the_background"),
        [
            # The owner presses Ctrl-C.
            ([signal.SIGINT], False),
        ],
    )
    def test_an_install_trial_stopped_while_its_gpu_works_ends_it_and_names_its_logs_and_any_runpod_log_not_kept(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], stop: list[signal.Signals], in_the_background: bool
    ) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        runpod.cant_read_runpod_log("gpu-1")

        def stopped_while_working(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            for stop_signal in stop:
                os.kill(os.getpid(), stop_signal)
            raise NeverEnds

        runpod.runs_commands_as(stopped_while_working)

        ctrl_c = signal.signal(signal.SIGINT, signal.SIG_IGN if in_the_background else signal.default_int_handler)
        try:
            with pytest.raises(KeyboardInterrupt):
                install_trial(runpod, FakeHomeShelf(SteppedClock()), tmp_path)
        finally:
            signal.signal(signal.SIGINT, ctrl_c)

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
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        runpod = FakeRunPod([A4000], SteppedClock())
        remakes: list[Scoreboard | Stopped] = []
        running_after_each_remake: list[list[str]] = []

        # While the trial's GPU works, a remake runs beside it. Then the trial hangs as one killed outright would,
        # never ending its GPU, past its 30-minute limit, and another remake, of a new model build, runs.
        def on_the_gpu(files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            if "on_gpu.sh" not in files:
                listener = FakeListener([], MODEL_2 if remakes else BUILDS)
                hear_on_this_gpu(files, [SHORT_TABLE_OF_FOUR], shelf, tmp_path / "gpu", lambda clip: listener)
                return
            for builds in (BUILDS, MODEL_2):
                if builds == MODEL_2:
                    asyncio.run(runpod.clock.sleep(40 * 60))
                runs_here = tmp_path / str(builds)
                here = played_here(shelf, runs_here, builds, "try-it")
                remakes.append(bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], runs_here, runpod, here))
                running_after_each_remake.append(list(runpod.running))

        runpod.runs_commands_as(on_the_gpu)
        runpod.has_runpod_log("gpu-1", "Container: the trial hung\n")

        install_trial(runpod, shelf, tmp_path)

        assert [type(remake) for remake in remakes] == [Scoreboard, Scoreboard]
        beside, later = remakes
        assert isinstance(later, Scoreboard)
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

        shelf = FakeHomeShelf(SteppedClock())
        shelf.elsewhere_bytes = 16_000_000_000
        made = remake_test_clip_set([noisy], table_of(), shelf, tmp_path / "remaking machine")
        results, summary, _ = compared(
            shelf, made, [noisy], tmp_path, ("speech model 2", "diarizer 1"), misses_in_the_noisy_room, heard_as_said
        )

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
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")

        results, summary, runpod = compared(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, ("speech model 2", "diarizer 1"), mains_script=heard_as_said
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


class TestMainsCodeOlderThanTheBranchs:
    def test_a_measure_main_doesnt_have_yet_shows_as_a_dash_with_a_note_and_the_rest_compare_as_usual(
        self, tmp_path: Path
    ) -> None:
        # Main hears every word; the branch's new model build misses the last 2 of each clip's.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)
        hearings = hearings_on(shelf)

        results, summary, runpod = compared(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, MODEL_2, mains_lacking=("greedy_tcorc_wer",)
        )

        # Main's code doesn't have greedy tcORC-WER yet; everything else is compared as usual.
        assert "main doesn't measure greedy tcORC-WER yet; its column shows —" in summary
        assert "wrong whoever said them (greedy tcORC-WER) against —" in summary
        assert "20.0% missed against 0.0%" in summary
        assert "- Typical table: 20.0% of words wrong, up from 0.0% on main" in summary
        (scenario,) = results["comparison"]["scenarios"]
        assert scenario["tcpwer"]["main"] == 0.0
        assert scenario["greedy_tcorc_wer"]["main"] is None
        # The results file holds the same gap on main's side.
        (mains,) = results["main"]["scenarios"]
        assert mains["greedy_tcorc_wer"] is None
        assert [clip["greedy_tcorc_wer"] for clip in mains["test_clips"]] == [None]
        assert results["main"]["not_measured"] == ["greedy_tcorc_wer"]
        assert results["scenarios"][0]["greedy_tcorc_wer"] is not None
        # Nothing was remade or rented for it.
        assert results["remake"] is None
        assert runpod.ended == {}
        assert hearings_on(shelf) == hearings


class TestHomeShelfHousekeeping:
    def test_hearings_no_open_branch_has_needed_for_30_days_are_deleted_and_an_open_branchs_are_kept(
        self, tmp_path: Path
    ) -> None:
        days = SteppedClock()
        model_2 = ("speech model 2", "diarizer 1")
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said, shelf=FakeHomeShelf(days))
        mains = hearings_on(shelf)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said, builds=model_2, shelf=shelf)
        both = ("main", "try-model-2")
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, open_branches=both, clock=days)
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, model_2, "try-model-2", both, days)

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


# Two files every replay loads, and two no replay does: the script a rented GPU starts with, and the 30-day clearing of
# Recorded hearings, kept outside Replaying (ADR 72), which only a side played in a process of its own shows.
LOADED = "src/voicewell/bench/replaying/scoring/__init__.py"
ALSO_LOADED = "src/voicewell/session_app/__init__.py"
NEVER_LOADED = "src/voicewell/bench/on_a_rented_gpu.sh"
CLEARING = "src/voicewell/bench/recorded_hearings.py"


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
    scenarios: Sequence[Recipe] = (SHORT_TABLE_OF_FOUR,),
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a run on the branch "try-it" of `checkout`, by default `changed_branch`,
    compared with main's checkout, a second after the test's last, its results kept beside every earlier such run's,
    remaking stale hearings on GPUs rented from `runpod`."""
    asyncio.run(runpod.clock.sleep(1))
    here = played_here(shelf, tmp_path, branch="try-it", checkout=checkout or changed_branch(tmp_path))
    main = mains_side(shelf, tmp_path)
    ran = bench_run(shelf, made, scenarios, tmp_path, runpod, here, main, runs=tmp_path / "kept runs")
    assert isinstance(ran, Scoreboard), ran
    return json.loads((ran.folder / "results.json").read_text()), ran.summary


class TestMainsKeptScores:
    def test_a_second_run_on_a_branch_shows_mains_kept_scores_from_the_first_and_the_same_summary(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())

        first, first_summary = beside_main(shelf, made, tmp_path, runpod)
        second, second_summary = beside_main(shelf, made, tmp_path, runpod)

        assert (first["main"]["scores"], first["scores"]) == ("played", "played")
        assert (second["main"]["scores"], second["scores"]) == ("reused", "played")
        assert first["main"]["label"] is not None
        assert second["main"]["label"] == first["main"]["label"]
        assert second["main"]["scenarios"] == first["main"]["scenarios"]
        assert second_summary == first_summary

    @pytest.mark.parametrize(
        ("change", "mains_scores"),
        [(ALSO_LOADED, "played"), (NEVER_LOADED, "reused")],
    )
    def test_main_is_played_again_once_a_file_its_replay_loads_the_lock_file_or_the_test_clip_set_changes_and_not_for_a_file_it_never_loads(
        self, tmp_path: Path, change: str, mains_scores: str
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        scenarios = [SHORT_TABLE_OF_FOUR]
        clock = SteppedClock()
        runpod = rented_gpus(clock, shelf, scenarios, tmp_path, lambda clip: FakeListener([], BUILDS))
        beside_main(shelf, made, tmp_path, runpod)

        edit(mains_checkout(tmp_path), change)
        second, _ = beside_main(shelf, made, tmp_path, runpod, scenarios=scenarios)

        assert second["main"]["scores"] == mains_scores

    def test_code_edited_while_a_run_plays_leaves_its_scores_shown_but_not_kept_and_the_summary_says_why(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        runpod = FakeRunPod([A4000], SteppedClock())
        branch = changed_branch(tmp_path)

        gpus = itertools.count(1)

        # The branch's code is edited while each rented GPU remakes the hearings the run then plays.
        def edited_while_hearing(files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            edit(branch, ALSO_LOADED)
            listener = FakeListener([], BUILDS)
            gpu = tmp_path / f"gpu-{next(gpus)}"
            hear_on_this_gpu(files, [SHORT_TABLE_OF_FOUR], shelf, gpu, lambda clip: listener)

        runpod.runs_commands_as(edited_while_hearing)
        results, summary = beside_main(shelf, made, tmp_path, runpod, branch)

        assert results["scenarios"][0]["tcpwer"] is not None
        assert results["label"] is None
        assert results["main"]["label"] is not None
        assert (
            "- try-it's code was edited while this run played, so its scores are shown but not kept for later runs "
            "(ADR 72). Run the Bench again, without editing while it plays, to keep them." in summary
        )


class TestNothingTheBenchPlaysChanged:
    def test_a_branch_matching_mains_kept_label_says_nothing_the_bench_plays_changed_and_plays_fetches_and_rents_nothing(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        # The branch changes only the script a rented GPU starts with.
        branch = checkout_in(tmp_path / "try-it's code")
        edit(branch, NEVER_LOADED)
        beside_main(shelf, made, tmp_path, runpod, branch)

        # Were anything played or looked up, every hearing would be found missing and remade on a rented GPU.
        let_go_of_every_hearing(shelf)
        results, summary = beside_main(shelf, made, tmp_path, runpod, branch)

        assert "Nothing was played, as nothing the Bench plays changed" in summary
        assert results["nothing_the_bench_plays_changed"] is True
        assert runpod.ended == {}
        assert hearings_on(shelf) == []


def try_it_paused(shelf: FakeHomeShelf, made: str, tmp_path: Path, paused: str, signals: Path) -> Scoreboard | Stopped:
    """A run on the branch "try-it" compared with main's checkout, of the table of four in the set `made` on `shelf`,
    whose `paused` side, "main" or "try-it", fetches its Recorded hearings from the Home shelf held as
    `holding_fetches` holds it, with `signals`: it makes `fetching` there once it plays, and waits for `go`."""

    def side(name: str, checkout: Path) -> PlayedHere:
        # The run opens the set, and fetches its files, from the Home shelf `shelf` itself, never held, so the only
        # fetches held are the paused side's Recorded hearings'.
        held = shelf.holding_fetches(signals) if name == paused else shelf
        return PlayedHere(name, f"{name}'s commit", held, BUILDS, checkout)

    main = side("main", mains_checkout(tmp_path))
    here = side("try-it", checkout_in(tmp_path / "branch's checkout"))
    runpod = FakeRunPod([A4000], SteppedClock())
    return bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, here, main)


def starts_playing(signals: Path) -> bool:
    """Whether the run paused by `signals` plays, waiting up to a minute for it to."""
    for _ in range(600):
        if (signals / "fetching").exists():
            return True
        time.sleep(0.1)
    return False


def holds_its_turn_until_killed(shelf: FakeHomeShelf, made: str, tmp_path: Path, signals: Path) -> None:
    """A run on the branch "try-it" that, once it starts playing its own side, makes `fetching` in `signals` and
    waits to be killed."""
    try_it_paused(shelf, made, tmp_path, "try-it", signals)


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


def still_running_after_seconds(processes: set[int], seconds: int) -> set[int]:
    """Those of `processes` still running once they have all ended or `seconds` have passed."""
    running = processes
    for _ in range(seconds * 10):
        running = {pid for pid in running if is_running(pid)}
        if not running:
            break
        time.sleep(0.1)
    return running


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


def printed_in(printed: Path, starting: str, running: "Future[Any]") -> str | None:
    """The first line in the file `printed` starting `starting`, once it is there; None when `running` ends first."""
    for _ in range(600):
        lines = [line for line in printed.read_text().splitlines() if line.startswith(starting)]
        if lines:
            return lines[0]
        if running.done():
            return None
        time.sleep(0.1)
    raise AssertionError(f"Nothing starting {starting!r} was printed within a minute")


# What a run waiting behind `try_it_paused`'s prints at once.
WAITING = "Waiting for try-it's run, started 1 January 2026 at 00:00 UTC, to end; this run then plays by itself."


class TestTakingTurns:
    @pytest.mark.parametrize("paused", ["main"])
    def test_a_full_run_started_while_another_plays_says_at_once_whose_run_it_waits_for_then_plays_once_that_ends(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, paused: str
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        signals = tmp_path / "signals"
        signals.mkdir()
        printed = tmp_path / "printed"
        printing_to(printed, monkeypatch)

        # The first run holds its one turn while either side plays, main's or the branch's.
        with ThreadPoolExecutor(2) as runs:
            try:
                first = runs.submit(try_it_paused, shelf, made, tmp_path, paused, signals)
                assert starts_playing(signals)
                runpod = FakeRunPod([A4000], SteppedClock())
                second = runs.submit(bench_run, shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)
                waiting = printed_in(printed, "Waiting for", second)
                still_waiting = not second.done()
            finally:
                (signals / "go").touch()

        assert waiting == WAITING, second.result()
        assert still_waiting
        assert isinstance(first.result(), Scoreboard)
        second_ran = second.result()
        assert isinstance(second_ran, Scoreboard), second_ran
        assert json.loads((second_ran.folder / "results.json").read_text())["scenarios"][0]["tcpwer"] == 0.0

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
        assert starts_playing(signals)
        assert killed.pid is not None
        started = started_by(killed.pid)
        killed.kill()
        killed.join()
        printed = tmp_path / "printed"
        printing_to(printed, monkeypatch)

        ran = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, FakeRunPod([A4000], SteppedClock()))

        assert isinstance(ran, Scoreboard), ran
        sys.stdout.flush()
        assert "Waiting for" not in printed.read_text()
        # Its clip players, one of them in the middle of a clip, end themselves, and so all it started ends (#141).
        assert started
        assert still_running_after_seconds(started, 10) == set()


# What a Quick look's output opens and closes with.
HINT = "Quick look: a hint, not a verdict. Only a full Bench run judges a change."


def quick_look_at(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    clock: Clock,
    builds: tuple[str, ...] = BUILDS,
) -> Scoreboard | Stopped:
    """A Quick look on the branch "try-it" of `changed_branch`, whose Listener's models are at `builds`, against
    main's checkout, of `scenarios` in the set `made` on `shelf`, a second after the test's last run on `clock`, on
    the machine whose runs `beside_main` keeps."""
    asyncio.run(clock.sleep(1))
    machine = Machine(
        shelf, tmp_path / "bench machine", tmp_path / "kept runs", clock, tmp_path / "bench machine" / "turns"
    )
    here = played_here(shelf, tmp_path, builds, "try-it", changed_branch(tmp_path))
    return quick_look(machine, scenarios, made, here, mains_side(shelf, tmp_path))


def looked(ran: Scoreboard | Stopped) -> tuple[dict[str, Any], str]:
    """The results file and the summary of the Quick look that `ran`."""
    assert isinstance(ran, Scoreboard), ran
    return json.loads((ran.folder / "results.json").read_text()), ran.summary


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

        results, summary = looked(quick_look_at(shelf, made, scenarios, tmp_path, SteppedClock(), builds=MODEL_2))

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


def committed(checkout: Path, commit: str, shelf: FakeHomeShelf) -> Commit:
    """The commit named `commit`, its code in `checkout`, whose side plays the Typical table of four from the Recorded
    hearings on `shelf` as they are when its `bench-side` is handed it, which the Listener's fake of `BUILDS` would
    make."""
    return Commit(checkout, SideHere("this checkout", commit, shelf, BUILDS), [SHORT_TABLE_OF_FOUR])


def on_the_machine(shelf: FakeHomeShelf, tmp_path: Path, clock: Clock) -> Machine:
    """The machine a test's Bench command plays on, with `shelf`, on `clock`."""
    return Machine(shelf, tmp_path / "bench machine", tmp_path / "runs", clock, tmp_path / "turns")


def started(
    shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod, mac: FakeSurroundings
) -> Scoreboard | Stopped:
    """What a full Bench run ends in, started on `mac` by the Bench command, of the Typical table of four in the set
    `made` on `shelf`, renting from `runpod`."""
    return start_a_bench_run(
        on_the_machine(shelf, tmp_path, runpod.clock), [SHORT_TABLE_OF_FOUR], made, None, runpod, {}, mac
    )


def started_on_a_branch(shelf: FakeHomeShelf, made: str, tmp_path: Path, runpod: FakeRunPod) -> Scoreboard | Stopped:
    """What a full Bench run ends in, started by the Bench command on the branch "try-it" of `changed_branch`, a
    second after the test's last, with main's latest commit in main's checkout, as `started` starts one; checkouts of
    main's latest commit are made in the test's folder "checkouts"."""
    asyncio.run(runpod.clock.sleep(1))
    mac = FakeSurroundings(
        "try-it",
        committed(changed_branch(tmp_path), "the branch's commit", shelf),
        ("main", "try-it"),
        committed(mains_checkout(tmp_path), "main's latest commit", shelf),
        tmp_path / "checkouts",
    )
    return started(shelf, made, tmp_path, runpod, mac)


class TestStartingABenchRun:
    def test_a_change_to_the_clearing_of_recorded_hearings_leaves_mains_label_alone_so_its_kept_scores_are_reused(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        first = started_on_a_branch(shelf, made, tmp_path, runpod)

        edit(mains_checkout(tmp_path), CLEARING)
        second = started_on_a_branch(shelf, made, tmp_path, runpod)

        assert isinstance(first, Scoreboard), first
        assert isinstance(second, Scoreboard), second
        results = json.loads((second.folder / "results.json").read_text())
        assert results["main"]["scores"] == "reused"
        assert results["main"]["label"] == json.loads((first.folder / "results.json").read_text())["main"]["label"]

    def test_on_a_branch_mains_latest_commit_is_played_in_a_checkout_of_its_own_beside_the_branch_and_the_checkout_removed_once_played(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        ran = started_on_a_branch(shelf, made, tmp_path, FakeRunPod([A4000], SteppedClock()))

        assert isinstance(ran, Scoreboard), ran
        results = json.loads((ran.folder / "results.json").read_text())
        assert results["branch"] == "try-it"
        assert results["played_with"]["commit"] == "the branch's commit"
        # Main played its own Recorded hearings, every word right, as the branch did, and kept its scores.
        assert results["main"]["played_with"]["commit"] == "main's latest commit"
        assert (results["main"]["scores"], results["scores"]) == ("played", "played")
        assert results["main"]["label"] is not None
        (clip,) = results["main"]["scenarios"][0]["test_clips"]
        assert clip["tcpwer"] == 0.0
        assert results["remake"] is None
        assert ran.summary.startswith("# The Bench on try-it against main, ")
        assert "- Typical table: 0.0% of words wrong, as on main" in ran.summary
        assert list((tmp_path / "checkouts").iterdir()) == []
