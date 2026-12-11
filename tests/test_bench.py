"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf,
RunPod and the clock faked, and the Listener's fake hearing a script the test writes on the GPUs the Bench rents
(ADR 150). It tests what spec #433 lists; the Bench's scores themselves are judged, never tested."""

import asyncio
import io
import json
import signal
import tarfile
import tempfile
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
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
    AS_HEARD,
    AsHeard,
    FITTING_SCENARIOS,
    NOISY_ROOM,
    TALKING_OVER_EACH_OTHER,
    TYPICAL_TABLE,
    Checkout,
    EveryClip,
    GpuRenting,
    Guessing,
    HearingsShelf,
    KeptHearing,
    Mac,
    QuickLook,
    Recipe,
    Report,
    SourcePerson,
    Stopped,
    TestClip as Clip,
    ToPlay,
    Translating,
    TranslatingWithReferences,
    ToRemake,
    Turn,
    Word,
    compose,
    keep_test_clip_set,
    record_hearings,
    open_test_clip_set,
    remake_hearings,
    recipes_of,
    newest_run,
    WatchedClip,
    WatchedPhone,
    bench_run as start_a_bench_run,
)
from voicewell.bubbles import TODAYS_BUBBLE_DIALS
from voicewell.bubbles.translator import ToTranslate, Translation
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.stepped import SteppedClock
from voicewell.hearing import Listener, heard_with
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.renting import Card, Renting
from voicewell.renting.runpod.fake import FakeRunPod

# The Card RunPod offers unless a test says otherwise, and others, as RunPod priced them on 10 December 2026.
A5000 = Card("NVIDIA RTX A5000", Decimal("0.27"), 24, "NVIDIA")
RTX_2000_ADA = Card("NVIDIA RTX 2000 Ada Generation", Decimal("0.24"), 16, "NVIDIA")
A4000 = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
L4 = Card("NVIDIA L4", Decimal("0.43"), 24, "NVIDIA")
# Over the Card rule's price limit.
RTX_5090 = Card("NVIDIA GeForce RTX 5090", Decimal("1.40"), 32, "NVIDIA")

# The models' builds the Listener's fake is at unless a test stands in for others, and a new speech model build, as a
# branch might try.
BUILDS = ("speech model 1", "diarizer 1")
MODEL_2 = ("speech model 2", "diarizer 1")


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


def a_checkout(tmp_path: Path) -> Checkout:
    """The checkout on the branch "try-it" in the test's folder, made the first time it is asked for: a small Python
    project committed there."""
    folder = tmp_path / "checkout"
    if not folder.exists():
        (folder / "src").mkdir(parents=True)
        for name in ("pyproject.toml", "uv.lock", "src/code.py"):
            (folder / name).write_text(f"# {name}\n")
        git(folder, "init", "--quiet", "--initial-branch", "try-it")
        git(folder, "add", ".")
        git(folder, "commit", "--quiet", "--message", "The code a Bench run plays")
    return Checkout(folder)


def a_bench_folder(tmp_path: Path) -> Path:
    """A Mac's Bench folder of its own for one command: the stepped clock names every run alike, so each gets one."""
    every_run = tmp_path / "bench"
    return every_run / str(len(list(every_run.glob("*"))) if every_run.exists() else 0)


def a_quick_look(mac: Mac, made: str, scenarios: Sequence[Recipe]) -> QuickLook:
    """A Quick look of the set `made` of `scenarios`, opened on `mac`."""
    return QuickLook(open_test_clip_set(scenarios, made, mac.shelf, mac.local_copies))


def bench_run(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    builds: tuple[str, ...] = BUILDS,
    translator: FakeTranslator | None = None,
    mac_clock: SteppedClock | None = None,
    reference: FakeTranslator | None = None,
    bench_folder: Path | None = None,
    guesser: FakeTranslator | None = None,
) -> Report:
    """What a Bench run ends in, a Quick look of every Scenario of the set, in the checkout whose Listener's models are
    at `builds`, of `scenarios` in the set `made` on `shelf`, on a Mac of its own, whose clock is `mac_clock` if given;
    translated by `translator`, timed on that clock, if given, as `scripts/bench --translate` translates, its reference
    translations made by `reference`, the translator's fake writing Hangul unless given, or else read as heard, each
    "…" guessed by `guesser`, timed on that clock, if given, as `scripts/bench` guesses. It is handed no RunPod. The
    Mac's Bench folder is `bench_folder` if given."""
    clock = mac_clock or SteppedClock()
    mac = Mac(shelf, bench_folder or a_bench_folder(tmp_path), tmp_path / "bench machine", clock)
    reference = reference or FakeTranslator(clock, 0, in_hangul=True)
    translating = None if translator is None else Translating(translator, clock, TODAYS_BUBBLE_DIALS)
    as_heard = AS_HEARD if guesser is None else AsHeard(Guessing(guesser, clock))
    reading = as_heard if translating is None else TranslatingWithReferences(translating, reference)
    to_play = ToPlay(a_quick_look(mac, made, scenarios), reading, TODAY, builds)
    return start_a_bench_run(mac, to_play, a_checkout(tmp_path))


def results_of(ran: Report) -> tuple[dict[str, Any], str]:
    """The results file and the summary of the Bench run that `ran`."""
    return json.loads((ran.folder / "results.json").read_text()), ran.summary


def hearings_remade(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
) -> str:
    """What `scripts/bench remake-hearings` ends in, run in the checkout, for `scenarios` in the set `made` on `shelf`,
    on a Mac of its own: missing Recorded hearings remade on a GPU rented from `runpod`, on its clock, which then boots
    and does its job, the remake having returned."""
    remade = remake_started(shelf, made, scenarios, tmp_path, runpod)
    runpod.boot()
    return remade


