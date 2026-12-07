"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf,
RunPod and the clock faked, and the Listener's fake hearing a script the test writes on the GPUs the Bench rents
(ADR 150). It tests what spec #433 lists; the Bench's scores themselves are judged, never tested."""

import asyncio
import io
import json
import re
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
import torch

# The Bench's interface offers its commands with their outside systems handed in (see `voicewell.bench`): a run on the
# Mac, of the code of the checkout it is run in, and the GPU end of every job it sends a rented GPU, so these tests
# enter where its commands do.
from voicewell.bench import (
    AS_HEARD,
    NOISY_ROOM,
    TALKING_OVER_EACH_OTHER,
    TODAYS_BUBBLE_DIALS,
    TYPICAL_TABLE,
    CANDIDATES,
    TODAY,
    BubbleDials,
    Candidate,
    Checkout,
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
    Translating,
    ToRemake,
    Turn,
    Word,
    compose,
    keep_test_clip_set,
    on_a_rented_gpu,
    open_test_clip_set,
    remake_hearings,
    bench_run as start_a_bench_run,
)
from voicewell.bubbles.translator import ToTranslate, Translation
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.fake import SteppedClock
from voicewell.hearing import Listener, Replay, Window
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.renting import Card
from voicewell.renting.runpod.fake import FakeRunPod

# The Cards RunPod offers: stage 2's job file's two, which RunPod offers unless a test says otherwise; and others no
# remake asks for.
A5000 = Card("NVIDIA RTX A5000", Decimal("0.27"), 24)
A4500 = Card("NVIDIA RTX A4500", Decimal("0.25"), 20)
L4 = Card("NVIDIA L4", Decimal("0.80"), 24)
H100 = Card("NVIDIA H100 80GB HBM3", Decimal("3.00"), 80)

# The models' builds the Listener's fake is at unless a test stands in for others, and a new speech model build, as a
# branch might try, and a newer one, as another might.
BUILDS = ("speech model 1", "diarizer 1")
MODEL_2 = ("speech model 2", "diarizer 1")
MODEL_3 = ("speech model 3", "diarizer 1")
# Candidate builds (spec #531, part 4): a bigger speech model, needing a 24 GB Card, and two faster beats.
SEVEN_B = CANDIDATES["7b-half"]
HALF_SECOND_BEAT = CANDIDATES["beat-0.5s"]
ONE_SECOND_BEAT = CANDIDATES["beat-1s"]


def builds_of(builds: tuple[str, ...]) -> Callable[[Candidate], tuple[str, ...]]:
    """The builds of the Listener's fake at `builds` for each candidate build, as the GPU listener's are: another
    speech model's for a candidate of another size, and today's for one that changes only the beat."""
    return lambda candidate: (
        builds
        if candidate.speech_model == TODAY.speech_model
        else (f"speech model {candidate.speech_model}", *builds[1:])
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
    return Checkout(folder, builds_of(builds))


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
    translator: FakeTranslator | None = None,
    mac_clock: SteppedClock | None = None,
    bubble_dials: BubbleDials = TODAYS_BUBBLE_DIALS,
    reference: FakeTranslator | None = None,
    candidate: Candidate = TODAY,
) -> Report:
    """What a Bench run ends in, a Quick look of every Scenario of the set, in the checkout whose Listener's models are
    at `builds`, of `scenarios` in the set `made` on `shelf`, on a Mac of its own, whose clock is `mac_clock` if given;
    translated by `translator`, timed on that clock, if given, as `scripts/bench --translate` translates, its Bubbles
    made by `bubble_dials`, its reference translations made by `reference`, the translator's fake writing Hangul
    unless given, or else read as heard, its hearings those of `candidate`. It is handed no RunPod."""
    clock = mac_clock or SteppedClock()
    mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", clock)
    reference = reference or FakeTranslator(clock, 0, in_hangul=True)
    reading = AS_HEARD if translator is None else Translating(translator, clock, bubble_dials, reference)
    to_play = ToPlay(scenarios, made, scenarios, reading, candidate)
    return start_a_bench_run(mac, to_play, a_checkout(tmp_path, builds))


