"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf,
RunPod and the clock faked, and the Listener's fake hearing a script the test writes on the GPUs the Bench rents
(ADR 150). It tests what spec #433 lists; the Bench's scores themselves are judged, never tested."""

import asyncio
import io
import json
import tarfile
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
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
from voicewell.renting import Card
from voicewell.renting.runpod.fake import FakeRunPod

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
) -> HearingsRemade | Stopped:
    """What `scripts/bench remake-hearings` ends in, run in the checkout whose Listener's models are at `builds`, for
    `scenarios` in the set `made` on `shelf`, on a Mac of its own: missing Recorded hearings remade on a GPU rented
    from `runpod`, on its clock, which then boots and does its job, the remake having returned."""
    remade = remake_started(shelf, made, scenarios, tmp_path, runpod, builds)
    runpod.boot()
    return remade


def remake_started(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
    builds: tuple[str, ...] = BUILDS,
) -> HearingsRemade | Stopped:
    """What `scripts/bench remake-hearings` ends in, as `hearings_remade` says, before any GPU it rented has booted."""
    mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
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
    """RunPod offering `cards`, on a clock of its own, whose GPUs, once booted, remake the Recorded hearings asked for,
    keeping them on `shelf`, each Test clip of `scenarios` heard by `hears`."""
    runpod = FakeRunPod(list(cards), SteppedClock())
    runpod.boots_as(on_a_rented_gpu(scenarios, shelf, hears))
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
    return [
        kept
        for clips in opened.by_scenario().values()
        for clip in clips
        for kept in hearings.kept_of(hearings.way_needed(clip, builds))
    ]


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
            # The wrong-Phone Measure was removed once ADR 120's tuning was finished.
            assert "wrong_phone" not in json.dumps(results)
        assert "a Phone other than the one that heard" not in quick_summary + full_summary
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

    @pytest.mark.parametrize(("first_quick", "second_quick"), [(True, False), (False, True), (True, True)])
    def test_a_second_bench_run_on_one_mac_waits_for_the_first_and_says_so_whether_a_quick_look_or_a_full_run(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], first_quick: bool, second_quick: bool
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [TINY], tmp_path, rented_gpus(shelf, [TINY], hears_every_word))
        playing, go = threading.Event(), threading.Event()

        # The first run's replay is held on its first Recorded hearing, so it is still playing when the second starts.
        class HeldFirst:
            def get(self, name: str) -> bytes:
                if name.startswith("recorded-hearings/") and not go.is_set():
                    playing.set()
                    assert go.wait(60), "the first run was never let go on"
                return shelf.get(name)

            put, names, kept_at, address = shelf.put, shelf.names, shelf.kept_at, shelf.address
            size_in_bytes = shelf.size_in_bytes

        held = HeldFirst()
        one_mac = tmp_path / "one mac"
        later = SteppedClock()
        asyncio.run(later.sleep(60))
        ended: list[str] = []

        def run(name: str, on: Any, clock: SteppedClock, quick: bool) -> Report | Stopped:
            mac = Mac(on, one_mac, tmp_path / f"{name} copies", clock)
            ran = start_a_bench_run(mac, ToPlay([TINY], made, QUICK_LOOK if quick else FullRun()), a_checkout(tmp_path))
            ended.append(name)
            return ran

        with ThreadPoolExecutor(2) as runs:
            first = runs.submit(run, "first", held, SteppedClock(), first_quick)
            assert playing.wait(60)
            second = runs.submit(run, "second", shelf, later, second_quick)
            said = ""
            for _ in range(100):
                said += capsys.readouterr().out
                if "Waiting" in said or second.done():
                    break
                time.sleep(0.1)
            go.set()
            results_of(first.result()), results_of(second.result())

        assert (
            said
            == "Waiting for try-it's run, started 1 January 2026 at 00:00 UTC, to end; this run then plays by itself.\n"
        )
        assert ended == ["first", "second"]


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

    def test_remake_hearings_asks_only_for_the_missing_hearings_of_clips_1_to_10_and_the_next_carries_on_with_the_rest(
        self, tmp_path: Path
    ) -> None:
        twelve_clips = replace(TINY, clips=12)
        shelf, made = set_made([twelve_clips], source_meetings(), tmp_path)
        heard: list[str] = []
        failing = [True]

        # The first GPU's work fails on the fifth clip, as when it runs out of memory; the next GPU's doesn't.
        def listener_for(clip: Clip) -> Listener:
            if failing[0] and clip.name == "typical-table-5":
                failing[0] = False
                raise RuntimeError("the GPU ran out of memory")
            heard.append(clip.name)
            return hears_every_word(clip)

        runpod = rented_gpus(shelf, [twelve_clips], listener_for)

        first = hearings_remade(shelf, made, [twelve_clips], tmp_path, runpod)
        kept_by_the_first = len(hearings_of(shelf, made, [twelve_clips], tmp_path))
        second = hearings_remade(shelf, made, [twelve_clips], tmp_path, runpod)
        third = hearings_remade(shelf, made, [twelve_clips], tmp_path, runpod)

        # Clips 11 and 12 are never asked for; the second asks only for what the first didn't keep, and once 1 to 10
        # are kept, nothing is missing and nothing is rented.
        assert [
            json.loads(start.environment["VOICEWELL_REMAKE_ORDER"])["test_clips"]
            for start in (runpod.started_with.values())
        ] == [
            [f"typical-table-{number}" for number in range(1, 11)],
            [f"typical-table-{number}" for number in range(5, 11)],
        ]
        assert heard == [f"typical-table-{number}" for number in range(1, 11)]
        assert kept_by_the_first == 4
        assert isinstance(first, HearingsRemade), first
        assert first.said.startswith("10 of the Test clips a full Bench run plays have no Recorded hearing")
        assert isinstance(second, HearingsRemade), second
        assert second.said.startswith("6 of the Test clips a full Bench run plays have no Recorded hearing")
        assert isinstance(third, HearingsRemade), third
        assert third.said == (
            "Every Test clip a full Bench run plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n"
        )
        assert list(runpod.started_with) == ["gpu-1", "gpu-2"]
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
        assert runpod.started_with == {}
        assert hearings_of(shelf, made, [TINY], tmp_path) == kept
        (clip,) = results["scenarios"][0]["test_clips"]
        assert clip["card"] == "NVIDIA RTX A4000"