def remake_started(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
    builds: tuple[str, ...] = BUILDS,
) -> str:
    """What `scripts/bench remake-hearings` ends in, as `hearings_remade` says, in the checkout whose Listener's models
    are at `builds`, before any GPU it rented has booted."""
    mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
    return remake_hearings(
        mac,
        ToRemake(a_quick_look(mac, made, scenarios), a_gpu_renting(runpod), TODAY, builds),
        a_checkout(tmp_path),
    )


def a_gpu_renting(runpod: FakeRunPod, gpu_secrets: Mapping[str, str] | None = None) -> GpuRenting:
    """How a remake rents, as scripts/bench builds it: through Renting, from `runpod`, sending the GPU `gpu_secrets`."""
    return GpuRenting(Renting(runpod, runpod.clock), gpu_secrets or {})


def heard_as_said(clip: Clip) -> list[Said]:
    """A script in which every Phone of `clip` hears every word of its Answer key, from whoever said it, when they said
    it, every word as loud as the next on every Phone."""
    return [
        Said(line.speaker, word.start_s, word.text, heard_by=dict.fromkeys(clip.phones, 0.1))
        for line in clip.answer_key
        for word in line.words
    ]


def hearing(script: Callable[[Clip], list[Said]]) -> Callable[[Clip, Candidate], Listener]:
    """The Listener's fake of `BUILDS`, hearing each Test clip as `script` has it."""
    return lambda clip, _candidate: FakeListener(script(clip), BUILDS)


hears_every_word = hearing(heard_as_said)


def rented_gpus(
    shelf: FakeHomeShelf,
    scenarios: Sequence[Recipe],
    hears: Callable[[Clip, Candidate], Listener],
    cards: Sequence[Card] = (A5000,),
) -> FakeRunPod:
    """RunPod offering `cards`, on a clock of its own, whose GPUs, once booted, remake the Recorded hearings asked
    for, keeping them on `shelf`, each Test clip of `scenarios` heard by `hears`."""
    runpod = FakeRunPod(list(cards), SteppedClock())

    def boot(environment: Mapping[str, str]) -> None:
        with tempfile.TemporaryDirectory() as folder:
            record_hearings(environment, Path(folder), scenarios, shelf, hears)

    runpod.boots_as(boot)
    return runpod


def played(
    scenarios: Sequence[Recipe], tmp_path: Path, script: Callable[[Clip], list[Said]]
) -> tuple[dict[str, Any], str]:
    """The results file and the summary of a Quick look of `scenarios`, made from the table of four, each Test clip
    played from a Recorded hearing remade on a rented GPU by the Listener's fake hearing it as `script` has it."""
    shelf, made = set_made(scenarios, table_of(), tmp_path)
    hearings_remade(shelf, made, scenarios, tmp_path, rented_gpus(shelf, scenarios, hearing(script)))
    return results_of(bench_run(shelf, made, scenarios, tmp_path))


# The Recorded hearings kept on the Home shelf are the state the Bench leaves its fake shelf in, which a test may check
# (CODING_STANDARDS.md, Tests), through the Hearings shelf, as the Bench sees them.
def hearings_of(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
) -> list[KeptHearing]:
    """Every Recorded hearing kept on `shelf` of the Test clips of `scenarios` in the set `made`, as heard by a
    Listener with models at `BUILDS`, as today's build hears."""
    opened = open_test_clip_set(scenarios, made, shelf, tmp_path / "remaking machine")
    hearings = HearingsShelf(shelf)
    return [
        kept
        for clips in opened.first(max(recipe.clips for recipe in scenarios)).values()
        for clip in clips
        for kept in hearings.kept_of(clip.audio, heard_with(BUILDS, TODAY.times_heard))
    ]


def text(words: Sequence[Any]) -> str:
    """`words` as one line of text, each followed by one space but the last."""
    return " ".join(word.text for word in words)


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
            ToRemake(a_quick_look(mac, made, [typical, noisy]), a_gpu_renting(runpod), TODAY, BUILDS),
            a_checkout(tmp_path),
        )
        runpod.boot()
        # The checkout has a change not yet committed.
        checkout = a_checkout(tmp_path)
        (checkout.folder / "src" / "code.py").write_text("# a change not yet committed\n")

        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", SteppedClock())
        looked = start_a_bench_run(
            mac, ToPlay(a_quick_look(mac, made, [typical, noisy]), AS_HEARD, TODAY, BUILDS), checkout
        )

        assert remade.startswith("3 of the Test clips a Quick look plays have no usable Recorded hearing")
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
        assert {"tcpwer", "final_typical_s", "erasure"} <= set(results["measures"])
        # The Bench scores no cost: no figure, no limit, in the results file or the summary.
        assert "dollars" not in json.dumps(results)
        assert "an hour" not in summary
        # Each clip still names the Card that heard it.
        assert all(
            clip["card"] == "NVIDIA RTX A5000" for scenario in results["scenarios"] for clip in scenario["test_clips"]
        )
        assert "- Typical table: heard on the NVIDIA RTX A5000." in summary
        assert all("tcpwer" in clip for scenario in results["scenarios"] for clip in scenario["test_clips"])
        # The wrong-Phone Measure was removed once its tuning was finished.
        assert "wrong_phone" not in json.dumps(results)
        assert "a Phone other than the one that heard" not in summary
        assert "Noisy room" not in summary
        assert isinstance(looked, Report)
        assert (looked.folder.parent.name, looked.folder.name) == ("runs", "2026-01-01-000000-try-it")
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


# The table of four with one person alone at it, so a reader of every word heard reads them in one Bubble.
ONE_PERSON = replace(TABLE_OF_FOUR, people=(1, 1))


