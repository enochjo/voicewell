"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf,
RunPod and the clock faked, and the Listener's fake hearing a script the test writes on the GPUs the Bench rents
(ADR 150). It tests what spec #433 lists; the Bench's scores themselves are judged, never tested."""

import asyncio
import contextlib
import itertools
import json
import os
import signal
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import pytest

# The Bench's interface offers its commands with their outside systems handed in (see `voicewell.bench`): a run on the
# Mac, of the code of the checkout it is run in, and the GPU end of every job it sends a rented GPU, so these tests
# enter where its commands do.
from voicewell.bench import (
    NOISY_ROOM,
    QUICK_LOOK,
    TALKING_OVER_EACH_OTHER,
    TYPICAL_TABLE,
    Checkout,
    FakeHomeShelf,
    FullRun,
    GpuRenting,
    HearingsRemade,
    HearingsShelf,
    KeptHearing,
    Mac,
    Recipe,
    Report,
    SourcePerson,
    Stopped,
    TestClip as Clip,
    ToPlay,
    ToRemake,
    Turn,
    Word,
    compose,
    keep_test_clip_set,
    on_a_rented_gpu,
    open_test_clip_set,
    remake_hearings,
    start_a_bench_run,
)
from voicewell.clock.fake import SteppedClock
from voicewell.hearing import Listener
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.renting import SESSION, BenchJob, Card
from voicewell.renting.runpod.fake import FakeRunPod, NeverEnds

# The Cards RunPod offers: the one it offers unless a test says otherwise, 1 cent a minute; a dearer one within the
# Bench's Price limit; one a cent an hour above it; and one a session's GPU runs on.
A4000 = Card("NVIDIA RTX A4000", Decimal("0.60"))
L4 = Card("NVIDIA L4", Decimal("0.80"))
OVER_THE_LIMIT = Card("NVIDIA H100 PCIe", Decimal("1.01"))
H100 = Card("NVIDIA H100 80GB HBM3", Decimal("3.00"))

