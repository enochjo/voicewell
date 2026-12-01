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
    Limits,
    Machine,
    Ready,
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
    start_a_quick_look,
    try_install,
)
from voicewell.clock import Clock, SteppedClock
from voicewell.hearing import Guess, Listener, RecordedHearing
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.renting import Card, FakeRunPod, FakeSessionGpus, NeverEnds, Renting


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
    """`recipe` quick to compose: one Test clip of 10 seconds for 4 people heard by one Phone, from the meetings
    above."""
    return replace(
        recipe, clips=1, clip_seconds=10.0, people=(4, 4), phones=(1, 1), source_meetings=TINY_TABLE.source_meetings
    )


class TestTheTestClipSet:
    def test_the_bench_stops_when_the_recipes_no_longer_match_the_stored_set(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([TINY_TABLE], source_meetings(), shelf, tmp_path / "remaking machine")

        outcome = open_test_clip_set(
            [replace(TINY_TABLE, seed=TINY_TABLE.seed + 1)], made, shelf, tmp_path / "bench machine"
        )

        assert isinstance(outcome, Stopped)
        assert "Typical table" in outcome.reason

    def test_a_machine_without_the_source_meetings_fetches_the_set_and_plays_its_own_copy(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([TINY_TABLE], source_meetings(), shelf, tmp_path / "remaking machine")

        fetched = open_test_clip_set([TINY_TABLE], made, shelf, tmp_path / "fresh machine")
        offline = open_test_clip_set([TINY_TABLE], made, FakeHomeShelf(SteppedClock()), tmp_path / "fresh machine")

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
        first = remake_test_clip_set([TINY_TABLE], source_meetings(), FakeHomeShelf(SteppedClock()), tmp_path / "first")
        second = remake_test_clip_set(
            [TINY_TABLE], source_meetings(), FakeHomeShelf(SteppedClock()), tmp_path / "second"
        )

        assert first == second


class TestTheScenarios:
    def test_remaking_the_set_composes_test_clips_for_each_of_the_six_scenarios(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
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
        shelf = FakeHomeShelf(SteppedClock())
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


# Four people from one meeting, each taking one 5-second turn: four words, half a second each, from a second into it,
# then a pause, and a fifth word at 4 seconds. Their turns are 1 second apart in the meeting.
SAID_IN_THE_MEETING = {
    "ann": "apple banana cherry damson elder",
    "bob": "fig grape hazel iris juniper",
    "cy": "kiwi lemon mango nutmeg olive",
    "dee": "peach quince radish sage thyme",
}
# Twelve people from one meeting, as the four above with eight more.
SAID_IN_A_BIG_MEETING = SAID_IN_THE_MEETING | {
    "eve": "acorn birch cedar daisy fern",
    "fay": "garlic heather ivy jasmine kale",
    "gus": "laurel maple nettle orchid poppy",
    "hal": "reed sorrel tulip umber violet",
    "ida": "walnut yarrow zinnia almond basil",
    "jon": "clover dill endive fennel ginger",
    "kim": "hemlock indigo jute kelp lotus",
    "lou": "mint nectar oregano parsley rocket",
}


def table_of(said_in_the_meeting: dict[str, str] = SAID_IN_THE_MEETING) -> list[SourcePerson]:
    """The people of `said_in_the_meeting`, each saying their words in one turn of their own, as above."""
    people = []
    for number, (person, words) in enumerate(said_in_the_meeting.items()):
        seconds = max(30, 6 * len(said_in_the_meeting))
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
# The twelve people of the big meeting around a table with one Phone, otherwise as the table of four sits, so their
# twelve turns of 60 words fill most of a 108-second clip, in a room echoing a little longer, which every room drawn
# for twelve can give.
TABLE_OF_TWELVE = replace(
    TABLE_OF_FOUR, clip_seconds=108.0, people=(12, 12), phones=(1, 1), reverberation_seconds=(0.3, 0.4)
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


def bench_run(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
    builds: tuple[str, ...] = BUILDS,
    branch: str = "main",
    open_branches: tuple[str, ...] = ("main",),
    owner: Callable[[str], bool] = lambda question: False,
    limits: Limits = OWNERS_LIMITS,
    card: str | None = None,
    main: PlayedHere | None = None,
    checkout: Path | None = None,
    runs: Path | None = None,
    here: PlayedHere | None = None,
) -> Scoreboard | Stopped:
    """A Bench run of `scenarios` in the set `made`, on a machine of its own, on `branch` while `open_branches` are
    open, on `runpod`'s clock, from the Recorded hearings on `shelf` that the Listener's fake of `builds` would make,
    remaking stale ones on GPUs rented from `runpod` within the owner's `limits`, asking `owner` for a yes when a remake's
    quote doesn't fit the limits; by default no one is at the keyboard. Asked for the kind of Card named `card`, if
    any, and compared with `main` when given. The branch's code is `checkout`, by default one shared by the test's
    runs; or `here`, when given, plays the branch. Each run is kept apart, unless it is given the folder of `runs` to
    keep its results in beside others'. Every run of a test takes turns on one machine."""
    if runs is None:
        # The stepped clock names every run alike, so each run of a test gets a folder of its own, numbered.
        every_run = tmp_path / "runs"
        runs = every_run / str(len(list(every_run.glob("*"))) if every_run.exists() else 0)
    machine = Machine(shelf, tmp_path / "bench machine", runs, runpod.clock, tmp_path / "bench machine" / "turns")
    checkout = checkout or checkout_in(tmp_path / "branch's checkout")
    here = here or PlayedHere(
        branch, "the branch's commit", scenarios, shelf, tmp_path / "bench machine", builds, checkout
    )
    remaking = Remaking(BenchRentals(runpod, shelf, runpod.clock, limits, owner), {})
    if main is None:
        return play_the_scenarios(machine, scenarios, made, card, here, open_branches, remaking)
    return compare_with_main(machine, scenarios, made, card, here, main, open_branches, remaking)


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
    scoreboard = bench_run(shelf, made, scenarios, tmp_path, runpod, builds, branch, open_branches)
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
    said_in_the_meeting: dict[str, str] = SAID_IN_THE_MEETING,
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Bench run of `scenarios`, made from the people of `said_in_the_meeting`,
    by default the table of four, each Test clip played from a Recorded hearing remade on a rented GPU by the
    Listener's fake hearing it as `script` has it."""
    shelf = FakeHomeShelf(SteppedClock())
    made = remake_test_clip_set(scenarios, table_of(said_in_the_meeting), shelf, tmp_path / "remaking machine")
    return played_from(shelf, made, scenarios, tmp_path, script=script)


# The Recorded hearings kept on the Home shelf are the state the Bench leaves its fake shelf in, which a test may check
# (CODING_STANDARDS.md, Tests). The Bench's interface offers no way to list them, and one would be offered only for
# tests, so their folder's name is known here as well as in the Bench.
def hearings_on(shelf: FakeHomeShelf) -> dict[str, bytes]:
    """Every Recorded hearing kept on `shelf`, by its name."""
    return {name: content for name, content in shelf.files.items() if name.startswith("recorded-hearings/")}


# Reaches inside the kept hearings, through Hearing's interface, because nothing at the seam makes a hearing whose
# Phone was placed differently while its audio stays the same: remaking the Test clip set changes both. This stands in
# for a hearing kept by an older Bench that placed Phones another way.
def with_phone_moved(shelf: FakeHomeShelf, phone: int, samples: int) -> None:
    """Moves every place kept for Phone `phone`, numbered in the order the Phones tapped to record, by `samples` in
    each Recorded hearing on `shelf`, which is kept as a version of its own, as a hearing made at other places is."""
    for name, content in hearings_on(shelf).items():
        hearing = RecordedHearing.read(content)
        moved = tuple(
            replace(beat, place=beat.place + samples) if beat.phone == phone else beat for beat in hearing.beats
        )
        shelf.delete(name)
        shelf.put(name.replace(".json.gz", "-moved.json.gz"), replace(hearing, beats=moved).written())


def compared(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    branchs_builds: tuple[str, ...] = BUILDS,
    branchs_script: Callable[[Clip], list[Said]] = lambda clip: [],
    mains_script: Callable[[Clip], list[Said]] = lambda clip: [],
    gpus_free: int | None = None,
    mains_lacking: Sequence[str] = (),
    mains_measuring_too: Sequence[str] = (),
) -> tuple[dict[str, Any], str, FakeRunPod]:
    """The results file and the summary of a Bench run of `scenarios` in the set `made` on the branch "try-it",
    compared with main, each played on a machine of its own from the Recorded hearings on `shelf` that the Listener's
    fake of its builds would make: main's `BUILDS`, the branch's `branchs_builds`. Stale hearings are remade on GPUs,
    no more than `gpus_free` at once when it says, whose Listener's fake hears `mains_script` when sent main's code and
    `branchs_script` when sent the branch's; and RunPod, once every GPU it rented has ended. Main's side answers
    lacking the measures named in `mains_lacking`, as main's code would before it has them, and with the measures named
    in `mains_measuring_too`, as main's would once it has measures this code doesn't."""
    runpod = rented_gpus(
        SteppedClock(),
        shelf,
        scenarios,
        tmp_path,
        lambda clip: FakeListener(branchs_script(clip), branchs_builds),
        mains_listener_for=lambda clip: FakeListener(mains_script(clip), BUILDS),
    )
    if gpus_free is not None:
        runpod.has_free(A4000, gpus_free)
    main = FakeSide(
        "main",
        "main's commit",
        scenarios,
        shelf,
        tmp_path / "main's checkout",
        BUILDS,
        mains_checkout(tmp_path),
        mains_lacking,
        mains_measuring_too,
    )
    scoreboard = bench_run(
        shelf, made, scenarios, tmp_path, runpod, branchs_builds, "try-it", ("main", "try-it"), main=main
    )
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

    def test_a_word_placed_6_s_from_when_it_was_said_counts_as_wrong(self, tmp_path: Path) -> None:
        # The clip's last word is heard 6 s late: missed where it was said and extra where it was placed.
        def last_word_late(clip: Clip) -> list[Said]:
            *said, last = heard_as_said(clip)
            return [*said, replace(last, at=last.at + 6.0)]

        results, _ = played([TABLE_OF_FOUR], tmp_path, last_word_late)

        (clip,) = results["scenarios"][0]["test_clips"]
        assert clip["tcpwer"] == 0.1

    def test_a_big_table_of_12_people_heard_as_24_temporary_voices_scores_each_persons_second_voice_as_the_wrong_person(
        self, tmp_path: Path
    ) -> None:
        # Each person's last word, after their pause, is heard from a second speaker on the same Phone, so a voice of
        # its own: 24 voices for 12 people. Each person is paired with the voice of their first four words, so each
        # last word is missed and extra, 24 wrong of 60 said; whoever said them, every word is right.
        def last_words_from_second_voices(clip: Clip) -> list[Said]:
            last_words = {words.split()[-1] for words in SAID_IN_A_BIG_MEETING.values()}
            return [
                replace(said, speaker=f"{said.speaker} again") if said.words in last_words else said
                for said in heard_as_said(clip)
            ]

        results, _ = played([TABLE_OF_TWELVE], tmp_path, last_words_from_second_voices, SAID_IN_A_BIG_MEETING)

        (clip,) = results["scenarios"][0]["test_clips"]
        assert (clip["words_said"], clip["tcpwer"], clip["greedy_tcorc_wer"], clip["wrong_person"]) == (
            60,
            0.4,
            0.0,
            0.4,
        )
        assert (clip["missed_words"], clip["extra_words"]) == (12, 12)

    def test_words_cleaned_up_the_same_way_on_both_sides_are_right(self, tmp_path: Path) -> None:
        # CHiME-8's English text clean-up lowercases and drops punctuation on both sides before comparing (ADR 66).
        def shouted(clip: Clip) -> list[Said]:
            return [replace(said, words=said.words.upper() + "!") for said in heard_as_said(clip)]

        results, _ = played([TABLE_OF_FOUR], tmp_path, shouted)

        (clip,) = results["scenarios"][0]["test_clips"]
        assert clip["tcpwer"] == 0.0


class TestSimulatedPhones:
    def test_a_guests_phone_joins_with_the_invite_and_its_words_are_placed_on_the_sessions_clock(
        self, tmp_path: Path
    ) -> None:
        # Only the second Phone, on its own made-up clock, hears anyone: a word is right only if it joined the
        # session and the Clock match placed it. Bob starts talking where the first Phone, which this seed seats him
        # nearer, is louder, so his first word is heard from it alone, where the fake hears nothing: missed.
        results, _ = played([TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip, phone=2))

        (clip,) = results["scenarios"][0]["test_clips"]
        assert (clip["missed_words"], clip["extra_words"], clip["misheard_words"]) == (1, 0, 0)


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

    def test_a_hearing_replays_as_before_after_a_change_that_moves_no_place(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        results, summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)

        (clip,) = results["scenarios"][0]["test_clips"]
        assert (clip["tcpwer"], clip["largest_place_gap_samples"], clip["place_gap_warning"]) == (0.0, 0, False)
        assert "Remade" not in summary

    def test_a_recorded_hearing_keeps_each_guess_with_its_log_score_likeliest_first(self, tmp_path: Path) -> None:
        shelf, _ = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        (kept,) = hearings_on(shelf).values()
        guessed = {stretch.likeliest for beat in RecordedHearing.read(kept).beats for stretch in beat.heard.guesses}

        # The fake's likeliest guess scores 0 and each next one 1 less: a letter of "hazel", a word break, and nothing
        # said.
        assert (Guess("z", 0.0), Guess("", -1.0)) in guessed
        assert (Guess(" ", 0.0), Guess("", -1.0)) in guessed
        assert (Guess("", 0.0),) in guessed

    def test_a_recorded_hearing_keeps_a_voiceprint_of_every_phones_turns_alike_only_for_the_same_person(
        self, tmp_path: Path
    ) -> None:
        shelf, _ = recorded(
            [SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: [*heard_as_said(clip, phone=1), *heard_as_said(clip, phone=2)]
        )

        (kept,) = hearings_on(shelf).values()
        turns = [(beat.phone, turn) for beat in RecordedHearing.read(kept).beats for turn in beat.heard.turns]

        # Both Phones hear both people who talk; each Phone numbers them in the order it first hears them, so here
        # alike. The fake's voiceprints of one person are alike on any Phone, and of two people not at all.
        assert {(phone, turn.speaker) for phone, turn in turns} == {(1, 0), (1, 1), (2, 0), (2, 1)}
        likenesses = {
            (one.speaker == other.speaker, one.voiceprint.likeness(other.voiceprint))
            for (_, one), (_, other) in itertools.combinations(turns, 2)
        }
        assert likenesses == {(True, 1.0), (False, 0.0)}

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

    def test_a_branchs_remade_hearings_never_overwrite_mains_on_the_home_shelf(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        mains = hearings_on(shelf)

        # A branch with a new model build remakes its hearings, on a Card that hears nothing.
        played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, builds=("speech model 2", "diarizer 1"))

        assert {name: hearings_on(shelf)[name] for name in mains} == mains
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

    def test_each_rented_gpu_fetches_only_the_test_clips_it_hears_from_the_home_shelf(self, tmp_path: Path) -> None:
        four_clips = replace(TINY_TABLE_OF_FOUR, clips=4)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([four_clips], source_meetings(), shelf, tmp_path / "remaking machine")
        runpod = rented_gpus(
            SteppedClock(), shelf, [four_clips], tmp_path, lambda clip: FakeListener(heard_as_said(clip), BUILDS)
        )
        runpod.has_free(A4000, 2)

        scoreboard = bench_run(shelf, made, [four_clips], tmp_path, runpod)

        # Each Phone's audio is fetched twice: once by the Bench's machine, which plays the whole set, and once by the
        # one GPU that hears its clip, rather than by every GPU.
        assert isinstance(scoreboard, Scoreboard), scoreboard
        audio = [name for name in shelf.fetched if name.endswith(".flac")]
        assert len(audio) > 4
        assert all(audio.count(name) == 2 for name in audio)

    def test_a_bench_run_asked_for_a_kind_of_card_remakes_on_only_that_kind_and_keeps_its_hearings_beside_another_cards(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([TINY_TABLE_OF_FOUR], source_meetings(), shelf, tmp_path / "remaking machine")
        runpod = rented_gpus(
            SteppedClock(),
            shelf,
            [TINY_TABLE_OF_FOUR],
            tmp_path,
            lambda clip: FakeListener(heard_as_said(clip), BUILDS),
            [A4000, L4],
        )

        on_the_cheapest = bench_run(shelf, made, [TINY_TABLE_OF_FOUR], tmp_path, runpod)
        on_the_l4 = bench_run(shelf, made, [TINY_TABLE_OF_FOUR], tmp_path, runpod, card="NVIDIA L4")
        on_the_a4000 = bench_run(shelf, made, [TINY_TABLE_OF_FOUR], tmp_path, runpod, card="NVIDIA RTX A4000")

        # The A4000's hearing doesn't count for the L4, so the clip is remade on an L4, though the A4000 is cheaper;
        # the run asked for the A4000 then plays its own hearing, renting nothing.
        assert sorted(card.name for card in runpod.ended.values()) == ["NVIDIA L4", "NVIDIA RTX A4000"]
        for scoreboard, card in (
            (on_the_cheapest, "NVIDIA RTX A4000"),
            (on_the_l4, "NVIDIA L4"),
            (on_the_a4000, "NVIDIA RTX A4000"),
        ):
            assert isinstance(scoreboard, Scoreboard), scoreboard
            (clip,) = json.loads((scoreboard.folder / "results.json").read_text())["scenarios"][0]["test_clips"]
            assert clip["card"] == card

    def test_what_each_rented_gpu_printed_its_app_log_among_it_is_kept_beside_the_runs_results(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY_TABLE_OF_FOUR, clips=2)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([two_clips], source_meetings(), shelf, tmp_path / "remaking machine")
        runpod = FakeRunPod([A4000], SteppedClock())
        gpus = itertools.count(1)

        # Each GPU hears its clip and prints an App log entry naming itself.
        def on_a_gpu(files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> str:
            number = next(gpus)
            hear_on_this_gpu(
                files,
                [two_clips],
                shelf,
                tmp_path / f"gpu-{number}",
                lambda clip: FakeListener(heard_as_said(clip), BUILDS),
            )
            return f'INFO:voicewell.hearing:Shared trip {{"gpu {number}": 1}}\n'

        runpod.runs_commands_as(on_a_gpu)
        scoreboard = bench_run(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(scoreboard, Scoreboard), scoreboard
        assert sorted(path.read_text() for path in scoreboard.folder.glob("gpu-*[0-9].log")) == [
            'INFO:voicewell.hearing:Shared trip {"gpu 1": 1}\n',
            'INFO:voicewell.hearing:Shared trip {"gpu 2": 1}\n',
        ]

    def test_each_gpu_that_finished_its_share_leaves_its_runpod_log_beside_what_it_printed_read_before_it_was_ended(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY_TABLE_OF_FOUR, clips=2)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([two_clips], source_meetings(), shelf, tmp_path / "remaking machine")
        runpod = rented_gpus(
            SteppedClock(), shelf, [two_clips], tmp_path, lambda clip: FakeListener(heard_as_said(clip), BUILDS)
        )
        # RunPod's log of each GPU, as it reads until the GPU is ended.
        for gpu in ("gpu-1", "gpu-2"):
            runpod.has_runpod_log(
                gpu,
                f"System: pulled RunPod's template on {gpu}\nSystem: started the container\n"
                f"Container: Python started on {gpu}\n",
            )
        scoreboard = bench_run(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(scoreboard, Scoreboard), scoreboard
        for gpu in ("gpu-1", "gpu-2"):
            assert (scoreboard.folder / f"{gpu}.runpod.log").read_text() == (
                f"System: pulled RunPod's template on {gpu}\nSystem: started the container\n"
                f"Container: Python started on {gpu}\n"
            )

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
        (kept,) = hearings_on(shelf).values()
        assert RecordedHearing.read(kept).card == "NVIDIA RTX A4000"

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

    def test_a_gpu_whose_share_failed_leaves_its_runpod_log_in_the_runs_folder_which_the_stopped_run_names(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY_TABLE_OF_FOUR, clips=2)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([two_clips], source_meetings(), shelf, tmp_path / "remaking machine")

        # The second GPU fails on the second clip.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-2":
                raise RuntimeError("the GPU ran out of memory")
            return FakeListener(heard_as_said(clip), BUILDS)

        runpod = rented_gpus(SteppedClock(), shelf, [two_clips], tmp_path, listener_for)
        runpod.has_runpod_log("gpu-2", "System: started the container\nContainer: CUDA out of memory\n")
        outcome = bench_run(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(outcome, Stopped)
        assert runpod.running == {}
        (kept,) = (tmp_path / "runs").glob("*/*/gpu-2.runpod.log")
        assert kept.read_text() == "System: started the container\nContainer: CUDA out of memory\n"
        assert str(kept.parent) in outcome.reason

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
                second_runs.append(
                    bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path / "second", runpod, MODEL_2, "try-it")
                )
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
        asyncio.run(runpod.rent_for_a_job(A4000, "killed"))
        session = asyncio.run(runpod.rent(H100))

        outcome = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)

        assert isinstance(outcome, Scoreboard), outcome
        assert list(runpod.running) == [session]

    def test_a_bench_gpu_left_running_by_a_killed_run_leaves_its_runpod_log_in_the_folder_of_the_run_that_ends_it(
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
        # An earlier run was killed outright while its GPU worked.
        left_over = asyncio.run(runpod.rent_for_a_job(A4000, "killed"))
        assert left_over is not None
        runpod.has_runpod_log(left_over, "Container: killed while hearing\n")

        scoreboard = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)

        assert isinstance(scoreboard, Scoreboard), scoreboard
        assert runpod.running == {}
        assert (scoreboard.folder / f"left-over-{left_over}.runpod.log").read_text() == (
            "Container: killed while hearing\n"
        )

    def test_hearings_brought_home_that_still_wont_replay_stop_the_run_naming_each_clip_and_phone(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        with_phone_moved(shelf, phone=2, samples=9)
        # The rented GPU brings home nothing new, so the hearing still lands 9 samples off.
        runpod = FakeRunPod([A4000], SteppedClock())

        outcome = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)

        assert isinstance(outcome, Stopped)
        assert "typical-table-1" in outcome.reason
        assert "phone-2" in outcome.reason
        assert "9 samples" in outcome.reason
        assert runpod.running == {}


class TestStoppingARun:
    @pytest.mark.parametrize(
        ("stop", "in_the_background"),
        [
            # Ctrl-C at the keyboard.
            ([signal.SIGINT], False),
            # A background command stopped, which ignores Ctrl-C's signal as every command started in the background
            # does: `uv run` passes the terminate signal on to the Bench as well, so it comes twice.
            ([signal.SIGTERM, signal.SIGTERM], True),
            # The session a background command runs in closing.
            ([signal.SIGHUP], True),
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

    def test_each_gpu_ended_because_the_run_was_stopped_leaves_its_runpod_log_in_the_runs_folder(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(SHORT_TABLE_OF_FOUR, clips=2)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([two_clips], table_of(), shelf, tmp_path / "remaking machine")
        runpod = FakeRunPod([A4000], SteppedClock())

        # While both rented GPUs work, the owner presses Ctrl-C.
        def stopped_while_working(_files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            if len(runpod.running) == 2 and not runpod.ended:
                os.kill(os.getpid(), signal.SIGINT)
            raise NeverEnds

        runpod.runs_commands_as(stopped_while_working)
        for gpu in ("gpu-1", "gpu-2"):
            runpod.has_runpod_log(gpu, f"System: started the container on {gpu}\n")

        ctrl_c = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            with pytest.raises(KeyboardInterrupt):
                bench_run(shelf, made, [two_clips], tmp_path, runpod)
        finally:
            signal.signal(signal.SIGINT, ctrl_c)

        assert runpod.running == {}
        kept = {path.name: path.read_text() for path in (tmp_path / "runs").glob("*/*/*.runpod.log")}
        assert kept == {
            "gpu-1.runpod.log": "System: started the container on gpu-1\n",
            "gpu-2.runpod.log": "System: started the container on gpu-2\n",
        }

    def test_a_gpu_whose_runpod_log_is_being_read_when_the_run_is_stopped_still_leaves_it_and_is_ended(
        self, tmp_path: Path
    ) -> None:
        one_clip = replace(TINY_TABLE_OF_FOUR, clips=1)
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([one_clip], source_meetings(), shelf, tmp_path / "remaking machine")
        runpod = rented_gpus(
            SteppedClock(), shelf, [one_clip], tmp_path, lambda clip: FakeListener(heard_as_said(clip), BUILDS)
        )
        runpod.has_runpod_log("gpu-1", "System: started the container\n")
        # The GPU finishes its share, and the owner presses Ctrl-C just as its Runpod log is being read.
        runpod.reads_runpod_logs_while(lambda _gpu: os.kill(os.getpid(), signal.SIGINT))

        ctrl_c = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            with pytest.raises(KeyboardInterrupt):
                bench_run(shelf, made, [one_clip], tmp_path, runpod)
        finally:
            signal.signal(signal.SIGINT, ctrl_c)

        assert runpod.running == {}
        (kept,) = (tmp_path / "runs").glob("*/*/gpu-1.runpod.log")
        assert kept.read_text() == "System: started the container\n"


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
        session = asyncio.run(runpod.rent(H100))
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
        second = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, MODEL_2, owner=no, limits=on_the_b200)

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
    def test_an_install_trial_rents_its_gpu_as_a_bench_job_so_no_deploy_waits_behind_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        renting = Renting(runpod, FakeSessionGpus(runpod, "session.example"), runpod.clock, OWNERS_LIMITS.price)
        seen: list[tuple[bool, dict[str, str], Mapping[str, str]]] = []

        def on_the_gpu(_files: Mapping[str, bytes], secrets: Mapping[str, str]) -> str:
            seen.append(
                (asyncio.run(renting.any_session_live_or_starting()), asyncio.run(runpod.rented_for_jobs()), secrets)
            )
            return "both models loaded\n"

        runpod.runs_commands_as(on_the_gpu)

        assert install_trial(runpod, FakeHomeShelf(SteppedClock()), tmp_path)

        # While its GPU worked, no session was live or starting, and the GPU was a Bench job's.
        ((session_live_or_starting, jobs, secrets),) = seen
        assert not session_live_or_starting
        assert list(jobs) == ["gpu-1"]
        assert secrets == {"HF_TOKEN": "the owner's Hugging Face key"}
        assert runpod.running == {}
        printed = capsys.readouterr().out
        assert "Rented GPU gpu-1 on NVIDIA RTX A4000 at $0.60/h, quoted at $0.30 at most." in printed
        assert "both models loaded" in printed
        assert "Ended GPU gpu-1 after 1.0 min, about $0.01 at its price." in printed

    def test_an_install_trial_past_the_rental_and_day_limits_rents_nothing_without_the_owners_yes_and_only_within_the_price_limit(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        runpod = FakeRunPod([H100, A4000], SteppedClock())
        # A session has run 3 hours 20 minutes today on a $3 Card: $10 charged, so any trial would pass the Day limit;
        # and a Rental limit of 10 cents is passed too.
        asyncio.run(runpod.rent(H100))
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
            # A background command stopped: `uv run` passes the terminate signal on as well, so it comes twice.
            ([signal.SIGTERM, signal.SIGTERM], True),
            # The terminal the trial runs in closing.
            ([signal.SIGHUP], True),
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

    def test_an_install_trial_stopped_at_the_owners_question_says_nothing_it_rented_is_left_running(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())

        # Asked about a quote over a Rental limit of 10 cents, the owner presses Ctrl-C at the question.
        def presses_ctrl_c(_question: str) -> bool:
            raise KeyboardInterrupt

        with pytest.raises(KeyboardInterrupt):
            install_trial(runpod, FakeHomeShelf(SteppedClock()), tmp_path, presses_ctrl_c, Decimal("0.10"))

        assert runpod.running == {}
        assert runpod.ended == {}
        printed = capsys.readouterr().out
        assert "Stopped before its GPU was ready, and nothing it rented is left running." in printed
        assert "logs are kept" not in printed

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
                remakes.append(
                    bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path / str(builds), runpod, builds, "try-it")
                )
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

    def test_the_results_file_says_what_each_side_was_played_with(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        results, _, _ = compared(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, MODEL_2, heard_as_said)

        branchs, mains = results["played_with"], results["main"]["played_with"]
        assert (branchs["commit"], branchs["builds"], branchs["cards"]) == (
            "the branch's commit",
            list(MODEL_2),
            ["NVIDIA RTX A4000"],
        )
        assert (mains["commit"], mains["builds"], mains["cards"]) == (
            "main's commit",
            list(BUILDS),
            ["NVIDIA RTX A4000"],
        )
        for played_with in (branchs, mains):
            assert {"window_seconds", "times_heard", "converter"} <= set(played_with)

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

    def test_one_gpu_hears_both_sides_clips_each_by_its_own_sides_code(self, tmp_path: Path) -> None:
        # Neither side has a Recorded hearing yet, and only one GPU is free. Main's code hears every word; the
        # branch's hears none.
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")

        results, summary, runpod = compared(
            shelf,
            made,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            ("speech model 2", "diarizer 1"),
            mains_script=heard_as_said,
            gpus_free=1,
        )

        (scenario,) = results["comparison"]["scenarios"]
        assert (scenario["tcpwer"]["main"], scenario["tcpwer"]["branch"]) == (0.0, 1.0)
        # One GPU heard both, a minute for each side's clips at $0.60 an hour, within its quote of a start for each.
        assert list(runpod.ended) == ["gpu-1"]
        assert asyncio.run(runpod.spent("gpu-1")) == Decimal("0.02")
        assert results["remake"]["gpus"] == 1
        assert not results["remake"]["stopped_at_its_quote"]
        assert (
            "Remade on 1 rented GPU the Recorded hearings of 1 of 1 Test clips for try-it and 1 for main, about "
            "$0.02 by price × time." in summary
        )

    def test_both_sides_play_each_clip_from_hearings_on_the_card_main_first_kept_one_on_and_say_when_they_cant(
        self, tmp_path: Path
    ) -> None:
        days = SteppedClock()
        shelf = FakeHomeShelf(days)
        made = remake_test_clip_set([TINY_TABLE_OF_FOUR], source_meetings(), shelf, tmp_path / "remaking machine")
        both = ("main", "try-it")

        def remade_on(card: Card, builds: tuple[str, ...], branch: str) -> None:
            """A day on, the clip's hearing remade on `card` alone by a run on `branch` with the Listener of `builds`."""
            asyncio.run(days.sleep(DAY))
            runpod = rented_gpus(
                SteppedClock(),
                shelf,
                [TINY_TABLE_OF_FOUR],
                tmp_path,
                lambda clip: FakeListener(heard_as_said(clip), builds),
                [A4000, L4],
            )
            ran = bench_run(shelf, made, [TINY_TABLE_OF_FOUR], tmp_path, runpod, builds, branch, both, card=card.name)
            assert isinstance(ran, Scoreboard), ran

        def compared_cards() -> tuple[str, str, str]:
            """The Card each side's clip was played from in a run on the branch compared with main, and the summary."""
            main = PlayedHere(
                "main",
                "main's commit",
                [TINY_TABLE_OF_FOUR],
                shelf,
                tmp_path / "main's checkout",
                BUILDS,
                mains_checkout(tmp_path),
            )
            runpod = FakeRunPod([A4000], SteppedClock())
            ran = bench_run(shelf, made, [TINY_TABLE_OF_FOUR], tmp_path, runpod, MODEL_2, "try-it", both, main=main)
            assert isinstance(ran, Scoreboard), ran
            results = json.loads((ran.folder / "results.json").read_text())
            ((mains,),) = [scenario["test_clips"] for scenario in results["main"]["scenarios"]]
            ((branchs,),) = [scenario["test_clips"] for scenario in results["scenarios"]]
            return mains["card"], branchs["card"], ran.summary

        # Main's hearing is made on an L4 and then on an A4000; the branch's on an A4000 alone.
        remade_on(L4, BUILDS, "main")
        remade_on(A4000, BUILDS, "main")
        remade_on(A4000, MODEL_2, "try-it")
        mains, branchs, summary = compared_cards()
        # Main plays the L4's, its first; the branch has none, so plays the A4000's, and the summary says so.
        assert (mains, branchs) == ("NVIDIA L4", "NVIDIA RTX A4000")
        assert (
            "- typical-table-1 was played from a hearing made on an NVIDIA L4 for main and on an NVIDIA RTX A4000 for "
            "try-it, so its move holds the two Cards' noise." in summary
        )
        # Once the branch has an L4's too, both play the L4's, and nothing is said.
        remade_on(L4, MODEL_2, "try-it")
        mains, branchs, summary = compared_cards()
        assert (mains, branchs) == ("NVIDIA L4", "NVIDIA L4")
        assert "two Cards' noise" not in summary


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

    def test_without_the_headline_on_main_no_real_move_is_judged_on_it_and_speed_still_is(self, tmp_path: Path) -> None:
        # The branch's new model build misses the last 2 of each clip's words, which main would hear.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)

        _, summary, _ = compared(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, MODEL_2, mains_lacking=("tcpwer",))

        assert (
            "No Real move can be judged on the words wrong by tcpWER until main measures it; the moves below are "
            "judged without it." in summary
        )
        # Main's column shows — for the headline beside the statement, and the headline is in no move below it.
        assert "judged without it.\n- Typical table: 20.0% of words wrong against — on main\n\nBetter beyond" in summary
        assert "of words wrong, up from" not in summary
        assert "Worse beyond what the Test clips can tell apart: nothing." in summary
        assert "- Typical table: words became final typically" in summary
        assert "- Typical table: the slowest one word in ten became final" in summary

    def test_without_speed_on_main_no_real_move_is_judged_on_it_and_the_headline_still_is(self, tmp_path: Path) -> None:
        # The branch's new model build misses the last 2 of each clip's words, which main would hear.
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        recorded([SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: heard_as_said(clip)[:-2], MODEL_2, shelf)

        _, summary, _ = compared(
            shelf,
            made,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            MODEL_2,
            mains_lacking=("speed_median_s", "speed_90th_percentile_s"),
        )

        assert (
            "No Real move can be judged on typical speed or the slowest one word in ten's speed until main "
            "measures them; the moves below are judged without them." in summary
        )
        assert (
            "judged without them.\n- Typical table: words became final typically 1.75 s after being said against — on "
            "main\n- Typical table: the slowest one word in ten became final 2.50 s after being said against — on main\n"
            in summary
        )
        assert "after being said, as on main" not in summary
        assert "- Typical table: 20.0% of words wrong, up from 0.0% on main" in summary

    def test_without_one_speed_measure_on_main_no_real_move_is_judged_on_it_and_the_other_still_is(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        _, summary, _ = compared(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, mains_lacking=("speed_90th_percentile_s",)
        )

        assert "main doesn't measure the slowest one word in ten's speed yet; its column shows —" in summary
        assert (
            "No Real move can be judged on the slowest one word in ten's speed until main measures it; the moves "
            "below are judged without it.\n- Typical table: the slowest one word in ten became final 2.50 s after "
            "being said against — on main\n" in summary
        )
        assert "- Typical table: words became final typically 1.75 s after being said, as on main" in summary
        assert "- Typical table: 0.0% of words wrong, as on main" in summary

    def test_without_the_headline_or_speed_on_main_no_move_is_listed_as_better_worse_or_within(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        _, summary, _ = compared(
            shelf,
            made,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            mains_lacking=("tcpwer", "speed_median_s", "speed_90th_percentile_s"),
        )

        assert (
            "No Real move can be judged on the words wrong by tcpWER or typical speed or the slowest one word in "
            "ten's speed until main measures them.\n" in summary
        )
        assert "the Test clips can tell apart:" not in summary
        assert "0.0% missed against 0.0%" in summary

    def test_a_measure_main_has_that_the_branch_doesnt_know_is_left_out(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        results, summary, _ = compared(
            shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, mains_measuring_too=("a measure from the future",)
        )

        assert "a measure from the future" not in json.dumps(results)
        assert "a measure from the future" not in summary
        assert "doesn't measure" not in summary
        assert "- Typical table: 0.0% of words wrong, as on main" in summary

    def test_mains_kept_scores_lacking_a_measure_show_it_as_a_dash_when_reused(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        first, first_summary = beside_main(shelf, made, tmp_path, runpod, mains_lacking=("greedy_tcorc_wer",))

        second, second_summary = beside_main(shelf, made, tmp_path, runpod, mains_lacking=("greedy_tcorc_wer",))

        assert second["main"]["scores"] == "reused"
        assert second["main"]["not_measured"] == ["greedy_tcorc_wer"]
        assert second["main"]["scenarios"] == first["main"]["scenarios"]
        assert second_summary == first_summary
        assert "main doesn't measure greedy tcORC-WER yet; its column shows —" in second_summary

    def test_a_run_where_main_measures_everything_says_nothing_about_measures_main_lacks(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        results, summary, _ = compared(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)

        assert "doesn't measure" not in summary
        assert "No Real move can be judged" not in summary
        assert results["main"]["not_measured"] == []


class TestHomeShelfHousekeeping:
    def test_every_run_records_how_full_the_home_shelf_is_and_the_summary_warns_past_15_gb(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        shelf.elsewhere_bytes = 14_000_000_000

        under, under_summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)
        shelf.elsewhere_bytes = 15_000_000_000
        over, over_summary = played_from(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path)

        # The tiny set and its hearings add well under 10 megabytes to what the rest of the Home shelf holds.
        assert 14_000_000_000 < under["home_shelf_bytes"] < 14_010_000_000
        assert "The Home shelf holds 14.0 GB." in under_summary
        assert "past 15 GB" not in under_summary
        assert 15_000_000_000 < over["home_shelf_bytes"] < 15_010_000_000
        assert "The Home shelf holds 15.0 GB, past 15 GB" in over_summary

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


# Two files every replay loads, and one no replay does: the script a rented GPU starts with.
LOADED = "src/voicewell/bench/replaying/scoring/__init__.py"
ALSO_LOADED = "src/voicewell/session_app/__init__.py"
NEVER_LOADED = "src/voicewell/bench/on_a_rented_gpu.sh"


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
    card: str | None = None,
    scenarios: Sequence[Recipe] = (SHORT_TABLE_OF_FOUR,),
    mains_lacking: Sequence[str] = (),
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a run on the branch "try-it" of `checkout`, by default `changed_branch`,
    compared with main's checkout, a second after the test's last, its results kept beside every earlier such run's;
    asked for the kind of Card named `card`, if any, and remaking stale hearings on GPUs rented from `runpod`. Main's
    side answers lacking the measures named in `mains_lacking`, as main's code would before it has them."""
    asyncio.run(runpod.clock.sleep(1))
    main = FakeSide(
        "main",
        "main's commit",
        scenarios,
        shelf,
        tmp_path / "main's checkout",
        BUILDS,
        mains_checkout(tmp_path),
        mains_lacking,
    )
    ran = bench_run(
        shelf,
        made,
        scenarios,
        tmp_path,
        runpod,
        branch="try-it",
        open_branches=("main", "try-it"),
        card=card,
        main=main,
        checkout=checkout or changed_branch(tmp_path),
        runs=tmp_path / "kept runs",
    )
    assert isinstance(ran, Scoreboard), ran
    return json.loads((ran.folder / "results.json").read_text()), ran.summary


def edited_json(text: str, edit: Callable[[Any], object]) -> str:
    """The JSON `text`, as `edit` leaves it once read."""
    read = json.loads(text)
    edit(read)
    return json.dumps(read)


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
        [(ALSO_LOADED, "played"), ("uv.lock", "played"), ("the Test clip set", "played"), (NEVER_LOADED, "reused")],
    )
    def test_main_is_played_again_once_a_file_its_replay_loads_the_lock_file_or_the_test_clip_set_changes_and_not_for_a_file_it_never_loads(
        self, tmp_path: Path, change: str, mains_scores: str
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        scenarios = [SHORT_TABLE_OF_FOUR]
        clock = SteppedClock()
        runpod = rented_gpus(clock, shelf, scenarios, tmp_path, lambda clip: FakeListener([], BUILDS))
        beside_main(shelf, made, tmp_path, runpod)

        if change == "the Test clip set":
            scenarios = [replace(SHORT_TABLE_OF_FOUR, seed=SHORT_TABLE_OF_FOUR.seed + 1)]
            made = remake_test_clip_set(scenarios, table_of(), shelf, tmp_path / "remaking machine")
            runpod = rented_gpus(clock, shelf, scenarios, tmp_path, lambda clip: FakeListener([], BUILDS))
        else:
            edit(mains_checkout(tmp_path), change)
        second, _ = beside_main(shelf, made, tmp_path, runpod, scenarios=scenarios)

        assert second["main"]["scores"] == mains_scores

    def test_main_played_in_its_own_checkout_is_reused_after_the_rest_of_the_bench_changes(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        started_on_a_branch(shelf, made, tmp_path, runpod)

        # The summary, comparing, remaking, renting and the results file: Bench code no replay loads (ADR 72).
        for rest_of_the_bench in (
            "scoreboard",
            "comparing",
            "fresh_scores",
            "remaking",
            "bench_rental",
            "replaying/mains_kept_scores",
        ):
            edit(mains_checkout(tmp_path), f"src/voicewell/bench/{rest_of_the_bench}.py")
        second = started_on_a_branch(shelf, made, tmp_path, runpod)

        assert isinstance(second, Scoreboard), second
        assert json.loads((second.folder / "results.json").read_text())["main"]["scores"] == "reused"

    def test_a_merged_branchs_side_is_shown_as_mains_kept_scores(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        before_the_merge, _ = beside_main(shelf, made, tmp_path, runpod)

        # The branch is merged, and a new branch from main changes another file.
        edit(mains_checkout(tmp_path), LOADED)
        next_branch = checkout_in(tmp_path / "the next branch's code")
        edit(next_branch, LOADED)
        edit(next_branch, ALSO_LOADED)
        after_the_merge, _ = beside_main(shelf, made, tmp_path, runpod, next_branch)

        assert after_the_merge["main"]["scores"] == "reused"
        assert after_the_merge["main"]["label"] == before_the_merge["label"]
        assert after_the_merge["main"]["scenarios"] == before_the_merge["scenarios"]

    def test_a_run_naming_a_kind_of_card_plays_main_and_keeps_no_label(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        beside_main(shelf, made, tmp_path, runpod)

        on_a_card, _ = beside_main(shelf, made, tmp_path, runpod, card=A4000.name)

        assert (on_a_card["main"]["scores"], on_a_card["scores"]) == ("played", "played")
        assert (on_a_card["main"]["label"], on_a_card["label"]) == (None, None)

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

    @pytest.mark.parametrize(
        "broken",
        [
            pytest.param(lambda text: text[:-40], id="isn't valid"),
            pytest.param(lambda text: "\udcff", id="isn't text"),
            pytest.param(
                lambda text: edited_json(text, lambda results: results["main"].pop("scenarios")),
                id="lacks its Scenarios",
            ),
            pytest.param(
                lambda text: edited_json(text, lambda results: results["main"]["scenarios"][0].pop("test_clips")),
                id="lacks its clips",
            ),
            pytest.param(
                lambda text: edited_json(text, lambda results: results["main"]["label"].pop("lock")),
                id="lacks its label",
            ),
            pytest.param(
                lambda text: edited_json(text, lambda results: results["main"].update(not_measured=None)),
                id="lists what main didn't measure as nothing",
            ),
            pytest.param(lambda text: json.dumps(["nothing", "the Bench wrote"]), id="is no results file at all"),
        ],
    )
    def test_a_results_file_that_cant_be_read_is_skipped_and_main_is_played_the_normal_way(
        self, tmp_path: Path, broken: Callable[[str], str]
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        beside_main(shelf, made, tmp_path, runpod)
        (results_file,) = (tmp_path / "kept runs").glob("*/results.json")
        results_file.write_bytes(broken(results_file.read_text()).encode(errors="surrogateescape"))

        second, summary = beside_main(shelf, made, tmp_path, runpod)

        assert second["main"]["scores"] == "played"
        assert second["main"]["label"] is not None
        assert "- Typical table: 0.0% of words wrong, as on main" in summary

    def test_an_older_results_file_lacking_a_measure_is_reused_as_mains_kept_scores_showing_it_as_a_dash(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        first, _ = beside_main(shelf, made, tmp_path, runpod)
        # Written by older code: no greedy tcORC-WER in any clip, nor a list of what main didn't measure, but a
        # measure this code has since dropped.
        (results_file,) = (tmp_path / "kept runs").glob("*/results.json")

        def written_by_older_code(results: dict[str, Any]) -> None:
            del results["main"]["not_measured"]
            for scenario in results["main"]["scenarios"]:
                del scenario["greedy_tcorc_wer"]
                for clip in scenario["test_clips"]:
                    del clip["greedy_tcorc_wer"]
                    clip["a dropped measure"] = 0.5

        results_file.write_text(edited_json(results_file.read_text(), written_by_older_code))

        second, summary = beside_main(shelf, made, tmp_path, runpod)

        assert second["main"]["scores"] == "reused"
        assert second["main"]["label"] == first["main"]["label"]
        assert second["main"]["not_measured"] == ["greedy_tcorc_wer"]
        (clip,) = second["main"]["scenarios"][0]["test_clips"]
        assert clip["greedy_tcorc_wer"] is None
        assert clip["tcpwer"] == 0.0
        assert "a dropped measure" not in json.dumps(second)
        assert "main doesn't measure greedy tcORC-WER yet; its column shows —" in summary
        assert "wrong whoever said them (greedy tcORC-WER) against —" in summary
        assert "- Typical table: 0.0% of words wrong, as on main" in summary

    @pytest.mark.parametrize(
        "lacking", [pytest.param(("tcpwer",), id="its figure"), pytest.param(("tcpwer", "wrong_words"), id="and count")]
    )
    def test_an_older_results_file_lacking_the_headline_is_reused_with_no_real_move_judged_on_it(
        self, tmp_path: Path, lacking: tuple[str, ...]
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        beside_main(shelf, made, tmp_path, runpod)
        # Written by older code that had no tcpWER, perhaps nor the count of words wrong behind it, nor a list of what
        # main didn't measure.
        (results_file,) = (tmp_path / "kept runs").glob("*/results.json")

        def written_by_older_code(results: dict[str, Any]) -> None:
            del results["main"]["not_measured"]
            for scenario in results["main"]["scenarios"]:
                del scenario["tcpwer"]
                for clip in scenario["test_clips"]:
                    for field in lacking:
                        del clip[field]

        results_file.write_text(edited_json(results_file.read_text(), written_by_older_code))

        second, summary = beside_main(shelf, made, tmp_path, runpod)

        assert second["main"]["scores"] == "reused"
        assert (
            "No Real move can be judged on the words wrong by tcpWER until main measures it; the moves below are "
            "judged without it.\n- Typical table: 0.0% of words wrong against — on main\n" in summary
        )
        assert second["main"]["not_measured"] == ["tcpwer"]
        (clip,) = second["main"]["scenarios"][0]["test_clips"]
        assert clip["tcpwer"] is None
        assert clip["wrong_words"] is None
        assert "- Typical table: words became final typically" in summary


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
        for name in hearings_on(shelf):
            shelf.delete(name)
        results, summary = beside_main(shelf, made, tmp_path, runpod, branch)

        assert "Nothing was played, as nothing the Bench plays changed" in summary
        assert results["nothing_the_bench_plays_changed"] is True
        assert runpod.ended == {}
        assert hearings_on(shelf) == {}


def try_it_paused(shelf: FakeHomeShelf, made: str, tmp_path: Path, paused: str, signals: Path) -> Scoreboard | Stopped:
    """A run on the branch "try-it" compared with main's checkout, of the table of four in the set `made` on `shelf`,
    whose `paused` side, "main" or "try-it", fetches its Recorded hearings from the Home shelf held as
    `holding_fetches` holds it, with `signals`: it makes `fetching` there once it plays, and waits for `go`."""
    scenarios = [SHORT_TABLE_OF_FOUR]

    def side(name: str, local_copies: Path, checkout: Path) -> PlayedHere:
        held = shelf.holding_fetches("recorded-hearings/", signals) if name == paused else shelf
        return PlayedHere(name, f"{name}'s commit", scenarios, held, local_copies, BUILDS, checkout)

    main = side("main", tmp_path / "main's checkout", mains_checkout(tmp_path))
    here = side("try-it", tmp_path / "bench machine", checkout_in(tmp_path / "branch's checkout"))
    runpod = FakeRunPod([A4000], SteppedClock())
    return bench_run(
        shelf,
        made,
        scenarios,
        tmp_path,
        runpod,
        branch="try-it",
        open_branches=("main", "try-it"),
        main=main,
        here=here,
    )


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
    @pytest.mark.parametrize("paused", ["main", "try-it"])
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

    def test_a_full_run_waiting_its_turn_has_already_remade_its_stale_hearings_on_rented_gpus(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        signals = tmp_path / "signals"
        signals.mkdir()
        printed = tmp_path / "printed"
        printing_to(printed, monkeypatch)
        # The second run, on main, hears with new models, so its one hearing is stale.
        runpod = rented_gpus(
            SteppedClock(),
            shelf,
            [SHORT_TABLE_OF_FOUR],
            tmp_path,
            lambda clip: FakeListener(heard_as_said(clip), MODEL_2),
        )

        with ThreadPoolExecutor(2) as runs:
            try:
                runs.submit(try_it_paused, shelf, made, tmp_path, "try-it", signals)
                assert starts_playing(signals)
                second = runs.submit(bench_run, shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod, MODEL_2)
                waiting = printed_in(printed, "Waiting for", second)
                gpus_while_waiting = (dict(runpod.running), set(runpod.ended))
            finally:
                (signals / "go").touch()

        assert waiting == WAITING
        assert gpus_while_waiting == ({}, {"gpu-1"})
        second_ran = second.result()
        assert isinstance(second_ran, Scoreboard), second_ran
        assert json.loads((second_ran.folder / "results.json").read_text())["remake"]["test_clips_remade"] == 1

    def test_a_run_whose_kept_hearing_refuses_once_played_lets_other_runs_play_while_its_gpus_remake_it(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        others_shelf, others_made = recorded([SHORT_TABLE_OF_FOUR], tmp_path / "another", heard_as_said)
        # Its hearing lands 9 samples off, which only playing it finds.
        with_phone_moved(shelf, phone=2, samples=9)
        another = ThreadPoolExecutor(1)
        played_meanwhile: list[Scoreboard | Stopped] = []

        # While the rented GPU remakes the refused clip, another run on the same Mac plays.
        def hear(files: Mapping[str, bytes], _secrets: Mapping[str, str]) -> None:
            other_runpod = FakeRunPod([A4000], SteppedClock())
            other = another.submit(
                bench_run,
                others_shelf,
                others_made,
                [SHORT_TABLE_OF_FOUR],
                tmp_path,
                other_runpod,
                runs=tmp_path / "another's runs",
            )
            played_meanwhile.append(other.result(timeout=60))
            hear_on_this_gpu(
                files,
                [SHORT_TABLE_OF_FOUR],
                shelf,
                tmp_path / "gpu",
                lambda clip: FakeListener(heard_as_said(clip), BUILDS),
            )

        runpod = FakeRunPod([A4000], SteppedClock())
        runpod.runs_commands_as(hear)
        ran = bench_run(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod)
        another.shutdown(wait=False)

        assert [type(other) for other in played_meanwhile] == [Scoreboard]
        assert isinstance(ran, Scoreboard), ran
        results = json.loads((ran.folder / "results.json").read_text())
        assert results["remake"]["test_clips_remade"] == 1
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
    checkout: Path | None = None,
    builds: tuple[str, ...] = BUILDS,
    mains_lacking: Sequence[str] = (),
) -> Scoreboard | Stopped:
    """A Quick look on the branch "try-it" of `checkout`, by default `changed_branch`, whose Listener's models are at
    `builds`, against main's checkout, of `scenarios` in the set `made` on `shelf`, a second after the test's last run
    on `clock`, on the machine whose runs `beside_main` keeps; main's side answers lacking the measures named in
    `mains_lacking`, as main's code would before it has them."""
    asyncio.run(clock.sleep(1))
    machine = Machine(
        shelf, tmp_path / "bench machine", tmp_path / "kept runs", clock, tmp_path / "bench machine" / "turns"
    )
    main = FakeSide(
        "main",
        "main's commit",
        scenarios,
        shelf,
        tmp_path / "main's checkout",
        BUILDS,
        mains_checkout(tmp_path),
        mains_lacking,
    )
    here = PlayedHere(
        "try-it",
        "the branch's commit",
        scenarios,
        shelf,
        tmp_path / "bench machine",
        builds,
        checkout or changed_branch(tmp_path),
    )
    return quick_look(machine, scenarios, made, here, main)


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

    def test_a_quick_look_plays_mains_same_clips_until_a_full_run_keeps_mains_scores_and_no_full_run_keeps_a_quick_looks(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())

        before, _ = looked(quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod.clock))
        full_run, _ = beside_main(shelf, made, tmp_path, runpod)
        after, _ = looked(quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod.clock))

        assert before["main"]["scores"] == "played"
        # The Quick look's main side, played a moment before, isn't shown as Main's kept scores.
        assert full_run["main"]["scores"] == "played"
        assert after["main"]["scores"] == "reused"
        assert after["scenarios"] == before["scenarios"]

    def test_a_quick_look_on_a_branch_matching_mains_kept_label_says_nothing_the_bench_plays_changed(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        runpod = FakeRunPod([A4000], SteppedClock())
        # The branch changes only the script a rented GPU starts with.
        branch = checkout_in(tmp_path / "try-it's code")
        edit(branch, NEVER_LOADED)
        beside_main(shelf, made, tmp_path, runpod, branch)

        results, summary = looked(quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, runpod.clock, branch))

        assert "Nothing was played, as nothing the Bench plays changed" in summary
        assert results["nothing_the_bench_plays_changed"] is True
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

    def test_a_quick_look_where_main_doesnt_have_a_measure_yet_says_so_as_a_full_run_does(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        results, summary = looked(
            quick_look_at(
                shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, SteppedClock(), mains_lacking=("greedy_tcorc_wer",)
            )
        )

        assert "main doesn't measure greedy tcORC-WER yet; its column shows —" in summary
        assert "0.0% of words wrong against 0.0% on main" in summary
        (scenario,) = results["scenarios"]
        assert scenario["main"]["greedy_tcorc_wer"] is None
        assert results["main"]["not_measured"] == ["greedy_tcorc_wer"]
        assert summary.endswith(f"{HINT}\n")

    def test_a_quick_look_where_main_doesnt_have_the_headline_yet_counts_nothing_better_or_not(
        self, tmp_path: Path
    ) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        _, summary = looked(
            quick_look_at(shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, SteppedClock(), mains_lacking=("tcpwer",))
        )

        assert "main doesn't measure the words wrong by tcpWER yet; its column shows —" in summary
        assert "better." not in summary

    def test_a_quick_look_started_while_a_full_run_plays_doesnt_wait_for_it(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)
        signals = tmp_path / "signals"
        signals.mkdir()

        with ThreadPoolExecutor(2) as runs:
            try:
                runs.submit(try_it_paused, shelf, made, tmp_path, "try-it", signals)
                assert starts_playing(signals)
                ran = runs.submit(quick_look_at, shelf, made, [SHORT_TABLE_OF_FOUR], tmp_path, SteppedClock())
                # Were it waiting for the full run, it would never end while that run is held.
                looked_while_playing = ran.result(timeout=60)
            finally:
                (signals / "go").touch()

        assert isinstance(looked_while_playing, Scoreboard), looked_while_playing

    def test_scripts_bench_refuses_a_quick_look_naming_a_kind_of_card(self) -> None:
        ran = scripts_bench("--quick-look", "--card", "NVIDIA L4")

        assert ran.returncode == 1
        assert "A Quick look plays without --card" in ran.stderr


def scripts_bench(*arguments: str) -> "subprocess.CompletedProcess[str]":
    """The Bench's command, as scripts/bench runs it, with none of its settings, so it could reach nothing."""
    bench = Path(sys.executable).parent / "bench"
    settings = ("TIGRIS_", "RUNPOD_", "HUGGINGFACE_", "MAC_BENCH_")
    without_settings = {name: value for name, value in os.environ.items() if not name.startswith(settings)}
    return subprocess.run([bench, *arguments], capture_output=True, text=True, env=without_settings)


class TestWhichRunToUse:
    def test_scripts_bench_help_says_which_run_to_use_and_how_to_start_it(self) -> None:
        ran = scripts_bench("--help")

        assert ran.returncode == 0
        helped = " ".join(ran.stdout.split())
        # Every part of the rule (spec #125, stories 38 to 41), in the words the help text holds it in.
        for part in [
            "While trying ideas that could move a score, take a Quick look after each try",
            "a hint, in about a minute",
            "Once, after the last change and before opening the pull request, run a full Bench run",
            "Never use a full run as the trial-and-error loop",
            "about 7 minutes",
            "most of the shared Mac's memory",
            "Never offer a Quick look as a result",
            "Start a full run as a background command and wait to be notified when it ends",
            "the summary prints at the end and is kept in the folder it names",
            "A Quick look fits the foreground",
            "within the owner's Rental limit and Day limit (ADR 45), so start it without asking the owner first",
            "Don't edit code while your own full run plays",
        ]:
            assert part in helped, part


def committed(checkout: Path, commit: str, shelf: FakeHomeShelf, tmp_path: Path) -> Commit:
    """The commit named `commit`, its code in `checkout`, whose side plays the Typical table of four from the Recorded
    hearings on `shelf` as they are when its `bench-side` is handed it, which the Listener's fake of `BUILDS` would
    make."""
    return Commit(
        checkout,
        SideHere("this checkout", commit, [SHORT_TABLE_OF_FOUR], shelf, tmp_path / f"{commit}'s copies", BUILDS),
    )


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
        committed(changed_branch(tmp_path), "the branch's commit", shelf, tmp_path),
        ("main", "try-it"),
        committed(mains_checkout(tmp_path), "main's latest commit", shelf, tmp_path),
        tmp_path / "checkouts",
    )
    return started(shelf, made, tmp_path, runpod, mac)


def on_main(shelf: FakeHomeShelf, tmp_path: Path) -> FakeSurroundings:
    """Where the Bench command starts on main, in main's checkout, which plays from the Recorded hearings on `shelf`."""
    return FakeSurroundings(
        "main",
        committed(mains_checkout(tmp_path), "main's commit here", shelf, tmp_path),
        ("main", "try-it"),
        None,
        tmp_path / "checkouts",
    )


class TestStartingABenchRun:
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

    def test_on_main_its_own_checkout_is_played_as_main_alone(self, tmp_path: Path) -> None:
        shelf, made = recorded([SHORT_TABLE_OF_FOUR], tmp_path, heard_as_said)

        ran = started(shelf, made, tmp_path, FakeRunPod([A4000], SteppedClock()), on_main(shelf, tmp_path))

        assert isinstance(ran, Scoreboard), ran
        results = json.loads((ran.folder / "results.json").read_text())
        assert results["branch"] == "main"
        assert results["played_with"]["commit"] == "main's commit here"
        assert results["main"] is None
        assert ran.summary.startswith("# The Bench on main, ")

    def test_a_quick_look_on_main_is_refused(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")

        looked = start_a_quick_look(
            on_the_machine(shelf, tmp_path, SteppedClock()), [SHORT_TABLE_OF_FOUR], made, on_main(shelf, tmp_path)
        )

        assert looked == Stopped("A Quick look compares a branch's change with main: run it on a branch.")

    def test_a_remake_quoted_outside_the_owners_limits_is_put_to_the_owner_and_rents_nothing_on_their_no(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = remake_test_clip_set([SHORT_TABLE_OF_FOUR], table_of(), shelf, tmp_path / "remaking machine")
        clock = SteppedClock()
        runpod = rented_gpus(
            clock, shelf, [SHORT_TABLE_OF_FOUR], tmp_path, lambda clip: FakeListener(heard_as_said(clip), BUILDS)
        )
        # A session has run 3 hours 20 minutes today on a $3 Card: $10 charged, so any remake would pass the Day limit.
        session = asyncio.run(runpod.rent(H100))
        asyncio.run(clock.sleep(200 * 60))
        charged = asyncio.run(runpod.charged_today())
        mac = on_main(shelf, tmp_path)

        ran = started(shelf, made, tmp_path, runpod, mac)

        assert isinstance(ran, Stopped)
        assert "$10 Day limit" in ran.reason
        (question,) = mac.asked
        assert "$10 Day limit" in question
        # Nothing more was rented: only the session runs on.
        assert asyncio.run(runpod.charged_today()) == charged
        assert list(runpod.running) == [session]