@contextmanager
def stopped_after(seconds: int) -> Iterator[None]:
    """Stops what runs inside, failing as stuck, once it has run `seconds`, rather than leaving it running until the
    suite's Hang stop."""

    def stuck(_signal: int, _frame: object) -> None:
        raise AssertionError(f"still running after {seconds} s, so stopped as stuck")

    before = signal.signal(signal.SIGALRM, stuck)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)


def answer_key_heard(tmp_path: Path) -> tuple[FakeHomeShelf, str]:
    """A Home shelf holding the set of ONE_PERSON, made from the table of four, and its fingerprint, its Test clip
    with a Recorded hearing in which every Phone hears every word of its Answer key, as `heard_as_said` has it."""
    shelf, made = set_made([ONE_PERSON], table_of(), tmp_path)
    hearings_remade(shelf, made, [ONE_PERSON], tmp_path, rented_gpus(shelf, [ONE_PERSON], hears_every_word))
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


class TestATranslatedRun:
    def test_a_translated_run_says_so_and_scores_closeness_and_ceiling_to_a_reference_it_makes_once_with_no_limit(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()

        as_heard, as_heard_summary = results_of(bench_run(shelf, made, [ONE_PERSON], tmp_path))
        first, first_summary = translated_by(shelf, made, tmp_path, clock, FakeTranslator(clock, 0, in_hangul=True))
        again = FakeTranslator(clock, 0, in_hangul=True)
        second, _ = translated_by(shelf, made, tmp_path, clock, again)

        # A run read as heard says nothing new.
        assert "translated_into" not in as_heard
        assert not [name for name in as_heard["measures"] if name.startswith(("reader_", "translation_"))]
        assert "translated word" not in as_heard_summary
        assert as_heard_summary.startswith("# Quick look on try-it, 1 January 2026 at 00:00 UTC\n")
        assert (first["translated_into"], first["translations_unscored"]) == ("kor_Hang", [])
        assert first_summary.startswith(
            "# Quick look, translated into Korean, on try-it, 1 January 2026 at 00:00 UTC\n"
        )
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

    def test_a_drowned_word_in_a_translated_bubble_counts_as_no_word_as_it_does_in_the_spoken_language(
        self, tmp_path: Path
    ) -> None:
        # Two live translators of the one person's words, each writing Hangul: one shows a "…" in the place of the
        # word "quince", as for a Drowned word kept in place; the other leaves the word out.
        class Drowning(FakeTranslator):
            async def translate(self, asked: ToTranslate) -> Translation | None:
                speech = tuple("…" if word == "quince" else word for word in asked.speech)
                return await super().translate(replace(asked, speech=speech))

        class LeavingOut(FakeTranslator):
            async def translate(self, asked: ToTranslate) -> Translation | None:
                speech = tuple(word for word in asked.speech if word != "quince")
                return await super().translate(replace(asked, speech=speech))

        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()

        drowned, _ = results_of(
            bench_run(
                shelf, made, [ONE_PERSON], tmp_path, translator=Drowning(clock, 0.5, in_hangul=True), mac_clock=clock
            )
        )
        left_out, _ = results_of(
            bench_run(
                shelf, made, [ONE_PERSON], tmp_path, translator=LeavingOut(clock, 0.5, in_hangul=True), mac_clock=clock
            )
        )

        # The "…" is no word to score, so the reader's Korean is as close to the reference as with the word left out.
        assert drowned["scenarios"][0]["translation_closeness"] < 100
        assert drowned["scenarios"][0]["translation_closeness"] == pytest.approx(
            left_out["scenarios"][0]["translation_closeness"]
        )

    def test_a_translated_run_whose_reference_translation_breaks_fails_even_when_no_clip_is_answered(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()

        class Broken(FakeTranslator):
            async def translate(self, asked: ToTranslate) -> Translation | None:
                raise RuntimeError("Opus broke")

        class AnswersOnlyTheFirst(FakeTranslator):
            async def translate(self, asked: ToTranslate) -> Translation | None:
                self.fails = bool(self.asked)
                return await super().translate(asked)

        # The first, small translation answers, so the clips play, each Unanswered.
        with pytest.raises(RuntimeError, match="Opus broke"):
            bench_run(
                shelf,
                made,
                [ONE_PERSON],
                tmp_path,
                translator=AnswersOnlyTheFirst(clock, 0.5, in_hangul=True),
                mac_clock=clock,
                reference=Broken(clock, 0),
            )


class TestReadingAsHeard:
    def test_a_run_read_as_heard_guesses_through_the_translator_it_is_handed_after_checking_it_answers(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()
        unreachable = FakeTranslator(clock, 0.5)
        unreachable.fails = True
        guesser = FakeTranslator(clock, 0.5)

        with pytest.raises(Stopped) as stopped:
            bench_run(shelf, made, [ONE_PERSON], tmp_path, mac_clock=clock, guesser=unreachable)
        results, _ = results_of(bench_run(shelf, made, [ONE_PERSON], tmp_path, mac_clock=clock, guesser=guesser))

        # A guesser that can't be reached stops the run before anything plays, as a translated run's translator does.
        assert "first, small translation failed" in str(stopped.value)
        # Asked one small translation first, and nothing else: every word is heard, so no "…" is left to guess.
        assert (len(guesser.asked), guesser.guessed) == (1, [])
        # A wrong word is told apart as guessed, or shown as heard, looking sure.
        assert {"misheard_as_heard", "guessed_right", "guessed_wrong"} <= set(results["measures"])
        (clip,) = results["scenarios"][0]["test_clips"]
        assert (clip["misheard_as_heard_words"], clip["guessed_words"], clip["guessed_wrong_words"]) == (0, 0, 0)

    def test_a_spoken_language_readers_first_shown_final_and_erasure_are_read_from_the_bubbles_it_showed(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()

        ran = bench_run(shelf, made, [ONE_PERSON], tmp_path, mac_clock=clock)

        # Each Phone reads English, the Spoken language, so is sent the one person's speech in one Bubble as heard,
        # which ends showing every word said final, nothing beneath it.
        screens = screens_of(ran, "typical-table-1")
        said = " ".join(word.text for line in screens.answer_key for word in line.words)
        for phone in screens.phones:
            bubbles = [each.message for each in phone.received if each.message.kind == "bubble"]
            assert {bubble.id for bubble in bubbles} == {bubbles[-1].id}
            assert (text(bubbles[-1].translated), text(bubbles[-1].spoken), text(bubbles[-1].heard)) == (said, "", "")
        # The Listener's fake hears each word a beat after it ends and makes it final a beat or two later, and no
        # word is taken back.
        results, _ = results_of(ran)
        (clip,) = results["scenarios"][0]["test_clips"]
        assert {
            measure: round(clip[measure], 2)
            for measure in ("first_shown_typical_s", "first_shown_slowest_s", "final_typical_s", "final_slowest_s")
        } == {
            "first_shown_typical_s": 1.2,
            "first_shown_slowest_s": 2.0,
            "final_typical_s": 1.7,
            "final_slowest_s": 2.5,
        }
        assert clip["erasure"] == 0.0

    def test_a_line_said_again_in_the_same_words_is_scored_as_shown_in_its_own_bubble(self, tmp_path: Path) -> None:
        # The one person says "yes" and, after a pause long enough to end a Saved line but not a Bubble, "no", twice,
        # 20 s apart: each Phone shows each "yes" first on a Live line running on into "no", and then as a Saved line
        # of its own, so the second Bubble shows a Saved line in the words of one the first Bubble showed.
        def yes_no_twice(clip: Clip) -> list[Said]:
            return [
                Said("ann", at, word, heard_by=dict.fromkeys(clip.phones, 0.1))
                for start in (1.0, 21.0)
                for at, word in ((start, "yes"), (start + 1.3, "no"))
            ]

        shelf, made = set_made([ONE_PERSON], table_of(), tmp_path)
        hearings_remade(shelf, made, [ONE_PERSON], tmp_path, rented_gpus(shelf, [ONE_PERSON], hearing(yes_no_twice)))

        ran = bench_run(shelf, made, [ONE_PERSON], tmp_path)

        results, _ = results_of(ran)
        (clip,) = results["scenarios"][0]["test_clips"]
        # Every word saved is scored as shown final, none of the second Bubble's taken for the first's.
        assert (clip["saved_lines"], clip["saved_words"]) == (4, 4)

    def test_a_bubble_starting_with_words_many_other_lines_start_with_is_scored_without_stalling_the_run(
        self, tmp_path: Path
    ) -> None:
        # Ann, by the first Phone, and Bob, by the second, take turns saying "yes" twenty times, each a Bubble of its
        # own. Then Ann says "yes" seven times and "now", and half a second in, Bob says "yes" again: a line sent after
        # hers that fits the start of her Bubble, as a run of "…" fits the start of most lines once many words are
        # Drowned (#717).
        def yes_and_yes_again(clip: Clip) -> list[Said]:
            ann, bob = list(clip.phones)[:2]
            return [
                *(
                    Said(who, 1.0 + 1.5 * turn, "yes", heard_by={phone: 0.1})
                    for turn in range(20)
                    for who, phone in [(("ann", ann), ("bob", bob))[turn % 2]]
                ),
                Said("ann", 32.0, "yes yes yes yes yes yes yes now", heard_by={ann: 0.1}),
                Said("bob", 32.5, "yes", heard_by={bob: 0.1}),
            ]

        shelf, made = set_made([TABLE_OF_FOUR], table_of(), tmp_path)
        hearings_remade(
            shelf, made, [TABLE_OF_FOUR], tmp_path, rented_gpus(shelf, [TABLE_OF_FOUR], hearing(yes_and_yes_again))
        )

        # The run ends, rather than trying every order of the lines before her Bubble for many minutes.
        with stopped_after(seconds=60):
            ran = bench_run(shelf, made, [TABLE_OF_FOUR], tmp_path)

        # Each Phone reads English, so Ann's last Bubble as heard shows her words, and the clip is scored.
        screens = screens_of(ran, "typical-table-1")
        for phone in screens.phones:
            bubbles = [each.message for each in phone.received if each.message.kind == "bubble"]
            assert "yes yes yes yes yes yes yes now" in [text(bubble.translated) for bubble in bubbles]
        results, _ = results_of(ran)
        (clip,) = results["scenarios"][0]["test_clips"]
        assert clip["saved_words"] > 0


class TestRemakingHearings:
    def test_a_run_with_a_clip_lacking_a_recorded_hearing_stops_before_playing_saying_what_a_remake_says_it_rents_for(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [two_clips], tmp_path, rented_gpus(shelf, [two_clips], hears_every_word))
        shelf.fetched.clear()

        # The branch's new model build has no Recorded hearing yet.
        with pytest.raises(Stopped) as stopped:
            bench_run(shelf, made, [two_clips], tmp_path, MODEL_2)
        fetched_by_the_run = [name for name in shelf.fetched if name.startswith("recorded-hearings/")]
        remade = remake_started(shelf, made, [two_clips], tmp_path, FakeRunPod([A5000], SteppedClock()), MODEL_2)

        missing = (
            "2 of the Test clips a Quick look plays have no usable Recorded hearing heard as this code hears:\n"
            "- typical-table-1: none is kept of its audio heard with these builds, window seconds, times heard, "
            "converter and listening\n"
            "- typical-table-2: none is kept of its audio heard with these builds, window seconds, times heard, "
            "converter and listening\n"
            "Run scripts/bench remake-hearings to remake them on a rented GPU, then run the Bench again."
        )
        assert str(stopped.value) == missing
        assert remade.startswith(f"{missing}\nRented one GPU to remake them")
        assert fetched_by_the_run == []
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
        orders = [json.loads(start.environment["VOICEWELL_REMAKE_ORDER"]) for start in runpod.started_with.values()]
        assert [(order["candidate"], *order["test_clips"]) for order in orders] == [
            ("today", *[f"typical-table-{number}" for number in range(1, 4)]),
            ("today", *[f"typical-table-{number}" for number in range(2, 4)]),
        ]
        assert heard == [f"typical-table-{number}" for number in range(1, 4)]
        assert kept_by_the_first == 1
        # Each GPU is deleted by RunPod once its work ends, the first's failing as the second's succeeds.
        assert (list(runpod.running), list(runpod.ended)) == ([], ["gpu-1", "gpu-2"])
        assert first.startswith("3 of the Test clips a Quick look plays have no usable Recorded hearing")
        assert second.startswith("2 of the Test clips a Quick look plays have no usable Recorded hearing")
        assert (
            third
            == "Every Test clip a Quick look plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n"
        )
        assert list(runpod.started_with) == ["gpu-1", "gpu-2"]
        assert len(hearings_of(shelf, made, [five_clips], tmp_path)) == 3

    def test_a_fitting_remake_asks_for_every_clip_of_the_set_not_only_a_quick_looks(self, tmp_path: Path) -> None:
        five_clips = replace(TINY, clips=5)
        shelf, made = set_made([five_clips], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [five_clips], hears_every_word)
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
        every_clip = EveryClip(open_test_clip_set([five_clips], made, mac.shelf, mac.local_copies))

        remake_hearings(mac, ToRemake(every_clip, a_gpu_renting(runpod), TODAY, BUILDS), a_checkout(tmp_path))
        runpod.boot()

        orders = [json.loads(start.environment["VOICEWELL_REMAKE_ORDER"]) for start in runpod.started_with.values()]
        assert [order["test_clips"] for order in orders] == [[f"typical-table-{number}" for number in range(1, 6)]]
        assert len(hearings_of(shelf, made, [five_clips], tmp_path)) == 5

    def test_the_fitting_clips_come_only_from_source_meetings_the_test_clips_never_use(self) -> None:
        fitting = {meeting for recipe in FITTING_SCENARIOS for meeting in recipe.source_meetings}
        tested = {meeting for recipe in recipes_of("any other set") for meeting in recipe.source_meetings}

        assert len(fitting) == 10
        assert fitting.isdisjoint(tested)
        assert sum(recipe.clips for recipe in FITTING_SCENARIOS) == 60


class TestRemaking:
    @pytest.mark.parametrize(
        "catalog",
        [[RTX_5090, L4, A5000, A4000, RTX_2000_ADA], [RTX_2000_ADA, A4000, A5000, L4, RTX_5090]],
        ids=["dearest first", "cheapest first"],
    )
    def test_a_remake_of_todays_build_rents_the_cheapest_free_card_the_card_rule_allows_at_once_and_hears(
        self, tmp_path: Path, catalog: list[Card]
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [two_clips], hears_every_word, catalog)
        runpod.has_free(RTX_2000_ADA, 0)
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
        secrets = {"HF_TOKEN": "hf-the-secret-token", "TIGRIS_HOME_SECRET": "the-home-shelf-secret"}

        started = remake_hearings(
            mac,
            ToRemake(a_quick_look(mac, made, [two_clips]), a_gpu_renting(runpod, secrets), TODAY, BUILDS),
            a_checkout(tmp_path),
        )
        runpod.boot()

        # Today's build needs 16 GB, and the RTX 2000 Ada has none free, so the cheapest is the A4000, rented at once,
        # and RunPod deleted it once its work ended.
        assert (runpod.running, runpod.ended) == ({}, {"gpu-1": A4000})
        assert len(hearings_of(shelf, made, [two_clips], tmp_path)) == 2
        # The order names the Card it is heard on, so each hearing is kept as heard on it.
        (start_up,) = runpod.started_with.values()
        assert json.loads(start_up.environment["VOICEWELL_REMAKE_ORDER"])["card"] == "NVIDIA RTX A4000"
        # It printed the request it sent, its secrets hidden, and named the Card and its price.
        assert '"NVIDIA RTX A4000"' in started
        assert "hf-the-secret-token" not in started
        assert "the-home-shelf-secret" not in started
        assert '"HF_TOKEN": "<hidden>"' in started
        assert "an NVIDIA RTX A4000, at $0.25 an hour" in started

    def test_a_remake_of_the_7b_candidate_skips_16_gb_cards(self, tmp_path: Path) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word, [RTX_2000_ADA, A4000, L4, A5000])
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)

        remake_hearings(
            mac,
            ToRemake(a_quick_look(mac, made, [TINY]), a_gpu_renting(runpod), CANDIDATES["7b-half"], BUILDS),
            a_checkout(tmp_path),
        )

        # The 7B needs 24 GB: the cheapest Card holding it is the A5000.
        assert list(runpod.running.values()) == [A5000]

    def test_when_no_card_the_card_rule_allows_is_free_a_remake_stops_renting_and_keeping_nothing(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word, [A4000, A5000, RTX_5090])
        runpod.has_free(A4000, 0)
        runpod.has_free(A5000, 0)
        kept_before = set(shelf.files)

        with pytest.raises(Stopped) as stopped:
            remake_started(shelf, made, [TINY], tmp_path, runpod)

        assert str(stopped.value).endswith(
            "Remaking them stopped: no GPU meeting the Card rule was free, so nothing was rented."
        )
        assert (runpod.running, runpod.ended) == ({}, {})
        assert set(shelf.files) == kept_before

    def test_a_remakes_gpu_is_started_with_its_whole_job_deleted_by_runpod_when_done_and_stopped_2_hours_after_it_was_rented(
        self, tmp_path: Path
    ) -> None:
        shelf, made = set_made([TINY], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [TINY], hears_every_word)
        # The checkout has a change not yet committed, which the GPU runs too.
        checkout = a_checkout(tmp_path)
        (checkout.folder / "src" / "code.py").write_text("# a change not yet committed\n")

        started = remake_started(shelf, made, [TINY], tmp_path, runpod)

        # Rented at midnight, RunPod deletes it once its work ends, or stops it two hours on, and the remake says so.
        assert runpod.stops_at == {"gpu-1": datetime(2026, 1, 1, 2, tzinfo=UTC)}
        assert (
            "RunPod deletes it once its work ends, and stops it 2 hours after it was rented, if it is still running."
            in started
        )
        (start_up,) = runpod.started_with.values()
        environment = start_up.environment
        # It is given no time of its own to delete itself after, and the owner's RunPod key stays home.
        assert not {"VOICEWELL_DELETE_AFTER_SECONDS", "RUNPOD_API_KEY"} & set(environment)
        # This checkout's code as it is now waits in the remake's folder on the Home shelf, where the GPU keeps its log.
        assert environment["VOICEWELL_REMAKE_FOLDER"] == shelf.address("remakes/2026-01-01-000000-try-it/")
        with tarfile.open(fileobj=io.BytesIO(shelf.files["remakes/2026-01-01-000000-try-it/code.tar.gz"])) as code:
            assert sorted(code.getnames()) == ["pyproject.toml", "src/code.py", "uv.lock"]
            sent = code.extractfile("src/code.py")
            assert sent is not None
            assert sent.read() == b"# a change not yet committed\n"

    # The start-up command is the rented GPU's own program, so it is run here as RunPod would run it, with `curl` and
    # `sleep` faked, as the tooling's tests fake `gh` and `sleep` (ADR 150). Once it ends, RunPod deletes its GPU.
    @pytest.mark.parametrize(
        ("ends", "exit_code", "said"),
        [
            ("done", 0, "Every Test clip asked for is heard"),
            # An upload failing mid-work stops nothing.
            ("an upload fails mid-work", 0, "Every Test clip asked for is heard"),
            ("work fails", 3, "hearing the Test clips"),
            ("stopped", 143, "The GPU was told to stop."),
            ("a key missing", 1, "TIGRIS_HOME_SECRET: unbound"),
        ],
    )
    def test_a_remakes_gpus_start_up_keeps_its_log_and_ends_with_its_works_exit_code_leaving_runpod_to_delete_its_gpu(
        self, tmp_path: Path, ends: str, exit_code: int, said: str
    ) -> None:
        ended_with, called, log = start_up_run(tmp_path, ends)

        assert ended_with == exit_code
        # The log is kept on the Home shelf as the script ends.
        assert said in log
        assert f"The start-up command ended with exit code {exit_code}." in log
        # The GPU is never deleted by the script itself.
        assert not [call for call in called if "DELETE" in call]


def start_up_run(tmp_path: Path, ends: str) -> tuple[int, list[str], str]:
    """Runs a remake's GPU's start-up command as RunPod would, its work ending as `ends` says. Returns the command's exit
    code, every call it made to `curl`, and the log last kept on the Home shelf."""
    shelf, made = set_made([TINY], source_meetings(), tmp_path)
    runpod = rented_gpus(shelf, [TINY], hears_every_word)
    remake_started(shelf, made, [TINY], tmp_path, runpod)
    (start_up,) = runpod.started_with.values()
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    code = io.BytesIO()
    with tarfile.open(fileobj=code, mode="w:gz") as tar:
        tar.addfile(tarfile.TarInfo("src/code.py"), io.BytesIO(b""))
    (fakes / "code.tar.gz").write_bytes(code.getvalue())
    started, uploaded, working = fakes / "started", fakes / "uploaded", fakes / "working"
    kept = fakes / "kept.log"
    calls = fakes / "calls"
    calls.touch()
    for name, body in {
        # The minute between mid-work uploads: the first passes once the hearing starts, the next outlasts the work, and
        # any still waiting passes once the last log is kept, so none outlives the test.
        "sleep": f"""
            for _ in $(seq 200); do
              if grep -qs "ended with exit code" {kept} || [[ -e {started} && ! -e {uploaded} ]]; then exit; fi
              /bin/sleep 0.05
            done""",
        "uv": "true",
        # The hearing, the work's last step: once the log is uploaded mid-work, it ends as `ends` says, or waits to be
        # told to stop.
        "python3": f"touch {started}; for _ in $(seq 200); do [[ -e {uploaded} ]] && break; /bin/sleep 0.05; done; "
        + f"touch {working}; "
        + {"work fails": "exit 3", "stopped": "/bin/sleep 5"}.get(ends, "exit 0"),
        "curl": f"""
            case "$*" in
              *"-o -"*code.tar.gz) echo fetch >> {calls}; cat {fakes}/code.tar.gz ;;
              *astral.sh*) echo true ;;
              *"-T "*gpu.log)
                if [[ -e {started} && ! -e {working} && "{ends}" == "an upload fails mid-work" ]]; then
                  echo "upload fails" >> {calls}; touch {uploaded}; exit 22
                fi
                echo "log kept" >> {calls}; cp "${{@: -2:1}}" {kept}; touch {uploaded} ;;
              *) echo "curl $*" >> {calls}; exit 2 ;;
            esac""",
    }.items():
        (fakes / name).write_text(f"#!/bin/bash\n{body}\n")
        (fakes / name).chmod(0o755)
    environment = {
        **start_up.environment,
        "RUNPOD_POD_ID": "gpu-1",
        "TIGRIS_HOME_KEY_ID": "id",
        "TIGRIS_HOME_SECRET": "secret",
        "PATH": f"{fakes}:/usr/bin:/bin",
        "TMPDIR": str(tmp_path),
        "HOME": str(tmp_path),
    }
    if ends == "a key missing":
        del environment["TIGRIS_HOME_SECRET"]

    gpu = subprocess.Popen(["bash", "-c", start_up.command], env=environment)
    if ends == "stopped":
        # RunPod stopping the GPU stops the start-up command mid-work.
        deadline = time.monotonic() + 60  # noqa: TID251 - Outside systems are ports, handed in: the real start-up command runs on the machine's clock, so the test must wait on that clock
        while not working.exists() and time.monotonic() < deadline:  # noqa: TID251 - Outside systems are ports, handed in: the real start-up command runs on the machine's clock, so the test must wait on that clock
            time.sleep(0.05)
        gpu.terminate()
    # It ends, rather than waiting forever, as RunPod deletes its GPU only once it does.
    ended_with = gpu.wait(timeout=60)

    return ended_with, calls.read_text().splitlines(), kept.read_text()


def bench_folder_of(ran: Report) -> Path:
    """The Mac's Bench folder the Bench run that `ran` kept its Report in."""
    return ran.folder.parent.parent


def screens_of(ran: Report, clip: str) -> WatchedClip:
    """The Watching file's Test clip the Bench run that `ran` kept of its Test clip `clip`, as Watching reads its newest run."""
    saved = newest_run(bench_folder_of(ran), "english")
    assert saved is not None
    (screens,) = [each for each in saved.clips if each.name == clip]
    return screens


class TestWatching:
    def test_a_bench_run_keeps_each_phones_recording_and_every_message_it_received_with_when_and_its_measures(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [two_clips], tmp_path, rented_gpus(shelf, [two_clips], hears_every_word))
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", SteppedClock())
        clip = a_quick_look(mac, made, [two_clips]).test_clips[TINY.scenario][1]

        ran = bench_run(shelf, made, [two_clips], tmp_path)

        saved = newest_run(bench_folder_of(ran), "english")
        assert saved is not None
        assert [each.name for each in saved.clips] == ["typical-table-1", "typical-table-2"]
        # The Watching file names its run, and is the one file Watching reads.
        assert (saved.branch, saved.language, saved.candidate) == ("try-it", "english", TODAY.name)
        assert saved.started == "1 January 2026 at 00:00 UTC"
        assert sorted(kept.name for kept in ran.folder.iterdir()) == ["results.json", "summary.md", "watching.json"]
        screens = screens_of(ran, "typical-table-2")
        assert screens.scenario == TINY.scenario
        assert [line.speaker for line in screens.answer_key] == [line.speaker for line in clip.answer_key]
        assert [phone.name for phone in screens.phones] == list(clip.phones)
        assert len(screens.measures) == 6
        said = sorted(word.text for line in clip.answer_key for word in line.words)
        for phone, told in zip(screens.phones, ("hosts_phone", "guests_phone"), strict=True):
            recording = Path(phone.recording_file)
            assert recording.name == f"{phone.name}.flac"
            assert recording.exists()
            received = [(each.at, each.message) for each in phone.received]
            assert [at for at, _ in received] == sorted(at for at, _ in received)
            assert received[0][1].kind == told
            lines = {message.id: (at, message) for at, message in received if message.kind == "line_saved"}
            # Every word said is shown in a Saved line, each Saved line arriving after it was said.
            assert sorted(word.text for _, line in lines.values() for word in line.words) == said
            assert all(at >= line.said_at for at, line in lines.values())
            # By its end, the Bench has named each voice after its Answer-key person, and the Phone was told so.
            named = {message.name for _, message in received if message.kind == "voice_named"}
            assert named == {line.speaker for line in clip.answer_key}
        # Its Intestines reach the saved run, in order on the session's clock, each of one of its Phones or of the
        # whole session. The played table's tests check each Moment itself.
        intestines = screens.intestines
        assert {"Hearing", "Lines", "Who said it"} <= {moment.lane for moment in intestines}
        assert {moment.phone for moment in intestines} <= {*clip.phones, None}
        assert [moment.at for moment in intestines] == sorted(moment.at for moment in intestines)
        assert 0 < intestines[-1].at <= TINY.clip_seconds + 1

    def test_a_kept_phone_that_taps_late_on_a_clock_of_its_own_has_its_messages_on_its_recording(
        self, tmp_path: Path
    ) -> None:
        # Phone 2 taps 2 seconds into the 5-second clip, its clock 3 seconds ahead and running 0.2% fast.
        late = replace(
            TINY,
            late_phones_share=1.0,
            late_phones=(1, 1),
            late_by_clip_share=(0.4, 0.4),
            phone_offset_seconds=(3.0, 3.0),
            phone_drift_ppm=(2000.0, 2000.0),
        )
        shelf, made = set_made([late], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [late], tmp_path, rented_gpus(shelf, [late], hears_every_word))
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", SteppedClock())
        clip = a_quick_look(mac, made, [late]).test_clips[TINY.scenario][0]

        first, second = screens_of(bench_run(shelf, made, [late], tmp_path), "typical-table-1").phones

        def on_recording(phone: WatchedPhone, session_seconds: float) -> float:
            start, rate = phone.recording_at_session_start, phone.recording_seconds_per_session_second
            return float(start + rate * session_seconds)

        # Phone 1's Recording is on the session's clock.
        assert on_recording(first, 0.0) == 0.0
        assert on_recording(first, 4.0) == 4.0
        # Phone 2's Recording starts at its tap and ends with the clip, so a message arriving then is heard then.
        assert on_recording(second, 2.0) == pytest.approx(0.0, abs=1e-6)
        assert on_recording(second, 5.0) == pytest.approx(clip.phones["phone-2"].recording.seconds(), abs=1e-3)
        # It was let in before it tapped, so what it was told first comes before its Recording.
        assert on_recording(second, second.received[0].at) < 0

    def test_watching_shows_the_newest_run_of_each_language_a_korean_one_with_each_bubble_and_its_closeness(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()
        bench_folder = tmp_path / "one mac"

        korean = bench_run(
            shelf,
            made,
            [ONE_PERSON],
            tmp_path,
            translator=FakeTranslator(clock, 0.5, in_hangul=True),
            mac_clock=clock,
            bench_folder=bench_folder,
        )
        english = bench_run(shelf, made, [ONE_PERSON], tmp_path, mac_clock=clock, bench_folder=bench_folder)

        # The newest Korean run is older than the newest English one, which Watching passes over for Korean.
        assert english.folder.name > korean.folder.name
        # Watching never reads a results file: they are for agents comparing runs (ADR 144).
        for ran in (korean, english):
            (ran.folder / "results.json").unlink()
        as_heard, translated = newest_run(bench_folder, "english"), newest_run(bench_folder, "korean")
        assert as_heard is not None and translated is not None
        assert as_heard.clips == (screens_of(english, "typical-table-1"),)
        (screens,) = translated.clips
        assert len(screens.measures) == 7
        assert "Translation closeness" in screens.measures[-1]
        # The one person's every word is read in one Korean Bubble, which ends carrying every word the Phone heard.
        said = " ".join(word.text for line in screens.answer_key for word in line.words)
        received = [each.message for each in screens.phones[0].received]
        bubbles = [message for message in received if message.kind == "bubble"]
        assert {bubble.id for bubble in bubbles} == {bubbles[-1].id}
        assert text(bubbles[-1].heard) == said
        assert bubbles[-1].translated
        assert not [letter for letter in text(bubbles[-1].translated) if letter.isascii() and letter.isalpha()]
        # Its Translation lane's Moments reach the saved run, each ask of the translator answered; a run read as heard
        # asks nothing. The played table's tests check each Moment itself.
        translation = [(moment.label, moment.phone) for moment in screens.intestines if moment.lane == "Translation"]
        assert translation
        assert translation == [("asked", None), ("answered", None)] * (len(translation) // 2)
        assert not [moment for moment in as_heard.clips[0].intestines if moment.lane == "Translation"]

    def test_watching_passes_over_a_newer_run_of_a_candidate_build(self, tmp_path: Path) -> None:
        shelf, made = answer_key_heard(tmp_path)
        candidate = CANDIDATES["1b-half"]
        runpod = rented_gpus(shelf, [ONE_PERSON], hears_every_word)
        remaking = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
        renting = a_gpu_renting(runpod)
        to_remake = ToRemake(a_quick_look(remaking, made, [ONE_PERSON]), renting, candidate, BUILDS)
        remake_hearings(remaking, to_remake, a_checkout(tmp_path))
        runpod.boot()
        clock = SteppedClock()
        bench_folder = tmp_path / "one mac"

        today = bench_run(shelf, made, [ONE_PERSON], tmp_path, mac_clock=clock, bench_folder=bench_folder)
        # The candidate's run starts a minute after today's.
        asyncio.run(clock.step(60))
        mac = Mac(shelf, bench_folder, tmp_path / "bench machine", clock)
        to_play = ToPlay(a_quick_look(mac, made, [ONE_PERSON]), AS_HEARD, candidate, BUILDS)
        of_candidate = start_a_bench_run(mac, to_play, a_checkout(tmp_path))

        assert of_candidate.folder.name > today.folder.name
        assert results_of(of_candidate)[0]["candidate"] == "1b-half"
        saved = newest_run(bench_folder, "english")
        assert saved is not None
        assert saved.started == "1 January 2026 at 00:00 UTC"

    def test_watching_passes_over_a_newer_run_kept_before_the_watching_file_changed(self, tmp_path: Path) -> None:
        shelf, made = answer_key_heard(tmp_path)
        clock = SteppedClock()
        bench_folder = tmp_path / "one mac"
        older = bench_run(shelf, made, [ONE_PERSON], tmp_path, mac_clock=clock, bench_folder=bench_folder)
        asyncio.run(clock.step(60))
        newer = bench_run(shelf, made, [ONE_PERSON], tmp_path, mac_clock=clock, bench_folder=bench_folder)
        # The newer run was kept before its Test clips had Intestines, so today's Watching file doesn't fit it.
        kept = json.loads((newer.folder / "watching.json").read_text())
        for clip in kept["clips"]:
            del clip["intestines"]
        (newer.folder / "watching.json").write_text(json.dumps(kept))

        saved = newest_run(bench_folder, "english")

        assert saved is not None
        assert saved.clips == (screens_of(older, "typical-table-1"),)

    def test_watching_with_no_saved_run_of_a_language_shows_none(self, tmp_path: Path) -> None:
        assert newest_run(tmp_path, "korean") is None