# The models' builds the Listener's fake is at unless a test stands in for others, and a new speech model build, as a
# branch might try, and a newer one, as another might.
BUILDS = ("speech model 1", "diarizer 1")
MODEL_2 = ("speech model 2", "diarizer 1")
MODEL_3 = ("speech model 3", "diarizer 1")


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
                f"person-{number}", f"meeting-{number // 2}", turns, ((37.0, 38.5),), partial(stretch_of, speech)
            )
        )
    return people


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
        speech = np.random.default_rng(number).normal(0, 0.1, 16_000 * 30).astype(np.float32)
        start = 6.0 * number
        turn = Turn(
            start,
            start + 5.0,
            tuple(
                Word(word, start + offset, start + offset + WORD_SECONDS)
                for word, offset in zip(words.split(), (1.0, 1.5, 2.0, 2.5, 4.0), strict=True)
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
# Talking over each other: the table of four again, under that Scenario's name.
TALKING = replace(TABLE_OF_FOUR, scenario=TALKING_OVER_EACH_OTHER.scenario, seed=TALKING_OVER_EACH_OTHER.seed)
# The table of four in 5-second clips of four of the twenty people above, quick to compose and hear, for tests of what
# is played, kept and rented rather than what is heard.
TINY = replace(
    TABLE_OF_FOUR,
    clip_seconds=5.0,
    reverberation_seconds=(0.3, 0.4),
    source_meetings=tuple(f"meeting-{number}" for number in range(10)),
)


def set_made(scenarios: Sequence[Recipe], people: list[SourcePerson], tmp_path: Path) -> tuple[FakeHomeShelf, str]:
    """A new Home shelf, and the fingerprint of the Test clip set of `scenarios` made there from `people`."""
    shelf = FakeHomeShelf(SteppedClock())
    return shelf, keep_test_clip_set(scenarios, partial(compose, sources=people), shelf, tmp_path / "remaking machine")


def git(checkout: Path, *arguments: str) -> str:
    """What git prints, run in `checkout` with `arguments`, as a person committing there would run it."""
    identity = ["-c", "user.name=Tester", "-c", "user.email=tester@example.com", "-c", "commit.gpgsign=false"]
    return subprocess.run(
        ["git", *identity, *arguments], cwd=checkout, capture_output=True, text=True, check=True
    ).stdout.strip()


def a_checkout(tmp_path: Path, builds: tuple[str, ...] = BUILDS) -> Checkout:
    """The checkout on the branch "try-it" in the test's folder, made the first time it is asked for: a small Python
    project committed there; its Listener's models at `builds`."""
    folder = tmp_path / "checkout"
    if not folder.exists():
        (folder / "src").mkdir(parents=True)
        for name in ("pyproject.toml", "uv.lock", "src/code.py"):
            (folder / name).write_text(f"# {name}\n")
        git(folder, "init", "--quiet", "--initial-branch", "try-it")
        git(folder, "add", ".")
        git(folder, "commit", "--quiet", "--message", "The code a Bench run plays")
    return Checkout(folder, builds)


def a_bench_folder(tmp_path: Path) -> Path:
    """A Mac's Bench folder of its own for one command: the stepped clock names every run alike, so each gets one."""
    every_run = tmp_path / "bench"
    return every_run / str(len(list(every_run.glob("*"))) if every_run.exists() else 0)


def bench_run(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    builds: tuple[str, ...] = BUILDS,
    quick_look: bool = False,
) -> Report | Stopped:
    """What a Bench run ends in, a full run or a `quick_look`, in the checkout whose Listener's models are
    at `builds`, of `scenarios` in the set `made` on `shelf`, on a Mac of its own. It is handed no RunPod."""
    mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", SteppedClock())
    return start_a_bench_run(
        mac, ToPlay(scenarios, made, QUICK_LOOK if quick_look else FullRun()), a_checkout(tmp_path, builds)
    )


def results_of(ran: Report | Stopped) -> tuple[dict[str, Any], str]:
    """The results file and the summary of the Bench run that `ran`, which ended in a Report."""
    assert isinstance(ran, Report), ran
    return json.loads((ran.folder / "results.json").read_text()), ran.summary


def hearings_remade(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
    builds: tuple[str, ...] = BUILDS,
    bench: Path | None = None,
) -> HearingsRemade | Stopped:
    """What `scripts/bench remake-hearings` ends in, run in the checkout whose Listener's models are at `builds`, for
    `scenarios` in the set `made` on `shelf`, on the Mac whose Bench folder is `bench`, by default one of its own:
    missing Recorded hearings remade on GPUs rented from `runpod`, on its clock."""
    mac = Mac(shelf, bench or a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
    return remake_hearings(mac, ToRemake(scenarios, made, GpuRenting(runpod, {})), a_checkout(tmp_path, builds))


def heard_as_said(clip: Clip) -> list[Said]:
    """A script in which every Phone of `clip` hears every word of its Answer key, from whoever said it, when they said
    it, every word as loud as the next on every Phone."""
    return [
        Said(line.speaker, word.start_s, word.text, heard_by=dict.fromkeys(clip.phones, 0.1))
        for line in clip.answer_key
        for word in line.words
    ]


def hearing(script: Callable[[Clip], list[Said]], builds: tuple[str, ...] = BUILDS) -> Callable[[Clip], Listener]:
    """The Listener's fake of `builds`, hearing each Test clip as `script` has it."""
    return lambda clip: FakeListener(script(clip), builds)


hears_every_word = hearing(heard_as_said)
model_2_hears_every_word = hearing(heard_as_said, MODEL_2)


def rented_gpus(
    shelf: FakeHomeShelf,
    scenarios: Sequence[Recipe],
    hears: Callable[[Clip], Listener],
    cards: Sequence[Card] = (A4000,),
) -> FakeRunPod:
    """RunPod offering `cards`, on a clock of its own, whose GPUs remake the Recorded hearings asked for, keeping them
    on `shelf`, each Test clip of `scenarios` heard by `hears`."""
    runpod = FakeRunPod(list(cards), SteppedClock())
    runpod.runs_commands_as(on_a_rented_gpu(scenarios, shelf, hears))
    return runpod


def played(
    scenarios: Sequence[Recipe], tmp_path: Path, script: Callable[[Clip], list[Said]]
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a full run of `scenarios`, made from the table of four, each Test clip
    played from a Recorded hearing remade on a rented GPU by the Listener's fake hearing it as `script` has it."""
    shelf, made = set_made(scenarios, table_of(), tmp_path)
    remade = hearings_remade(shelf, made, scenarios, tmp_path, rented_gpus(shelf, scenarios, hearing(script)))
    assert isinstance(remade, HearingsRemade), remade
    return results_of(bench_run(shelf, made, scenarios, tmp_path))


# The Recorded hearings kept on the Home shelf are the state the Bench leaves its fake shelf in, which a test may check
# (CODING_STANDARDS.md, Tests), through the Hearings shelf, as the Bench sees them.
def hearings_of(
    shelf: FakeHomeShelf, made: str, scenarios: Sequence[Recipe], tmp_path: Path, builds: tuple[str, ...] = BUILDS
) -> list[KeptHearing]:
    """Every Recorded hearing kept on `shelf` of the Test clips of `scenarios` in the set `made`, as heard by a
    Listener with models at `builds`."""
    opened = open_test_clip_set(scenarios, made, shelf, tmp_path / "remaking machine")
    assert not isinstance(opened, Stopped), opened
    hearings = HearingsShelf(shelf)
    return [kept for clip in opened.test_clips() for kept in hearings.kept_of(hearings.way_needed(clip, builds))]


class TestABenchRun:
    def test_a_quick_look_plays_the_first_3_clips_and_a_full_run_the_first_10_of_each_scenario_each_keeping_a_results_file(
        self, tmp_path: Path
    ) -> None:
        typical = replace(TINY, clips=11)
        noisy = replace(TINY, scenario=NOISY_ROOM.scenario, seed=NOISY_ROOM.seed, clips=4)
        shelf, made = set_made([typical, noisy], source_meetings(), tmp_path)
        remade = hearings_remade(
            shelf, made, [typical, noisy], tmp_path, rented_gpus(shelf, [typical, noisy], hears_every_word)
        )
        # The checkout has a change not yet committed.
        checkout = a_checkout(tmp_path)
        (checkout.folder / "src" / "code.py").write_text("# a change not yet committed\n")

        looked = bench_run(shelf, made, [typical, noisy], tmp_path, quick_look=True)
        full = bench_run(shelf, made, [typical, noisy], tmp_path)

        assert isinstance(remade, HearingsRemade), remade
        (quick_results, quick_summary), (full_results, full_summary) = results_of(looked), results_of(full)
        played_by = [
            [[clip["name"] for clip in scenario["test_clips"]] for scenario in results["scenarios"]]
            for results in (quick_results, full_results)
        ]
        assert played_by == [
            [[f"typical-table-{n}" for n in range(1, 4)], [f"noisy-room-{n}" for n in range(1, 4)]],
            [[f"typical-table-{n}" for n in range(1, 11)], [f"noisy-room-{n}" for n in range(1, 5)]],
        ]
        # The stepped clock starts at midnight on 1 January 2026, and moves only when something waits on it, which a
        # run that never rents doesn't.
        for results, clips in ((quick_results, "Quick look"), (full_results, "full run")):
            assert {key: results[key] for key in ("started_at", "took_seconds", "branch", "commit")} == {
                "started_at": "2026-01-01T00:00:00+00:00",
                "took_seconds": 0.0,
                "branch": "try-it",
                "commit": git(checkout.folder, "rev-parse", "HEAD"),
            }
            assert (results["uncommitted_changes"], results["clips"], results["test_clip_set"]) == (True, clips, made)
            assert {"tcpwer", "final_typical_s", "erasure", "dollars_an_hour_for_a_room"} <= set(results["measures"])
            assert all("tcpwer" in clip for scenario in results["scenarios"] for clip in scenario["test_clips"])
        assert isinstance(full, Report)
        assert full.folder.name == "2026-01-01-000000-try-it"
        assert quick_summary.startswith("# Quick look on try-it, 1 January 2026 at 00:00 UTC\n")
        assert full_summary.startswith("# The Bench on try-it, 1 January 2026 at 00:00 UTC\n")
        assert full_summary.endswith("The run took 0 min 0 s.\n")

    def test_a_scenarios_headline_is_all_its_wrong_words_over_all_its_words_said_not_the_mean_of_its_clips(
        self, tmp_path: Path
    ) -> None:
        # Two Test clips of differing lengths: the first draws four people, 20 words, all heard; the second three, 15
        # words, none heard. 15 wrong of 35 said is 42.9%, where the mean of the clips' 0% and 100% would be 50%.
        typical = replace(TABLE_OF_FOUR, clips=2, people=(2, 4))

        def heard(clip: Clip) -> list[Said]:
            return [] if clip.name == "typical-table-2" else heard_as_said(clip)

        results, summary = played([typical], tmp_path, heard)

        (scenario,) = results["scenarios"]
        assert [(clip["words_said"], clip["tcpwer"]) for clip in scenario["test_clips"]] == [(20, 0.0), (15, 1.0)]
        assert scenario["tcpwer"] == pytest.approx(15 / 35)
        assert "- Typical table: 42.9% of words wrong." in summary

    def test_each_limit_is_marked_passed_or_broken_scenario_by_scenario_with_no_verdict_across_them(
        self, tmp_path: Path
    ) -> None:
        # Bob's last word, "juniper", lies in the last second of the window heard at 14 s, so his Live line shows it
        # as a word that may still change. Bob says "plum" over its second half too, as loud, running past 14 s, so
        # only the window heard at 16 s hears it, and there it hears "plum": "juniper" is shown, then lost, one word
        # erased. The Typical table hears every word, so its Saved lines end with twenty final words: 1 / 20 = 0.05,
        # under ADR 100's 0.2. Talking over each other hears only the last word of each turn: four final words,
        # 1 / 4 = 0.25, past it.
        def juniper_lost_to_plum(clip: Clip) -> list[Said]:
            heard = heard_as_said(clip)
            if clip.scenario != TYPICAL_TABLE.scenario:
                last = {line.words[-1].text for line in clip.answer_key}
                heard = [said for said in heard if said.words in last]
            (juniper,) = [said for said in heard if said.words == "juniper"]
            return [*heard, replace(juniper, at=juniper.at + WORD_SECONDS / 2, words="plum")]

        results, summary = played([TABLE_OF_FOUR, TALKING], tmp_path, juniper_lost_to_plum)

        typical, talking_over = results["scenarios"]
        assert (typical["erasure"], talking_over["erasure"]) == (pytest.approx(0.05), pytest.approx(0.25))
        assert (typical["limits"]["erasure"], talking_over["limits"]["erasure"]) == ("passed", "broken")
        assert (
            "- Typical table: Phones took back 0.05 shown words for each final word; ADR 100 allows under 0.20: "
            "passed." in summary
        )
        assert (
            "- Talking over each other: Phones took back 0.25 shown words for each final word; ADR 100 allows "
            "under 0.20: broken." in summary
        )
        # Every mark is one Scenario's: nothing is marked across them.
        marked = [line for line in summary.splitlines() if "passed" in line or "broken" in line]
        assert all(line.startswith(("- Typical table: ", "- Talking over each other: ")) for line in marked)


class TestRemakingHearings:
    def test_a_run_with_a_clip_lacking_a_recorded_hearing_stops_before_playing_and_names_the_clips_and_the_remake_command(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [two_clips], tmp_path, rented_gpus(shelf, [two_clips], hears_every_word))
        shelf.fetched.clear()

        # The branch's new model build has no Recorded hearing yet, for a full run or a Quick look.
        full = bench_run(shelf, made, [two_clips], tmp_path, MODEL_2)
        looked = bench_run(shelf, made, [two_clips], tmp_path, MODEL_2, quick_look=True)

        for ran in (full, looked):
            assert ran == Stopped(
                "No Test clip was played: typical-table-1 and typical-table-2 have no Recorded hearing heard as this "
                "code hears. Run scripts/bench remake-hearings to remake them on a rented GPU, then run the Bench "
                "again."
            )
        assert not [name for name in shelf.fetched if name.startswith("recorded-hearings/")]
        assert list(tmp_path.rglob("results.json")) == []

    def test_remake_hearings_asks_only_for_the_missing_hearings_of_clips_1_to_10_of_each_scenario(
        self, tmp_path: Path
    ) -> None:
        twelve_clips = replace(TINY, clips=12)
        shelf, made = set_made([twelve_clips], source_meetings(), tmp_path)
        heard: list[str] = []

        def listener_for(clip: Clip) -> Listener:
            heard.append(clip.name)
            return hears_every_word(clip)

        runpod = rented_gpus(shelf, [twelve_clips], listener_for)

        first = hearings_remade(shelf, made, [twelve_clips], tmp_path, runpod)
        rented_by_the_first = dict(runpod.ended)
        again = hearings_remade(shelf, made, [twelve_clips], tmp_path, runpod)

        # Clips 11 and 12 are never asked for; once 1 to 10 are kept, nothing is missing and nothing is rented.
        assert sorted(heard) == sorted(f"typical-table-{number}" for number in range(1, 11))
        assert isinstance(first, HearingsRemade), first
        assert first.said.startswith("Remade the Recorded hearings of 10 of 10 Test clips missing. Rented one ")
        assert isinstance(again, HearingsRemade), again
        assert again.said == (
            "Every Test clip a full Bench run plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n"
        )
        assert runpod.ended == rented_by_the_first
        assert len(hearings_of(shelf, made, [twelve_clips], tmp_path)) == 10

    def test_a_clip_with_a_hearing_from_one_kind_of_card_replays_and_no_second_cards_hearing_is_asked_for(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [TINY], tmp_path, rented_gpus(shelf, [TINY], hears_every_word))
        kept = hearings_of(shelf, made, [TINY], tmp_path)
        # RunPod now offers only another kind of Card than the one the hearing was made on.
        runpod = rented_gpus(shelf, [TINY], hears_every_word, (L4,))

        remade = hearings_remade(shelf, made, [TINY], tmp_path, runpod)
        # Were the clip heard again on the other Card, as a GPU on it would keep it, it isn't kept beside the first.
        (first,) = kept
        HearingsShelf(shelf).keep(first.read(), replace(first.heard_on(), card=L4))
        results, _ = results_of(bench_run(shelf, made, [TINY], tmp_path))

        assert isinstance(remade, HearingsRemade), remade
        assert runpod.ended == {}
        assert hearings_of(shelf, made, [TINY], tmp_path) == kept
        (clip,) = results["scenarios"][0]["test_clips"]
        assert clip["card"] == "NVIDIA RTX A4000"


@contextlib.contextmanager
def ctrl_c_at_the_keyboard() -> Iterator[None]:
    """While it lasts, Ctrl-C stops what runs as it does at the keyboard, by raising KeyboardInterrupt."""
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, before)


class TestRemaking:
    def test_a_remake_rents_one_gpu_on_the_cheapest_card_at_1_dollar_an_hour_or_less_and_nothing_when_none_is_free(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        offered = [OVER_THE_LIMIT, L4, A4000]
        # No Card at $1 an hour or less has a GPU free; then only the A4000 has none.
        none_free = rented_gpus(shelf, [two_clips], hears_every_word, offered)
        none_free.has_free(L4, 0)
        none_free.has_free(A4000, 0)
        refused = hearings_remade(shelf, made, [two_clips], tmp_path, none_free)
        runpod = rented_gpus(shelf, [two_clips], hears_every_word, offered)
        runpod.has_free(A4000, 0)
        remade = hearings_remade(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(refused, Stopped)
        assert "No GPU at $1.00 an hour or less is free on RunPod right now, so nothing was rented." in refused.reason
        assert (none_free.running, none_free.ended) == ({}, {})
        # One GPU hears both clips, on the cheapest Card free, never the one over $1 an hour, a minute at $0.80 an hour.
        assert isinstance(remade, HearingsRemade), remade
        assert remade.said.startswith(
            "Remade the Recorded hearings of 2 of 2 Test clips missing. Rented one NVIDIA L4, at $0.80 an hour, for "
            "1 min 0 s: about $0.01 by price × time.\n"
        )
        assert (list(runpod.ended.values()), runpod.running) == ([L4], {})
        assert len(hearings_of(shelf, made, [two_clips], tmp_path)) == 2

    def test_a_remakes_gpu_is_started_to_stop_itself_after_an_hour_and_the_mac_ends_it_at_an_hour_keeping_what_it_heard(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)

        # The GPU hears the first clip and never finishes the second. RunPod takes a minute to answer the rental,
        # billing from the ask.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-2":
                raise NeverEnds
            return model_2_hears_every_word(clip)

        runpod = rented_gpus(shelf, [two_clips], listener_for)
        runpod.answers_rentals_after(60)
        cut_off = hearings_remade(shelf, made, [two_clips], tmp_path, runpod, MODEL_2)
        healthy = rented_gpus(shelf, [two_clips], model_2_hears_every_word)
        again = hearings_remade(shelf, made, [two_clips], tmp_path, healthy, MODEL_2)

        # The GPU was set to stop itself from its own side an hour after its command started, a minute after the ask,
        # whatever happens to the Mac.
        assert runpod.stops_itself_at == {"gpu-1": datetime(2026, 1, 1, 1, 1, tzinfo=UTC)}
        # The Mac ends it an hour after asking for it, keeping its Runpod log and the clip it finished, and names the
        # other, which the next remake rents for alone.
        assert runpod.running == {}
        assert isinstance(cut_off, HearingsRemade), cut_off
        assert cut_off.said.startswith(
            "Remade the Recorded hearings of 1 of 2 Test clips missing. Rented one NVIDIA RTX A4000, at $0.60 an "
            "hour, for 60 min 0 s: about $0.60 by price × time.\n- typical-table-2 wasn't reached before the GPU's "
            "hour ran out; run scripts/bench remake-hearings again to carry on.\n"
        )
        assert asyncio.run(runpod.spent("gpu-1")) == Decimal("0.60")
        assert (cut_off.logs / "gpu.runpod.log").exists()
        assert isinstance(again, HearingsRemade), again
        assert again.said.startswith("Remade the Recorded hearings of 1 of 1 Test clips missing.")
        assert len(hearings_of(shelf, made, [two_clips], tmp_path, MODEL_2)) == 2

    def test_a_remake_that_fails_partway_ends_its_gpu_keeping_its_logs_and_finished_clips_and_the_next_remakes_only_the_rest(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)

        # The GPU hears the first clip and fails on the second, after a minute at $0.60 an hour.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-2":
                raise RuntimeError("the GPU ran out of memory")
            return model_2_hears_every_word(clip)

        runpod = rented_gpus(shelf, [two_clips], listener_for)
        outcome = hearings_remade(shelf, made, [two_clips], tmp_path, runpod, MODEL_2)
        (kept,) = hearings_of(shelf, made, [two_clips], tmp_path, MODEL_2)
        healthy = rented_gpus(shelf, [two_clips], model_2_hears_every_word)
        again = hearings_remade(shelf, made, [two_clips], tmp_path, healthy, MODEL_2)

        assert isinstance(outcome, Stopped)
        assert "the GPU ran out of memory" in outcome.reason
        assert "Rented one NVIDIA RTX A4000, at $0.60 an hour, for 1 min 0 s: about $0.01 by price × time." in (
            outcome.reason
        )
        assert runpod.running == {}
        (logs,) = {file.parent for file in tmp_path.rglob("gpu.log") if "ran out of memory" in file.read_text()}
        assert (logs / "gpu.runpod.log").exists()
        assert f"Its logs are kept in {logs}." in outcome.reason
        assert kept.heard_on().card.name == "NVIDIA RTX A4000"
        assert isinstance(again, HearingsRemade), again
        assert again.said.startswith("Remade the Recorded hearings of 1 of 1 Test clips missing.")
        assert len(hearings_of(shelf, made, [two_clips], tmp_path, MODEL_2)) == 2

    def test_a_remake_stopped_by_ctrl_c_ends_its_gpu_keeping_its_runpod_log_and_finished_clips_and_the_next_remakes_only_the_rest(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)

        # Once the GPU has heard the first clip, the owner presses Ctrl-C, and its work never ends on its own.
        def listener_for(clip: Clip) -> Listener:
            if clip.name == "typical-table-2":
                os.kill(os.getpid(), signal.SIGINT)
                # Ctrl-C lands on the Mac before it would stop waiting for the GPU's work.
                time.sleep(1)
                raise NeverEnds
            return model_2_hears_every_word(clip)

        runpod = rented_gpus(shelf, [two_clips], listener_for)
        with ctrl_c_at_the_keyboard(), pytest.raises(KeyboardInterrupt):
            hearings_remade(shelf, made, [two_clips], tmp_path, runpod, MODEL_2)
        (kept,) = hearings_of(shelf, made, [two_clips], tmp_path, MODEL_2)
        healthy = rented_gpus(shelf, [two_clips], model_2_hears_every_word)
        again = hearings_remade(shelf, made, [two_clips], tmp_path, healthy, MODEL_2)

        assert (runpod.running, list(runpod.ended)) == ({}, ["gpu-1"])
        assert len(list(tmp_path.rglob("gpu.runpod.log"))) == 2
        assert "The remake was stopped. Rented one NVIDIA RTX A4000, at $0.60 an hour, for " in caplog.text
        assert kept.heard_on().card.name == "NVIDIA RTX A4000"
        assert isinstance(again, HearingsRemade), again
        assert again.said.startswith("Remade the Recorded hearings of 1 of 1 Test clips missing.")

    def test_a_remake_cut_short_while_its_gpu_is_rented_or_run_still_ends_it_and_says_what_it_rented(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        # The owner presses Ctrl-C while RunPod is renting the GPU, before it answers with the GPU's name.
        interrupted = rented_gpus(shelf, [TINY], hears_every_word)
        interrupted.rents_while(lambda: os.kill(os.getpid(), signal.SIGINT))
        with ctrl_c_at_the_keyboard(), pytest.raises(KeyboardInterrupt):
            hearings_remade(shelf, made, [TINY], tmp_path, interrupted)
        # RunPod can't be reached to run the GPU's work.
        unreachable = rented_gpus(shelf, [TINY], hears_every_word)
        unreachable.cant_run_on("gpu-1")
        failed = hearings_remade(shelf, made, [TINY], tmp_path, unreachable)

        for runpod in (interrupted, unreachable):
            assert (list(runpod.ended), runpod.running) == (["gpu-1"], {})
        assert "The GPU rented as the remake stopped was ended" in caplog.text
        assert isinstance(failed, Stopped)
        assert "RunPod couldn't be reached to run a command on gpu-1" in failed.reason
        assert "Rented one NVIDIA RTX A4000, at $0.60 an hour, for 0 min 0 s: about $0.00 by price × time." in (
            failed.reason
        )

    def test_two_remakes_started_together_on_one_mac_rent_one_gpu(self, tmp_path: Path) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        one_mac = tmp_path / "one mac"
        second: list[HearingsRemade | Stopped] = []

        # The second is started on the same Mac while the first's GPU is being rented, before RunPod lists it.
        def second_starts() -> None:
            if not second:
                second.append(Stopped("not yet ended"))
                with ThreadPoolExecutor(1) as other:
                    ran = other.submit(hearings_remade, shelf, made, [TINY], tmp_path, runpod, bench=one_mac)
                    second[0] = ran.result()

        runpod.rents_while(second_starts)
        first = hearings_remade(shelf, made, [TINY], tmp_path, runpod, bench=one_mac)

        assert isinstance(first, HearingsRemade), first
        (refused,) = second
        assert isinstance(refused, Stopped)
        assert "Another remake's GPU is still running, and only one is rented at a time, so nothing was rented." in (
            refused.reason
        )
        assert (list(runpod.ended), runpod.running) == (["gpu-1"], {})

    def test_only_one_remake_rents_at_a_time_and_the_next_ends_any_bench_gpu_left_past_its_hour_leaving_sessions_alone(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = FakeRunPod([A4000], SteppedClock())
        # An earlier version's remake was killed outright while its GPU worked, and a session is live.
        killed = asyncio.run(runpod.rent(A4000, BenchJob("killed")))
        session = asyncio.run(runpod.rent(H100, SESSION))
        commands = itertools.count()
        later: list[HearingsRemade | Stopped] = []

        # While the first remake's GPU hears its clip, a second, for a newer model build, is started on another Mac;
        # then, the first's Mac asleep past its hour, a third.
        def hear(sent: Mapping[str, bytes], secrets: Mapping[str, str]) -> str | None:
            builds = MODEL_2 if next(commands) == 0 else MODEL_3
            if builds == MODEL_2:
                later.append(hearings_remade(shelf, made, [TINY], tmp_path / "2", runpod, MODEL_3))
                asyncio.run(runpod.clock.sleep(2 * 60 * 60))
                later.append(hearings_remade(shelf, made, [TINY], tmp_path / "3", runpod, MODEL_3))
            return on_a_rented_gpu([TINY], shelf, hearing(lambda _clip: [], builds))(sent, secrets)

        runpod.runs_commands_as(hear)
        first = hearings_remade(shelf, made, [TINY], tmp_path, runpod, MODEL_2)

        assert isinstance(first, HearingsRemade), first
        assert (first.logs / f"left-over-{killed}.runpod.log").exists()
        second, third = later
        assert isinstance(second, Stopped)
        assert "Another remake's GPU is still running, and only one is rented at a time, so nothing was rented." in (
            second.reason
        )
        assert isinstance(third, HearingsRemade), third
        # The third ended the first's GPU, left past its hour, keeping its Runpod log, and rented its own.
        assert len(list(third.logs.glob("left-over-*.runpod.log"))) == 1
        assert list(runpod.running) == [session]