class TestRemaking:
    def test_a_remake_rents_one_gpu_on_the_cheapest_card_at_1_dollar_an_hour_or_less_and_returns_without_waiting_on_it(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        offered = [OVER_THE_LIMIT, L4, A4000]
        # No Card at $1 an hour or less has a GPU free; then only the A4000 has none.
        none_free = rented_gpus(shelf, [two_clips], hears_every_word, offered)
        none_free.has_free(L4, 0)
        none_free.has_free(A4000, 0)
        refused = remake_started(shelf, made, [two_clips], tmp_path, none_free)
        put_while_refused = shelf.names("remakes/")
        runpod = rented_gpus(shelf, [two_clips], hears_every_word, offered)
        runpod.has_free(A4000, 0)
        started = remake_started(shelf, made, [two_clips], tmp_path, runpod)

        assert isinstance(refused, Stopped)
        assert "No GPU at $1.00 an hour or less is free on RunPod right now, so nothing was rented." in refused.reason
        assert (none_free.running, none_free.started_with, put_while_refused) == ({}, {}, [])
        # One GPU, on the cheapest Card free, never the one over $1 an hour, started with its whole job; the remake
        # returned at once, the GPU still running and nothing yet heard.
        assert isinstance(started, HearingsRemade), started
        assert started.said == (
            "2 of the Test clips a full Bench run plays have no Recorded hearing heard as this code hears. Rented one "
            "NVIDIA L4, at $0.80 an hour, to remake them; it deletes itself when done, or an hour after it boots, "
            "whatever happens. Its log is kept on the Home shelf in remakes/2026-01-01-000000-try-it/. Run "
            "scripts/bench once it is done: it plays once every hearing is there.\n"
        )
        assert (runpod.running, list(runpod.started_with)) == ({"gpu-1": L4}, ["gpu-1"])
        assert runpod.clock.now() == datetime(2026, 1, 1, tzinfo=UTC)
        assert hearings_of(shelf, made, [two_clips], tmp_path) == []
        runpod.boot()
        assert len(hearings_of(shelf, made, [two_clips], tmp_path)) == 2

    def test_a_remakes_gpu_is_started_with_its_whole_job_deleting_itself_after_an_hour_or_once_its_log_is_kept(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        # The checkout has a change not yet committed, which the GPU runs too.
        checkout = a_checkout(tmp_path)
        (checkout.folder / "src" / "code.py").write_text("# a change not yet committed\n")

        started = remake_started(shelf, made, [TINY], tmp_path, runpod)

        assert isinstance(started, HearingsRemade), started
        (start_up,) = runpod.started_with.values()
        environment = start_up.environment
        # The GPU deletes itself an hour after it boots, with the key RunPod gives it; the owner's key stays home.
        assert environment["VOICEWELL_DELETE_AFTER_SECONDS"] == "3600"
        assert "RUNPOD_API_KEY" not in environment
        # This checkout's code as it is now waits in the remake's folder on the Home shelf, where the GPU keeps its log.
        assert environment["VOICEWELL_REMAKE_FOLDER"] == shelf.address("remakes/2026-01-01-000000-try-it/")
        with tarfile.open(fileobj=io.BytesIO(shelf.files["remakes/2026-01-01-000000-try-it/code.tar.gz"])) as code:
            assert sorted(code.getnames()) == ["pyproject.toml", "src/code.py", "uv.lock"]
            sent = code.extractfile("src/code.py")
            assert sent is not None
            assert sent.read() == b"# a change not yet committed\n"

    # The start-up command is the rented GPU's own program, so it is run here as RunPod would run it, with `curl`,
    # `setsid` and `sleep` faked, as the tooling's tests fake `gh` and `sleep` (ADR 150).
    @pytest.mark.parametrize(
        ("ends", "steps", "said"),
        [
            ("done", ["check", "fetch", "log kept", "deleted", "sleeps"], "exit code 0"),
            ("work fails", ["check", "fetch", "log kept", "deleted", "sleeps"], "exit code 3"),
            (
                "stopped",
                ["check", "fetch", "log kept", "deleted", "sleeps"],
                "told to stop.\nThe start-up command ended with exit code 143",
            ),
            ("check fails", ["check", "log kept", "deleted", "sleeps"], "couldn't reach its own delete"),
            ("fetch fails", ["check", "fetch", "log kept", "deleted", "sleeps"], "exit code 1"),
            ("a key missing", ["check", "log kept", "deleted", "sleeps"], "TIGRIS_HOME_SECRET: unbound"),
        ],
    )
    def test_a_remakes_gpu_arms_its_timer_and_however_its_start_up_ends_keeps_its_log_and_deletes_itself(
        self, tmp_path: Path, ends: str, steps: list[str], said: str
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        remake_started(shelf, made, [TINY], tmp_path, runpod)
        (start_up,) = runpod.started_with.values()
        fakes = tmp_path / "fakes"
        fakes.mkdir()
        code = io.BytesIO()
        with tarfile.open(fileobj=code, mode="w:gz") as tar:
            work = {
                "work fails": b"echo working; exit 3\n",
                # The timer's delete, or RunPod ending the GPU, stops the start-up command mid-work.
                "stopped": b"echo working; kill -TERM $PPID; /bin/sleep 2\n",
            }.get(ends, b"echo working; exit 0\n")
            entry = tarfile.TarInfo("src/voicewell/bench/on_a_rented_gpu.sh")
            entry.size = len(work)
            tar.addfile(entry, io.BytesIO(work))
        (fakes / "code.tar.gz").write_bytes(code.getvalue())
        calls = fakes / "calls"
        for name, body in {
            "setsid": f'echo "timer: $*" >> {calls}',
            "sleep": f'echo "sleeps" >> {calls}',
            "curl": f"""
                case "$*" in
                  *"-X DELETE"*"https://runpod.fake/pods/gpu-1") echo deleted >> {calls} ;;
                  *"-o /dev/null"*"https://runpod.fake/pods/gpu-1") echo check >> {calls}; [[ $FAILS != check ]] ;;
                  *"-o -"*code.tar.gz) echo fetch >> {calls}; [[ $FAILS != fetch ]] && cat {fakes}/code.tar.gz ;;
                  *"-T "*gpu.log) echo "log kept" >> {calls}; cp "${{@: -2:1}}" {fakes}/kept.log ;;
                  *) exit 2 ;;
                esac""",
        }.items():
            (fakes / name).write_text(f"#!/bin/bash\n{body}\n")
            (fakes / name).chmod(0o755)
        environment = {
            **start_up.environment,
            "RUNPOD_POD_ID": "gpu-1",
            "RUNPOD_API_KEY": "the GPU's own key",
            "TIGRIS_HOME_KEY_ID": "id",
            "TIGRIS_HOME_SECRET": "secret",
            "PATH": f"{fakes}:/usr/bin:/bin",
            "TMPDIR": str(tmp_path),
            "FAILS": ends.removesuffix(" fails"),
        }
        if ends == "a key missing":
            del environment["TIGRIS_HOME_SECRET"]

        subprocess.run(["bash", "-c", start_up.command], env=environment, check=False, timeout=60)

        # The timer, armed before anything that can fail, runs beside the rest, so it is checked apart from the order.
        done = calls.read_text().splitlines()
        (timer,) = [call for call in done if call.startswith("timer: ")]
        assert timer.startswith("timer: nohup bash -c")
        assert [call for call in done if call != timer] == steps
        assert said in (fakes / "kept.log").read_text()