def translated_tiny_run(
    script: Callable[[Clip], list[Said]], tmp_path: Path, bubble_dials: BubbleDials = TODAYS_BUBBLE_DIALS
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a translated Quick look of the tiny table, each Test clip played from a
    Recorded hearing remade by the Listener's fake hearing it as `script` has it, translated by the translator's fake
    in 0.5 s on the Mac's clock, its Bubbles made by `bubble_dials`, today's unless given."""
    shelf, made = set_made([TINY], source_meetings(), tmp_path)
    hearings_remade(shelf, made, [TINY], tmp_path, rented_gpus(shelf, [TINY], hearing(script)))
    clock = SteppedClock()
    return results_of(
        bench_run(
            shelf,
            made,
            [TINY],
            tmp_path,
            translator=FakeTranslator(clock, 0.5),
            mac_clock=clock,
            bubble_dials=bubble_dials,
        )
    )


def results_of(ran: Report) -> tuple[dict[str, Any], str]:
    """The results file and the summary of the Bench run that `ran`."""
    return json.loads((ran.folder / "results.json").read_text()), ran.summary


def hearings_remade(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
    builds: tuple[str, ...] = BUILDS,
    candidates: Sequence[Candidate] = (TODAY,),
) -> HearingsRemade:
    """What `scripts/bench remake-hearings` ends in, asked for `candidates`, run in the checkout whose Listener's models are at `builds`, for
    `scenarios` in the set `made` on `shelf`, on a Mac of its own: missing Recorded hearings remade on a GPU rented
    from `runpod`, on its clock, which then boots and does its job, the remake having returned."""
    remade = remake_started(shelf, made, scenarios, tmp_path, runpod, builds, candidates)
    runpod.boot()
    return remade


def remake_started(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
    builds: tuple[str, ...] = BUILDS,
    candidates: Sequence[Candidate] = (TODAY,),
) -> HearingsRemade:
    """What `scripts/bench remake-hearings` ends in, as `hearings_remade` says, before any GPU it rented has booted."""
    mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
    return remake_hearings(
        mac,
        ToRemake(scenarios, made, GpuRenting(runpod, {}, "owner@example.com"), scenarios, candidates),
        a_checkout(tmp_path, builds),
    )


def heard_as_said(clip: Clip) -> list[Said]:
    """A script in which every Phone of `clip` hears every word of its Answer key, from whoever said it, when they said
    it, every word as loud as the next on every Phone."""
    return [
        Said(line.speaker, word.start_s, word.text, heard_by=dict.fromkeys(clip.phones, 0.1))
        for line in clip.answer_key
        for word in line.words
    ]


def hearing(
    script: Callable[[Clip], list[Said]], builds: tuple[str, ...] = BUILDS
) -> Callable[[Clip, Candidate], Listener]:
    """The Listener's fake of `builds`, hearing each Test clip as `script` has it, as each candidate build's."""
    return lambda clip, candidate: FakeListener(script(clip), builds_of(builds)(candidate))


hears_every_word = hearing(heard_as_said)
model_2_hears_every_word = hearing(heard_as_said, MODEL_2)


def rented_gpus(
    shelf: FakeHomeShelf,
    scenarios: Sequence[Recipe],
    hears: Callable[[Clip, Candidate], Listener],
    cards: Sequence[Card] = (A5000, A4500),
) -> FakeRunPod:
    """RunPod offering `cards`, on a clock of its own, whose GPUs, once booted, remake the Recorded hearings asked for,
    keeping them on `shelf`, each Test clip of `scenarios` heard by `hears`."""
    runpod = FakeRunPod(list(cards), SteppedClock())
    runpod.boots_as(on_a_rented_gpu(scenarios, shelf, hears, runpod))
    return runpod


def played(
    scenarios: Sequence[Recipe], tmp_path: Path, script: Callable[[Clip], list[Said]]
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Quick look of `scenarios`, made from the table of four, each Test clip
    played from a Recorded hearing remade on a rented GPU by the Listener's fake hearing it as `script` has it."""
    shelf, made = set_made(scenarios, table_of(), tmp_path)
    remade = hearings_remade(shelf, made, scenarios, tmp_path, rented_gpus(shelf, scenarios, hearing(script)))
    assert isinstance(remade, HearingsRemade), remade
    return results_of(bench_run(shelf, made, scenarios, tmp_path))


# The Recorded hearings kept on the Home shelf are the state the Bench leaves its fake shelf in, which a test may check
# (CODING_STANDARDS.md, Tests), through the Hearings shelf, as the Bench sees them.
def hearings_of(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    builds: tuple[str, ...] = BUILDS,
    candidate: Candidate = TODAY,
) -> list[KeptHearing]:
    """Every Recorded hearing kept on `shelf` of the Test clips of `scenarios` in the set `made`, as heard by a
    Listener with models at `builds`, as `candidate` hears."""
    opened = open_test_clip_set(scenarios, made, shelf, tmp_path / "remaking machine")
    hearings = HearingsShelf(shelf)
    return [
        kept
        for clips in opened.first(max(recipe.clips for recipe in scenarios)).values()
        for clip in clips
        for kept in hearings.kept_of(hearings.way_needed(clip, builds_of(builds)(candidate), candidate))
    ]


class TestABenchRun:
    def test_a_quick_look_plays_the_first_3_clips_of_each_scenario_it_names_leaving_a_resting_one_unplayed_and_keeps_a_results_file(
        self, tmp_path: Path
    ) -> None:
        typical = replace(TINY, clips=4)
        noisy = replace(TINY, scenario=NOISY_ROOM.scenario, seed=NOISY_ROOM.seed, clips=4)
        shelf, made = set_made([typical, noisy], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [typical, noisy], hears_every_word)
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
        remade = remake_hearings(
            mac,
            ToRemake([typical, noisy], made, GpuRenting(runpod, {}, "owner@example.com"), [typical]),
            a_checkout(tmp_path),
        )
        runpod.boot()
        # The checkout has a change not yet committed.
        checkout = a_checkout(tmp_path)
        (checkout.folder / "src" / "code.py").write_text("# a change not yet committed\n")

        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", SteppedClock())
        looked = start_a_bench_run(mac, ToPlay([typical, noisy], made, [typical], AS_HEARD), checkout)

        assert isinstance(remade, HearingsRemade), remade
        assert remade.said.startswith("3 of the Test clips a Quick look plays have no Recorded hearing")
        results, summary = results_of(looked)
        # The Noisy room is Resting: its clips stay in the set, unplayed, and no hearing was remade for them.
        assert [[clip["name"] for clip in scenario["test_clips"]] for scenario in results["scenarios"]] == [
            [f"typical-table-{n}" for n in range(1, 4)]
        ]
        # The stepped clock starts at midnight on 1 January 2026, and moves only when something waits on it, which a
        # run that never rents doesn't.
        assert {key: results[key] for key in ("started_at", "took_seconds", "branch", "commit")} == {
            "started_at": "2026-01-01T00:00:00+00:00",
            "took_seconds": 0.0,
            "branch": "try-it",
            "commit": git(checkout.folder, "rev-parse", "HEAD"),
        }
        assert (results["uncommitted_changes"], results["clips"], results["test_clip_set"]) == (
            True,
            "Quick look",
            made,
        )
        assert {"tcpwer", "final_typical_s", "erasure", "dollars_an_hour_for_a_room"} <= set(results["measures"])
        assert all("tcpwer" in clip for scenario in results["scenarios"] for clip in scenario["test_clips"])
        # The wrong-Phone Measure was removed once ADR 120's tuning was finished.
        assert "wrong_phone" not in json.dumps(results)
        assert "a Phone other than the one that heard" not in summary
        assert "Noisy room" not in summary
        assert isinstance(looked, Report)
        assert looked.folder.name == "2026-01-01-000000-try-it"
        assert summary.startswith("# Quick look on try-it, 1 January 2026 at 00:00 UTC\n")
        assert summary.endswith("The run took 0 min 0 s.\n")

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

    def test_a_second_bench_run_on_one_mac_waits_for_the_first_and_says_so(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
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

        def run(name: str, on: Any, clock: SteppedClock) -> Report:
            mac = Mac(on, one_mac, tmp_path / f"{name} copies", clock)
            ran = start_a_bench_run(mac, ToPlay([TINY], made, [TINY], AS_HEARD), a_checkout(tmp_path))
            ended.append(name)
            return ran

        with ThreadPoolExecutor(2) as runs:
            first = runs.submit(run, "first", held, SteppedClock())
            assert playing.wait(60)
            second = runs.submit(run, "second", shelf, later)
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

    def test_a_mac_fetches_a_sets_description_from_the_home_shelf_once_however_many_runs_open_it(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)

        # No Recorded hearing is kept, so each run stops once it has opened the set.
        for _ in range(2):
            with pytest.raises(Stopped):
                bench_run(shelf, made, [TINY], tmp_path)

        assert shelf.fetched.count(f"test-clip-sets/{made}/set.json") == 1


def heard_in_anns_voice(scenario: str, words: int) -> Callable[[Clip], list[Said]]:
    """A script in which every Phone hears every word as said, but, in the Test clip of `scenario`, the last `words`
    of Bob's are heard in Ann's voice."""

    def heard(clip: Clip) -> list[Said]:
        script = heard_as_said(clip)
        if clip.scenario != scenario:
            return script
        bobs = [said for said in script if said.speaker == "bob"]
        moved = bobs[len(bobs) - words :]
        return [replace(said, speaker="ann") if said in moved else said for said in script]

    return heard


class TestNamingVoices:
    # The Typical table's clip plays first, then Talking over each other's, the same four people in both, so all four
    # return in the second.

    def test_voices_are_named_from_the_answer_key_at_each_clips_end_never_within_the_clip_itself(
        self, tmp_path: Path
    ) -> None:
        # In the first clip, two of Bob's words are heard in Ann's voice. Named at that clip's end, the voice is Ann's,
        # who said most of its words, but no name shows in that clip: nothing is shown under a wrong name. In the
        # second, every voice is recognised by sound: every word of the four returning people under their own name.
        results, _ = played([TABLE_OF_FOUR, TALKING], tmp_path, heard_in_anns_voice(TYPICAL_TABLE.scenario, words=2))

        assert (results["names"]["named_right"], results["names"]["named_wrong"]) == (1.0, 0.0)

    def test_each_run_starts_with_a_group_that_remembers_nobody_so_two_runs_name_alike(self, tmp_path: Path) -> None:
        # Were the first run's Group still remembered, the second run would recognise Ann in its first clip, showing
        # Bob's two words there under her name.
        scenarios = [TABLE_OF_FOUR, TALKING]
        shelf, made = set_made(scenarios, table_of(), tmp_path)
        script = hearing(heard_in_anns_voice(TYPICAL_TABLE.scenario, words=2))
        hearings_remade(shelf, made, scenarios, tmp_path, rented_gpus(shelf, scenarios, script))

        first, _ = results_of(bench_run(shelf, made, scenarios, tmp_path))
        second, _ = results_of(bench_run(shelf, made, scenarios, tmp_path))

        assert first["names"] == second["names"]
        assert second["names"]["named_wrong"] == 0.0

    def test_named_right_and_named_wrong_are_counted_by_words_once_for_the_whole_run(self, tmp_path: Path) -> None:
        # In the second clip, all five of Bob's words are heard in Ann's voice, which is recognised as Ann's: of the
        # returning people's 20 words, Bob's 5 show under Ann's name, 15 under their own; of the run's 40 words, those
        # 5 show under a name not their speaker's.
        results, summary = played(
            [TABLE_OF_FOUR, TALKING], tmp_path, heard_in_anns_voice(TALKING_OVER_EACH_OTHER.scenario, words=5)
        )

        assert results["names"] == {
            "named_right": 0.75,
            "returning_words": 20,
            "named_right_words": 15,
            "named_wrong": 0.125,
            "words": 40,
            "named_wrong_words": 5,
        }
        assert all("named_right" not in scenario and "named_wrong" not in scenario for scenario in results["scenarios"])
        assert (
            "Across the whole run, 75.0% of returning people's words were shown under their own name at Final "
            "(Named right), and 12.5% of all words were ever shown under a name not their speaker's (Named wrong)."
            in summary
        )


class TestCorrections:
    def test_the_correction_pass_is_reported_per_scenario_with_no_limit_apart_from_erasure(
        self, tmp_path: Path
    ) -> None:
        # Ann talks beside the first Phone, which the second hears faintly; Bob answers there; then Ann walks to the
        # far end, where only the second Phone hears her, unsure of her voice, so her line starts a voice of its own.
        # Once Bob reaches the second Phone too, its room can be taken out, and her line is re-credited to her voice.
        def ann_walks_to_the_far_end(clip: Clip) -> list[Said]:
            near, far = clip.phones
            return [
                Said("ann", 1.0, "so the plan for today is simple", heard_by={near: 0.1}),
                Said("ann", 1.0, "so the plan for today is simple", heard_by={far: 0.03}, voice_unsure=True),
                Said("ann", 6.0, "first we book the hall", heard_by={near: 0.1}),
                Said("bob", 10.0, "and what about lunch then", heard_by={near: 0.1}),
                Said("ann", 14.0, "then we tell everyone the time", heard_by={far: 0.1}, voice_unsure=True),
                Said("bob", 19.0, "we could have sandwiches", heard_by={near: 0.1, far: 0.05}),
            ]

        def hears(clip: Clip, candidate: Candidate) -> Listener:
            return FakeListener(
                ann_walks_to_the_far_end(clip), builds_of(BUILDS)(candidate), rooms={list(clip.phones)[1]: 0.2}
            )

        shelf, made = set_made([TABLE_OF_FOUR], table_of(), tmp_path)
        hearings_remade(shelf, made, [TABLE_OF_FOUR], tmp_path, rented_gpus(shelf, [TABLE_OF_FOUR], hears))

        results, summary = results_of(bench_run(shelf, made, [TABLE_OF_FOUR], tmp_path))

        # One of five Saved lines, six of their 27 words, re-credited at the beat at 22 s, 5 s after it was said.
        (scenario,) = results["scenarios"]
        (clip,) = scenario["test_clips"]
        assert (clip["corrected_lines"], clip["corrected_words"]) == (1, 6)
        assert scenario["corrected_lines_per_100_lines"] == pytest.approx(20.0)
        assert scenario["corrected_words_per_100_words"] == pytest.approx(600 / 27)
        assert scenario["correction_typical_s"] == scenario["correction_slowest_s"] == pytest.approx(5.0, abs=0.01)
        for measure in ("corrected_lines_per_100_lines", "correction_typical_s", "correction_slowest_s"):
            assert measure in results["measures"]
            assert measure not in scenario["limits"]
        # A re-credited line's words are unchanged, so nothing is erased.
        assert scenario["erasure"] == 0.0
        assert "20.0 Saved lines re-credited by the Correction pass per 100 Saved lines" in summary
        assert "5.00 s from a line said to its correction, at the slowest" in summary

    def test_a_line_split_at_a_speaker_change_is_scored_word_for_word(self, tmp_path: Path) -> None:
        # Ann's line beside the first Phone, whose room makes anyone there sound like her, runs straight on into Bob's
        # answer there; heard as one line, it is split where the Diarizer heard the speaker change once the second
        # Phone has heard enough of Bob and Cy.
        def bob_answers_ann(clip: Clip) -> list[Said]:
            near, far = clip.phones
            return [
                Said("cy", 1.0, "good morning everyone", heard_by={near: 0.1, far: 0.1}),
                Said("ann", 5.0, "so the plan for today is simple", heard_by={near: 0.1}),
                Said("bob", 10.0, "and what about lunch then", heard_by={far: 0.1}),
                Said("ann", 15.0, "first we book the hall", heard_by={near: 0.1}),
                Said("bob", 17.5, "we could have sandwiches", heard_by={near: 0.1}),
                Said("bob", 24.0, "or maybe some soup", heard_by={far: 0.1}),
                Said("cy", 28.0, "that sounds good to me", heard_by={far: 0.1}),
            ]

        def hears(clip: Clip, candidate: Candidate) -> Listener:
            return FakeListener(bob_answers_ann(clip), builds_of(BUILDS)(candidate), rooms={list(clip.phones)[0]: 0.9})

        shelf, made = set_made([TABLE_OF_FOUR], table_of(), tmp_path)
        hearings_remade(shelf, made, [TABLE_OF_FOUR], tmp_path, rented_gpus(shelf, [TABLE_OF_FOUR], hears))

        results, _ = results_of(bench_run(shelf, made, [TABLE_OF_FOUR], tmp_path))

        # The line's two pieces, its 8 words, are each sent again once it is split, and every word is scored once.
        ((clip,),) = [scenario["test_clips"] for scenario in results["scenarios"]]
        assert (clip["corrected_lines"], clip["corrected_words"]) == (2, 8)


class TestATranslatedRun:
    def test_a_translated_runs_results_file_and_summary_say_it_translated_and_a_run_read_as_heard_says_nothing_new(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [TINY], tmp_path, rented_gpus(shelf, [TINY], hears_every_word))
        clock = SteppedClock()

        as_heard = results_of(bench_run(shelf, made, [TINY], tmp_path))
        translated = results_of(
            bench_run(shelf, made, [TINY], tmp_path, translator=FakeTranslator(clock, 0.5), mac_clock=clock)
        )

        (as_heard_results, as_heard_summary), (results, summary) = as_heard, translated
        assert "translated_into" not in as_heard_results
        assert "translations_unscored" not in as_heard_results
        assert not [name for name in as_heard_results["measures"] if name.startswith("reader_")]
        assert not [name for name in as_heard_results["scenarios"][0] if name.startswith("reader_")]
        assert "translated word" not in as_heard_summary
        assert as_heard_summary.startswith("# Quick look on try-it, 1 January 2026 at 00:00 UTC\n")
        assert (results["translated_into"], results["translations_unscored"]) == ("kor_Hang", [])
        assert summary.startswith("# Quick look, translated into Korean, on try-it, 1 January 2026 at 00:00 UTC\n")

    def test_a_translated_runs_reader_is_timed_on_translated_words_each_against_the_spoken_word_at_its_place(
        self, tmp_path: Path
    ) -> None:
        def good_morning(clip: Clip) -> list[Said]:
            return [Said("ann", 1.0, "good morning everyone.", heard_by=dict.fromkeys(clip.phones, 0.1))]

        results, summary = translated_tiny_run(good_morning, tmp_path, BubbleDials(held_back=5))

        # Five translated words are held back, so no translation shows before the sentence is finished.
        # The Listener's fake hears each word to 1/64 s before its half second ends: "good" to 1.484375 s, "morning" to
        # 1.984375 s and "everyone." to 2.484375 s. The window heard at 4 s hears them all final; asked for then, the
        # translation arrives 0.5 s later and shows whole at 4.7 s, its sentence finished. Its 4 translated words are
        # timed against the 3 spoken words at their places: 1/4 of 3 reaches the 1st, 2/4 the 2nd, 3/4 and 4/4 the 3rd.
        # So "[kor_Hang]" waited 3.215625 s, "GOOD" 2.715625 s, "MORNING" and "EVERYONE." 2.215625 s each: typically
        # 2.465625 s, the slowest one in ten 2.715625 + 0.7 x 0.5 = 3.065625 s. Nothing changed after it showed, so
        # Final is the same.
        (scenario,) = results["scenarios"]
        assert scenario["reader_first_shown_typical_s"] == pytest.approx(2.465625)
        assert scenario["reader_first_shown_slowest_s"] == pytest.approx(3.065625)
        assert scenario["reader_final_typical_s"] == pytest.approx(2.465625)
        assert scenario["reader_final_slowest_s"] == pytest.approx(3.065625)
        assert {name: mark for name, mark in scenario["limits"].items() if name.startswith("reader_")} == {
            "reader_first_shown_typical_s": "passed",
            "reader_first_shown_slowest_s": "broken",
            "reader_final_typical_s": "passed",
            "reader_final_slowest_s": "passed",
            "reader_erasure": "passed",
        }
        assert (
            "- Typical table: readers first saw translated words typically 2.47 s after they were said; ADR 100 allows "
            "3.00 s: passed." in summary
        )
        assert (
            "- Typical table: readers first saw the slowest one translated word in ten 3.07 s after it was said; ADR "
            "100 allows 3.00 s: broken." in summary
        )
        assert (
            "- Typical table: readers saw the slowest one translated word in ten final 3.07 s after it was said; ADR "
            "100 allows 5.00 s: passed." in summary
        )

    def test_a_translated_runs_reader_times_each_translated_word_against_the_spoken_word_at_its_place_in_its_sentence(
        self, tmp_path: Path
    ) -> None:
        def two_sentences(clip: Clip) -> list[Said]:
            return [Said("ann", 1.0, "a. b c.", heard_by=dict.fromkeys(clip.phones, 0.1))]

        results, _ = translated_tiny_run(two_sentences, tmp_path, BubbleDials(held_back=5))

        # Ann's words end being said at 1.484375 s ("a."), 1.984375 s ("b") and 2.484375 s ("c."). Her first sentence
        # finishes first: "[kor_Hang] A." shows at 4.2 s, then her second, translated on its own, "[kor_Hang] B C.",
        # at 4.7 s, in the same Bubble. Each translated sentence is timed against its own spoken sentence: both words
        # of the first against "a.", 2.715625 s each; of the second's 3 words, 1/3 of 2 reaches "b", 4.7 - 1.984375 =
        # 2.715625 s, and 2/3 and 3/3 reach "c.", 2.215625 s each. So typically 2.715625 s. Timed across the whole
        # Bubble instead, 5 translated words against 3 spoken ones, typically 2.215625 s.
        (scenario,) = results["scenarios"]
        assert scenario["reader_first_shown_typical_s"] == pytest.approx(2.715625)
        assert scenario["reader_final_typical_s"] == pytest.approx(2.715625)

    def test_a_translated_runs_erasure_counts_translated_words_taken_back_not_grey_words_giving_way(
        self, tmp_path: Path
    ) -> None:
        def cut_off(clip: Clip) -> list[Said]:
            loud = dict.fromkeys(clip.phones, 0.1)
            return [Said("bob", 0.5, "one two three four five six seven eight nine", heard_by=loud)]

        # No translated word is held back, so words that may still change show translated.
        results, summary = translated_tiny_run(cut_off, tmp_path, BubbleDials(held_back=0))

        # Bob is cut off as the 5-second clip ends, mid-sentence. His grey words "one two three", then "four five six
        # seven", give way to their translation, which counts nothing. At 4.7 s his Bubble shows "[kor_Hang] ONE TWO
        # THREE FOUR FIVE SIX SEVEN". Then his Live line is saved with only its 5 final words, and their translation
        # shows "[kor_Hang] ONE TWO THREE FOUR FIVE": "SIX" and "SEVEN" are taken back, 2 against the 6 translated
        # words the clip ends with, past ADR 100's 0.2.
        (clip,) = results["scenarios"][0]["test_clips"]
        assert (clip["erased_translated_words"], clip["translated_words"]) == (2, 6)
        assert clip["reader_erasure"] == pytest.approx(2 / 6)
        assert results["scenarios"][0]["limits"]["reader_erasure"] == "broken"
        assert (
            "- Typical table: Phones took back 0.33 shown translated words for each final one; ADR 100 allows under "
            "0.20: broken." in summary
        )

    def test_a_translated_run_whose_translator_cant_answer_stops_before_playing_and_says_why(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [TINY], tmp_path, rented_gpus(shelf, [TINY], hears_every_word))
        shelf.fetched.clear()
        clock = SteppedClock()

        # No internet, so Anthropic can't be reached.
        translator = FakeTranslator(clock, 0)
        translator.fails = True
        with pytest.raises(Stopped) as stopped:
            bench_run(shelf, made, [TINY], tmp_path, translator=translator, mac_clock=clock)

        assert str(stopped.value) == (
            "Nothing was played: a translated run's first, small translation failed, so this Mac has no internet, "
            "Anthropic is down, or it refused the Anthropic key. Run scripts/check-accounts, then run the Bench again."
        )
        assert not [name for name in shelf.fetched if name.startswith("recorded-hearings/")]
        assert list(tmp_path.rglob("results.json")) == []

    def test_a_translation_error_makes_that_clips_translation_unscored_with_its_reason_and_the_rest_is_scored(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [two_clips], tmp_path, rented_gpus(shelf, [two_clips], hears_every_word))
        clock = SteppedClock()
        translator = FakeTranslator(clock, 0.5)

        fetched: list[str] = []

        # The internet goes down as the second clip starts playing, its Recorded hearing the second fetched.
        class DownForTheSecond:
            def get(self, name: str) -> bytes:
                if name.startswith("recorded-hearings/") and name.endswith(".json.gz"):
                    fetched.append(name)
                    translator.fails = len(fetched) >= 2
                return shelf.get(name)

            put, names, kept_at, address = shelf.put, shelf.names, shelf.kept_at, shelf.address
            size_in_bytes = shelf.size_in_bytes

        mac = Mac(DownForTheSecond(), a_bench_folder(tmp_path), tmp_path / "bench machine", clock)
        ran = start_a_bench_run(
            mac,
            ToPlay(
                [two_clips],
                made,
                [two_clips],
                Translating(translator, clock, TODAYS_BUBBLE_DIALS, FakeTranslator(clock, 0, in_hangul=True)),
            ),
            a_checkout(tmp_path),
        )
        results, summary = results_of(ran)

        why = "typical-table-2's translator gave no whole answer at least once"
        assert results["translations_unscored"] == [
            {"name": "typical-table-2", "scenario": "Typical table", "why": why}
        ]
        (scenario,) = results["scenarios"]
        assert [clip["name"] for clip in scenario["test_clips"]] == ["typical-table-1", "typical-table-2"]
        assert f"- A translation left unscored, not a broken limit: {why}." in summary


# The table of four with one person alone at it, so a reader of every word heard reads them in one Bubble.
ONE_PERSON = replace(TABLE_OF_FOUR, people=(1, 1))


def answer_key_heard(tmp_path: Path) -> tuple[FakeHomeShelf, str]:
    """A Home shelf holding the set of ONE_PERSON, made from the table of four, and its fingerprint, its Test clip
    with a Recorded hearing in which every Phone hears every word of its Answer key, as `heard_as_said` has it."""
    shelf, made = set_made([ONE_PERSON], table_of(), tmp_path)
    remade = hearings_remade(shelf, made, [ONE_PERSON], tmp_path, rented_gpus(shelf, [ONE_PERSON], hears_every_word))
    assert isinstance(remade, HearingsRemade), remade
    return shelf, made


def translated_by(
    shelf: FakeHomeShelf, made: str, tmp_path: Path, clock: SteppedClock, reference: FakeTranslator
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a translated Quick look of ONE_PERSON in the set `made` on `shelf`, on a
    Mac whose clock is `clock`, read live by the translator's fake writing Hangul, its reference translations made by
    `reference`."""
    return results_of(
        bench_run(
            shelf,
            made,
            [ONE_PERSON],
            tmp_path,
            translator=FakeTranslator(clock, 0.5, in_hangul=True),
            mac_clock=clock,
            reference=reference,
        )
    )


def kept_references(shelf: FakeHomeShelf, made: str) -> list[str]:
    """The name of each reference translation kept on `shelf` beside the set `made`."""
    return [name for name in shelf.files if name.startswith(f"test-clip-sets/{made}/") and "reference" in name]


class TestTranslationCloseness:
    def test_a_translated_run_makes_and_keeps_a_missing_reference_once_and_scores_closeness_and_ceiling_to_it_with_no_limit(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()

        first, first_summary = translated_by(shelf, made, tmp_path, clock, FakeTranslator(clock, 0, in_hangul=True))
        again = FakeTranslator(clock, 0, in_hangul=True)
        second, _ = translated_by(shelf, made, tmp_path, clock, again)

        # The one person's every word is heard and read in one Bubble, translated as the reference translates the
        # Answer key's words, so the reader's Korean is the reference's, letter for letter: chrF 100.
        (scenario,) = first["scenarios"]
        assert scenario["translation_closeness"] == pytest.approx(100)
        assert scenario["test_clips"][0]["translation_closeness"] == pytest.approx(100)
        assert "translation_closeness" in first["measures"]
        assert "translation_closeness" not in scenario["limits"]
        assert "100.0 Translation closeness (chrF, out of 100) to Opus's Korean of the Answer key" in first_summary
        # The ceiling: the live translator's Korean of the Answer key's words all at once, against the same reference.
        assert scenario["translation_ceiling"] == pytest.approx(100)
        assert scenario["test_clips"][0]["translation_ceiling"] == pytest.approx(100)
        assert "translation_ceiling" not in scenario["limits"]
        assert (
            "100.0 all-at-once ceiling (chrF, out of 100): Haiku's Korean of the Answer key translated all at once"
            in first_summary
        )
        assert len(kept_references(shelf, made)) == 1
        # The second run finds the reference kept, asks for none, and scores against it alike.
        assert again.asked == []
        assert second["scenarios"][0]["translation_closeness"] == pytest.approx(100)

    def test_a_reference_that_comes_back_not_korean_or_not_at_all_leaves_only_that_clips_closeness_unscored_keeping_nothing(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()

        # The translator's fake as it is, writing its answer in Latin letters, so the reference isn't Korean.
        not_korean, not_korean_summary = translated_by(shelf, made, tmp_path, clock, FakeTranslator(clock, 0))
        down = FakeTranslator(clock, 0, in_hangul=True)
        down.fails = True
        no_answer, _ = translated_by(shelf, made, tmp_path, clock, down)

        not_korean_why = (
            "typical-table-1's reference translation came back not in Korean, so it wasn't kept and its Translation "
            "closeness isn't scored"
        )
        no_answer_why = (
            "typical-table-1's reference translation got no whole answer, so its Translation closeness isn't scored"
        )
        for results, why in ((not_korean, not_korean_why), (no_answer, no_answer_why)):
            unscored = {"name": "typical-table-1", "scenario": "Typical table", "why": why}
            assert results["translations_unscored"] == [unscored]
            (scenario,) = results["scenarios"]
            assert scenario["translation_closeness"] is None
            # Every live translation answered, so what the reader saw is still scored.
            (clip,) = scenario["test_clips"]
            assert None not in [clip[name] for name in ("reader_first_shown_typical_s", "reader_final_typical_s")]
        assert f"- A translation left unscored, not a broken limit: {not_korean_why}." in not_korean_summary
        assert kept_references(shelf, made) == []

    def test_an_all_at_once_translation_with_no_answer_leaves_only_that_clips_ceiling_unscored_with_its_reason(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()

        # The live translator answers its first, small check and every live translation, but not the Answer key's
        # words all at once, asked second.
        class DownForTheWholeKey(FakeTranslator):
            async def translate(self, asked: ToTranslate) -> Translation | None:
                self.fails = len(self.asked) == 1
                return await super().translate(asked)

        results, summary = results_of(
            bench_run(
                shelf,
                made,
                [ONE_PERSON],
                tmp_path,
                translator=DownForTheWholeKey(clock, 0.5, in_hangul=True),
                mac_clock=clock,
                reference=FakeTranslator(clock, 0, in_hangul=True),
            )
        )

        why = (
            "typical-table-1's Answer key translated all at once got no whole answer, so its all-at-once ceiling "
            "isn't scored"
        )
        assert results["translations_unscored"] == [
            {"name": "typical-table-1", "scenario": "Typical table", "why": why}
        ]
        (scenario,) = results["scenarios"]
        assert scenario["translation_ceiling"] is None
        assert scenario["translation_closeness"] == pytest.approx(100)
        assert f"- A translation left unscored, not a broken limit: {why}." in summary

    def test_the_true_words_are_the_answer_keys_played_live_as_said_not_the_saved_lines_and_the_summary_words_both_gaps(
        self, tmp_path: Path
    ) -> None:
        # Every Phone mishears every word as "misheard", so the Saved lines hold none of the Answer key's words.
        def misheard(clip: Clip) -> list[Said]:
            return [replace(said, words="misheard") for said in heard_as_said(clip)]

        shelf, made = set_made([ONE_PERSON], table_of(), tmp_path)
        remade = hearings_remade(
            shelf, made, [ONE_PERSON], tmp_path, rented_gpus(shelf, [ONE_PERSON], hearing(misheard))
        )
        assert isinstance(remade, HearingsRemade), remade
        clock = SteppedClock()
        translator = FakeTranslator(clock, 0.5, in_hangul=True)

        results, summary = results_of(
            bench_run(
                shelf,
                made,
                [ONE_PERSON],
                tmp_path,
                translator=translator,
                mac_clock=clock,
                reference=FakeTranslator(clock, 0, in_hangul=True),
            )
        )

        # The first ask is the run's small check, the second the Answer key all at once; then come the true words
        # played live, before the clip plays and its misheard words are asked for.
        whole_key = translator.asked[1].speech
        true_words = [asked.speech for asked in translator.asked[2:] if "misheard" not in asked.speech]
        # Played as said: the first ask holds only the words said by then, the last every word of the Answer key.
        assert len(true_words[0].split()) < len(whole_key.split())
        assert whole_key.split()[: len(true_words[0].split())] == true_words[0].split()
        assert true_words[-1].split() == whole_key.split()
        # Asked again as more is said, beat by beat, not only once the whole clip has been said.
        assert len({len(asked.split()) for asked in true_words}) > 2
        (scenario,) = results["scenarios"]
        assert scenario["translation_true_words"] == pytest.approx(100)
        assert scenario["test_clips"][0]["translation_true_words"] == pytest.approx(100)
        assert "translation_true_words" not in scenario["limits"]
        assert scenario["translation_closeness"] < 50
        gap = 100 - scenario["translation_closeness"]
        assert (
            f"- Typical table: hearing loses {gap:.1f} points of Translation closeness (the whole system against the "
            "true words translated live), and translating live loses 0.0 (the true words translated live against the "
            "all-at-once ceiling): hearing loses more." in summary
        )

    def test_a_candidates_true_words_are_translated_live_at_its_own_beat(self, tmp_path: Path) -> None:
        # A translator that keeps whatever it was shown, so what a reader reads at the end turns on which words were
        # said by the beats it was asked at.
        class KeepsWhatItShowed(FakeTranslator):
            async def translate(self, asked: ToTranslate) -> Translation | None:
                answer = await super().translate(asked)
                return answer if answer is None or not asked.on_screen else Translation(asked.on_screen, answer.ended)

        shelf, made = set_made([ONE_PERSON], table_of(), tmp_path)
        runpod = rented_gpus(shelf, [ONE_PERSON], hears_every_word)
        remade = hearings_remade(shelf, made, [ONE_PERSON], tmp_path, runpod, candidates=(TODAY, ONE_SECOND_BEAT))
        assert isinstance(remade, HearingsRemade), remade

        def true_words_at(candidate: Candidate) -> Any:
            clock = SteppedClock()
            results, _ = results_of(
                bench_run(
                    shelf,
                    made,
                    [ONE_PERSON],
                    tmp_path,
                    translator=KeepsWhatItShowed(clock, 0.5, in_hangul=True),
                    mac_clock=clock,
                    candidate=candidate,
                )
            )
            return results["scenarios"][0]["translation_true_words"]

        # Asked every 1 s, not every 2 s, the true words are asked with other words said, so they read differently.
        assert true_words_at(ONE_SECOND_BEAT) != true_words_at(TODAY)


class TestRemakingHearings:
    def test_a_run_with_a_clip_lacking_a_recorded_hearing_stops_before_playing_and_names_the_clips_and_the_remake_command(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [two_clips], tmp_path, rented_gpus(shelf, [two_clips], hears_every_word))
        shelf.fetched.clear()

        # The branch's new model build has no Recorded hearing yet.
        with pytest.raises(Stopped) as stopped:
            bench_run(shelf, made, [two_clips], tmp_path, MODEL_2)

        assert str(stopped.value) == (
            "No Test clip was played: typical-table-1 and typical-table-2 have no Recorded hearing heard as this "
            "code hears. Run scripts/bench remake-hearings to remake them on a rented GPU, then run the Bench "
            "again."
        )
        assert not [name for name in shelf.fetched if name.startswith("recorded-hearings/")]
        assert list(tmp_path.rglob("results.json")) == []

    def test_remake_hearings_asks_only_for_the_missing_hearings_of_clips_1_to_3_and_the_next_carries_on_with_the_rest(
        self, tmp_path: Path
    ) -> None:
        five_clips = replace(TINY, clips=5)
        shelf, made = set_made([five_clips], source_meetings(), tmp_path)
        heard: list[str] = []
        failing = [True]

        # The first GPU's work fails on the second clip, as when it runs out of memory; the next GPU's doesn't.
        def listener_for(clip: Clip, candidate: Candidate) -> Listener:
            if failing[0] and clip.name == "typical-table-2":
                failing[0] = False
                raise RuntimeError("the GPU ran out of memory")
            heard.append(clip.name)
            return hears_every_word(clip, candidate)

        runpod = rented_gpus(shelf, [five_clips], listener_for)

        first = hearings_remade(shelf, made, [five_clips], tmp_path, runpod)
        kept_by_the_first = len(hearings_of(shelf, made, [five_clips], tmp_path))
        second = hearings_remade(shelf, made, [five_clips], tmp_path, runpod)
        third = hearings_remade(shelf, made, [five_clips], tmp_path, runpod)

        # Clips 4 and 5 are never asked for; the second asks only for what the first didn't keep, and once 1 to 3
        # are kept, nothing is missing and nothing is rented.
        assert [
            [
                (candidate["candidate"], *candidate["test_clips"])
                for candidate in json.loads(start.environment["VOICEWELL_REMAKE_ORDER"])["candidates"]
            ]
            for start in (runpod.started_with.values())
        ] == [
            [("today", *[f"typical-table-{number}" for number in range(1, 4)])],
            [("today", *[f"typical-table-{number}" for number in range(2, 4)])],
        ]
        assert heard == [f"typical-table-{number}" for number in range(1, 4)]
        assert kept_by_the_first == 1
        assert isinstance(first, HearingsRemade), first
        assert first.said.startswith("3 of the Test clips a Quick look plays have no Recorded hearing")
        assert isinstance(second, HearingsRemade), second
        assert second.said.startswith("2 of the Test clips a Quick look plays have no Recorded hearing")
        assert isinstance(third, HearingsRemade), third
        assert third.said.startswith(
            "Every Test clip a Quick look plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n"
        )
        assert list(runpod.started_with) == ["gpu-1", "gpu-2"]
        assert len(hearings_of(shelf, made, [five_clips], tmp_path)) == 3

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
        HearingsShelf(shelf).keep(first.read(), L4)
        results, _ = results_of(bench_run(shelf, made, [TINY], tmp_path))

        assert isinstance(remade, HearingsRemade), remade
        assert runpod.started_with == {}
        assert hearings_of(shelf, made, [TINY], tmp_path) == kept
        (clip,) = results["scenarios"][0]["test_clips"]
        assert clip["card"] == "NVIDIA RTX A5000"

    def test_a_hearing_kept_in_the_format_before_todays_is_never_read_and_the_run_names_the_remake_command(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        # The hearing is kept as code before the raise to keeping the Diarizer's chances kept it (#544).
        with monkeypatch.context() as before:
            before.setattr("voicewell.hearing.listener.replay.FORMAT", "recorded hearing 7")
            before.setattr(
                "voicewell.bench._shared.replay.hearings_shelf.RECORDED_HEARING_FORMAT", "recorded hearing 7"
            )
            hearings_remade(shelf, made, [TINY], tmp_path, rented_gpus(shelf, [TINY], hears_every_word))
        shelf.fetched.clear()

        with pytest.raises(Stopped, match="Run scripts/bench remake-hearings"):
            bench_run(shelf, made, [TINY], tmp_path)

        assert not [name for name in shelf.fetched if name.startswith("recorded-hearings/")]

    def test_a_replayed_hearing_answers_the_diarizers_chances_of_each_speaker_talking_two_at_once_included(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)

        # Ann talks from 1 s to 3 s and Bob from 1.5 s to 2.5 s, over her, heard on every Phone.
        def two_at_once(clip: Clip) -> list[Said]:
            heard_by = dict.fromkeys(clip.phones, 0.1)
            return [Said("ann", 1.0, "a b c d", heard_by), Said("bob", 1.5, "e f", heard_by)]

        hearings_remade(shelf, made, [TINY], tmp_path, rented_gpus(shelf, [TINY], hearing(two_at_once)))
        (kept,) = hearings_of(shelf, made, [TINY], tmp_path)
        recorded = kept.read()
        replay = Replay(recorded)
        heard = [
            asyncio.run(replay.hear([Window(beat.phone, torch.zeros(0), 0.0, 0, beat.beat, beat.place, False)])).heard[
                0
            ]
            for beat in recorded.beats
        ]

        def chances_at(phone: str, at: float) -> tuple[float, ...]:
            (frame,) = [
                chances.frames[int((at - chances.start) / ((chances.end - chances.start) / len(chances.frames)))]
                for one in heard
                if one.phone == phone
                for chances in one.chances
                if chances.start <= at < chances.end
            ]
            return frame

        phone = recorded.beats[0].phone
        assert chances_at(phone, 0.5) == (0.0, 0.0)
        assert chances_at(phone, 1.2) == (1.0, 0.0)
        assert chances_at(phone, 2.0) == (1.0, 1.0)
        assert chances_at(phone, 2.7) == (1.0, 0.0)


class TestRemaking:
    def test_a_remake_waits_in_runpods_line_for_each_named_card_in_order_returning_at_once_and_hears_once_one_is_free(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [two_clips], hears_every_word)
        runpod.has_free(A5000, 0)
        runpod.has_free(A4500, 0)
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
        secrets = {"HF_TOKEN": "hf-the-secret-token", "TIGRIS_HOME_SECRET": "the-home-shelf-secret"}

        started = remake_hearings(
            mac,
            ToRemake([two_clips], made, GpuRenting(runpod, secrets, "owner@example.com"), [two_clips]),
            a_checkout(tmp_path),
        )

        # One request per Card the job file names, in its order, each waiting 12 hours, its GPU deleting itself an
        # hour after it boots; nothing runs yet, and the remake's code is kept once RunPod accepted.
        request, second = runpod.queued.values()
        assert [(one.card, one.status) for one in (request, second)] == [(A5000, "QUEUED"), (A4500, "QUEUED")]
        assert request.expires_at == datetime(2026, 1, 1, 12, tzinfo=UTC)
        assert request.start_up.environment["VOICEWELL_DELETE_AFTER_SECONDS"] == "3600"
        assert (runpod.running, runpod.started_with) == ({}, {})
        assert "remakes/2026-01-01-000000-try-it/code.tar.gz" in shelf.files
        # It printed the request it sent, its secrets hidden, and said how long it waits.
        assert isinstance(started, HearingsRemade), started
        assert '"NVIDIA RTX A5000"' in started.said
        assert '"expiresAt": "2026-01-01T12:00:00+00:00"' in started.said
        assert "hf-the-secret-token" not in started.said
        assert "the-home-shelf-secret" not in started.said
        assert '"HF_TOKEN": "<hidden>"' in started.said
        assert (
            "waiting in line for an NVIDIA RTX A5000 or an NVIDIA RTX A4500 until 2026-01-01 12:00 UTC" in started.said
        )

        runpod.has_free(A5000, 1)
        runpod.checks_its_queue()
        runpod.boot()

        assert request.status == "DEPLOYED"
        assert list(runpod.running.values()) == [A5000]
        assert len(hearings_of(shelf, made, [two_clips], tmp_path)) == 2

    def test_the_first_cards_gpu_to_start_hearing_cancels_the_other_cards_request_so_only_one_gpu_runs(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        runpod.has_free(A5000, 0)
        runpod.has_free(A4500, 0)
        remake_started(shelf, made, [TINY], tmp_path, runpod)

        runpod.has_free(A4500, 1)
        runpod.checks_its_queue()
        runpod.boot()
        runpod.has_free(A5000, 1)
        runpod.checks_its_queue()

        assert [request.status for request in runpod.queued.values()] == ["CANCELLED", "DEPLOYED"]
        assert list(runpod.started_with) == ["gpu-1"]
        assert len(hearings_of(shelf, made, [TINY], tmp_path)) == 1

    def test_a_remakes_gpu_that_cant_cancel_the_other_cards_request_still_hears_and_keeps_its_clips(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        runpod.has_free(A5000, 0)
        runpod.has_free(A4500, 0)
        remake_started(shelf, made, [TINY], tmp_path, runpod)
        runpod.fails_to_cancel("RunPod didn't answer")

        runpod.has_free(A4500, 1)
        runpod.checks_its_queue()
        runpod.boot()

        assert len(hearings_of(shelf, made, [TINY], tmp_path)) == 1
        # Its log says so; the A5000's request may then start a second GPU, capped by its own time limit.
        assert "RunPod didn't answer" in caplog.text

    def test_runpod_is_asked_to_email_the_settings_address_when_a_remakes_gpu_starts_fails_or_its_wait_runs_out(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        runpod.has_free(A5000, 0)
        runpod.has_free(A4500, 0)
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)

        started = remake_hearings(
            mac,
            ToRemake([TINY], made, GpuRenting(runpod, {}, "owner@example.com"), [TINY]),
            a_checkout(tmp_path),
        )

        # Every Card's request carries the address, so whichever GPU starts, RunPod emails.
        assert [request.notify_email for request in runpod.queued.values()] == ["owner@example.com"] * 2
        assert isinstance(started, HearingsRemade), started
        assert started.said.count('"notifyEmail": "owner@example.com"') == 2

    def test_a_queued_remake_whose_wait_runs_out_with_no_card_free_rents_nothing(self, tmp_path: Path) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        runpod.has_free(A5000, 0)
        runpod.has_free(A4500, 0)
        remake_started(shelf, made, [TINY], tmp_path, runpod)

        asyncio.run(runpod.clock.sleep(12 * 60 * 60))
        runpod.has_free(A5000, 1)
        runpod.checks_its_queue()

        assert [request.status for request in runpod.queued.values()] == ["EXPIRED", "EXPIRED"]
        assert (runpod.running, runpod.started_with) == ({}, {})

    def test_a_second_remake_while_its_requests_wait_in_line_sends_nothing_and_says_it_is_already_waiting(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        runpod.has_free(A5000, 0)
        runpod.has_free(A4500, 0)
        remake_started(shelf, made, [TINY], tmp_path, runpod)
        kept = shelf.names("remakes/")
        asyncio.run(runpod.clock.sleep(60 * 60))

        again = remake_started(shelf, made, [TINY], tmp_path, runpod)

        assert len(runpod.queued) == 2
        assert shelf.names("remakes/") == kept
        assert "already waiting in line until 2026-01-01 12:00 UTC" in again.said
        assert "sending" not in again.said

    def test_a_remake_after_the_last_wait_ran_out_says_it_gave_up_with_nothing_rented_then_queues_again(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        runpod.has_free(A5000, 0)
        runpod.has_free(A4500, 0)
        remake_started(shelf, made, [TINY], tmp_path, runpod)
        asyncio.run(runpod.clock.sleep(13 * 60 * 60))
        runpod.checks_its_queue()

        again = remake_started(shelf, made, [TINY], tmp_path, runpod)

        assert (runpod.running, runpod.started_with) == ({}, {})
        assert again.said.startswith(
            "The last wait in line gave up at 2026-01-01 12:00 UTC with no Card free, so nothing was rented.\n"
        )
        assert [request.status for request in runpod.queued.values()] == ["EXPIRED", "EXPIRED", "QUEUED", "QUEUED"]
        assert "waiting in line for an NVIDIA RTX A5000 or an NVIDIA RTX A4500 until 2026-01-02 01:00 UTC" in again.said

    def test_a_remake_runpod_refuses_stops_with_runpods_reason_keeping_nothing(self, tmp_path: Path) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        runpod.refuses("INSUFFICIENT_BALANCE")

        with pytest.raises(Stopped) as refused:
            remake_started(shelf, made, [TINY], tmp_path, runpod)

        assert "RunPod refused the request: INSUFFICIENT_BALANCE" in str(refused.value)
        assert (runpod.queued, runpod.running, shelf.names("remakes/")) == ({}, {}, [])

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

    def test_every_file_a_remakes_gpu_runs_is_where_its_start_up_command_runs_it_from(self, tmp_path: Path) -> None:
        # A Quick look never runs a remake's GPU, so a moved script would otherwise go unseen until one is rented.
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        remake_started(shelf, made, [TINY], tmp_path, runpod)
        (start_up,) = runpod.started_with.values()
        # The GPU runs a copy of this repository's `src/`, from the folder the copy is unpacked in.
        repository = Path(__file__).parents[1]

        scripts = [repository / script for script in re.findall(r"\bbash (src/\S+)", start_up.command)]
        assert scripts and all(script.is_file() for script in scripts), scripts
        modules = [
            repository / "src" / f"{module.replace('.', '/')}.py"
            for script in scripts
            for module in re.findall(r"from (voicewell\.\S+) import", script.read_text())
        ]
        assert modules and all(module.is_file() for module in modules), modules

    # The start-up command is the rented GPU's own program, so it is run here as RunPod would run it, with `curl`,
    # `setsid` and `sleep` faked, as the tooling's tests fake `gh` and `sleep` (ADR 150).
    @pytest.mark.parametrize(
        ("ends", "steps", "said"),
        [
            ("done", ["check", "fetch", "log kept", "delete 200", "sleeps infinity"], "exit code 0"),
            ("work fails", ["check", "fetch", "log kept", "delete 200", "sleeps infinity"], "exit code 3"),
            (
                "stopped",
                ["check", "fetch", "log kept", "delete 200", "sleeps infinity"],
                "told to stop.\nThe start-up command ended with exit code 143",
            ),
            ("check fails", ["check", "log kept", "delete 200", "sleeps infinity"], "couldn't reach its own delete"),
            ("fetch fails", ["check", "fetch", "log kept", "delete 200", "sleeps infinity"], "exit code 1"),
            ("a key missing", ["check", "log kept", "delete 200", "sleeps infinity"], "TIGRIS_HOME_SECRET: unbound"),
        ],
    )
    def test_a_remakes_gpu_arms_its_timer_and_however_its_start_up_ends_keeps_its_log_and_deletes_itself(
        self, tmp_path: Path, ends: str, steps: list[str], said: str
    ) -> None:
        timer, done, log = start_up_run(tmp_path, ends)

        # The timer, armed before anything that can fail, runs beside the rest, so it is checked apart from the order.
        assert timer.startswith("timer: nohup bash -c")
        assert done == steps
        assert said in log

    def test_a_remakes_gpu_tries_its_delete_again_about_once_a_minute_until_runpod_confirms_it_logging_each_failure(
        self, tmp_path: Path
    ) -> None:
        # RunPod answers an error, then can't be reached at all, then another error, then confirms the delete.
        _timer, done, log = start_up_run(tmp_path, "done", deletes="500 000 503 200")

        failed = ["log kept", "sleeps 60"]
        assert done == [
            *["check", "fetch", "log kept"],
            *["delete 500", *failed, "delete 000", *failed, "delete 503", *failed, "delete 200"],
            "sleeps infinity",
        ]
        assert log.count("Deleting this GPU failed") == 3
        assert "Deleting this GPU failed: RunPod answered 503" in log

    def test_a_remakes_gpu_already_gone_counts_as_deleted_and_is_not_tried_again(self, tmp_path: Path) -> None:
        _timer, done, _log = start_up_run(tmp_path, "done", deletes="404")

        assert done == ["check", "fetch", "log kept", "delete 404", "sleeps infinity"]

    def test_a_remakes_gpus_one_hour_timer_tries_its_delete_again_until_runpod_confirms_it_logging_each_failure(
        self, tmp_path: Path
    ) -> None:
        # The timer's time is up at once, before the start-up's work begins, and RunPod is down for its first try.
        _timer, done, log = start_up_run(tmp_path, "check fails", deletes="502 200", timer_fires=True)

        assert done[:5] == ["sleeps 3600", "delete 502", "log kept", "sleeps 60", "delete 200"]
        assert "Deleting this GPU failed: RunPod answered 502" in log


class TestCandidateBuilds:
    def test_a_remake_asked_for_candidates_rents_one_gpu_for_them_all_and_keeps_each_under_its_own_way_of_hearing(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [TINY], tmp_path, rented_gpus(shelf, [TINY], hears_every_word))
        todays = hearings_of(shelf, made, [TINY], tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)

        started = remake_started(shelf, made, [TINY], tmp_path, runpod, candidates=(SEVEN_B, HALF_SECOND_BEAT))
        runpod.boot()
        results, _ = results_of(bench_run(shelf, made, [TINY], tmp_path))

        assert isinstance(started, HearingsRemade), started
        assert list(runpod.running.values()) == [A5000]
        (start_up,) = runpod.started_with.values()
        assert [
            (candidate["candidate"], candidate["test_clips"])
            for candidate in json.loads(start_up.environment["VOICEWELL_REMAKE_ORDER"])["candidates"]
        ] == [("7b-half", ["typical-table-1"]), ("beat-0.5s", ["typical-table-1"])]
        assert len(hearings_of(shelf, made, [TINY], tmp_path, candidate=SEVEN_B)) == 1
        assert len(hearings_of(shelf, made, [TINY], tmp_path, candidate=HALF_SECOND_BEAT)) == 1
        # Today's hearing is left as it was, and today's code still replays it.
        assert hearings_of(shelf, made, [TINY], tmp_path) == todays
        assert results["played_with"]["times_heard"] == 2
        assert results["played_with"]["builds"] == list(BUILDS)

    def test_a_remake_hears_candidates_in_the_specs_order_and_the_next_names_each_candidate_whose_hearings_were_skipped(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)

        # The GPU's hour runs out once the 7B is heard, so it hears nothing more.
        def out_of_time_after_the_7b(clip: Clip, candidate: Candidate) -> Listener:
            if candidate != SEVEN_B:
                raise RuntimeError("the GPU deleted itself an hour after it booted")
            return hears_every_word(clip, candidate)

        runpod = rented_gpus(shelf, [TINY], out_of_time_after_the_7b)
        named = (ONE_SECOND_BEAT, HALF_SECOND_BEAT, SEVEN_B)

        hearings_remade(shelf, made, [TINY], tmp_path, runpod, candidates=named)
        next_remake = remake_started(shelf, made, [TINY], tmp_path, runpod, candidates=named)

        assert [
            [
                candidate["candidate"]
                for candidate in json.loads(start.environment["VOICEWELL_REMAKE_ORDER"])["candidates"]
            ]
            for start in runpod.started_with.values()
        ] == [["7b-half", "beat-0.5s", "beat-1s"], ["beat-0.5s", "beat-1s"]]
        assert isinstance(next_remake, HearingsRemade), next_remake
        assert next_remake.said.startswith(
            "2 of the Test clips a Quick look plays have no Recorded hearing heard as this code hears, counting each "
            "candidate build's apart (beat-0.5s: 1, beat-1s: 1). "
        )

    def test_a_bench_run_replays_a_named_candidates_hearings_and_one_with_none_names_the_remake_for_that_candidate(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        hearings_remade(shelf, made, [TINY], tmp_path, runpod, candidates=(HALF_SECOND_BEAT,))

        results, summary = results_of(bench_run(shelf, made, [TINY], tmp_path, candidate=HALF_SECOND_BEAT))
        with pytest.raises(Stopped) as unmade:
            bench_run(shelf, made, [TINY], tmp_path, candidate=SEVEN_B)

        # Heard every 0.5 s, eight times a 4-second window.
        assert results["played_with"]["times_heard"] == 8
        assert summary.startswith("# Quick look of the candidate beat-0.5s on try-it,")
        assert "Run scripts/bench remake-hearings --candidate 7b-half to remake them" in str(unmade.value)

    def test_a_remake_whose_candidates_hearings_are_all_kept_says_for_each_how_busy_it_keeps_its_card_and_whether_it_keeps_up(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        candidates = (SEVEN_B, HALF_SECOND_BEAT)
        hearings_remade(shelf, made, [TINY], tmp_path, runpod, candidates=candidates)

        again = hearings_remade(shelf, made, [TINY], tmp_path, runpod, candidates=candidates)

        assert isinstance(again, HearingsRemade), again
        assert list(runpod.started_with) == ["gpu-1"]
        lines = again.said.splitlines()
        assert lines[0].startswith("Every Test clip a Quick look plays has a Recorded hearing")
        # The Listener's fake works its GPU 0.04 s listening to each second of a Phone's audio, so a room of 10
        # Phones keeps it busy at least 0.4 s for each second, well within one.
        for name, line in zip(("7b-half", "beat-0.5s"), lines[1:], strict=True):
            assert line.startswith(
                f"- {name}: heard on the NVIDIA RTX A5000, a room of 10 Phones keeps its GPU busy 0."
            )
            assert line.endswith("s for each second of audio, so that Card keeps up.")


def start_up_run(
    tmp_path: Path, ends: str, deletes: str = "200", timer_fires: bool = False
) -> tuple[str, list[str], str]:
    """Runs a remake's GPU's start-up command as RunPod would, its work ending as `ends` says, RunPod answering its
    deletes with the HTTP codes `deletes` lists, in turn, then 200 (000: RunPod couldn't be reached), and its timer's
    time up at once, before the rest runs, if `timer_fires`. Returns the timer's arming, every other call made, in
    order, and the log last kept on the Home shelf."""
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
        entry = tarfile.TarInfo("src/voicewell/bench/stage2_remake_hearings/gpu/work.sh")
        entry.size = len(work)
        tar.addfile(entry, io.BytesIO(work))
    (fakes / "code.tar.gz").write_bytes(code.getvalue())
    calls = fakes / "calls"
    calls.touch()
    for name, body in {
        # A timer that fires runs to its end before the start-up's first check, so the calls keep one order.
        "setsid": f'echo "timer: $*" >> {calls}' + (f'; "$@"; touch {fakes}/timer-done' if timer_fires else ""),
        "sleep": f'echo "sleeps $*" >> {calls}',
        "curl": f"""
            case "$*" in
              *"-X DELETE"*"https://runpod.fake/pods/gpu-1")
                read -ra answers <<< "$DELETES"
                answer=${{answers[$(grep -c ^delete {calls})]:-200}}
                echo "delete $answer" >> {calls}; echo -n "$answer"; [[ $answer != 000 ]] ;;
              *"-o /dev/null"*"https://runpod.fake/pods/gpu-1")
                {f"until [[ -e {fakes}/timer-done ]]; do /bin/sleep 0.1; done" if timer_fires else ""}
                echo check >> {calls}; [[ $FAILS != check ]] ;;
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
        "DELETES": deletes,
    }
    if ends == "a key missing":
        del environment["TIGRIS_HOME_SECRET"]

    subprocess.run(["bash", "-c", start_up.command], env=environment, check=False, timeout=60)

    done = calls.read_text().splitlines()
    (timer,) = [call for call in done if call.startswith("timer: ")]
    return timer, [call for call in done if call != timer], (fakes / "kept.log").read_text()
