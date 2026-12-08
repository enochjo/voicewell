"""The Bench, from the outside: its commands, on a tiny Test clip set each test makes for itself, with the Home shelf,
RunPod and the clock faked, and the Listener's fake hearing a script the test writes on the GPUs the Bench rents
(ADR 150). It tests what spec #433 lists; the Bench's scores themselves are judged, never tested."""

import asyncio
import io
import json
import re
import tarfile
import tempfile
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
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
    CANDIDATES,
    NOISY_ROOM,
    TALKING_OVER_EACH_OTHER,
    TODAYS_BUBBLE_DIALS,
    TYPICAL_TABLE,
    TODAY,
    Candidate,
    Checkout,
    GpuRenting,
    HearingsRemade,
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
    newest_saved_run,
    bench_run as start_a_bench_run,
)
from voicewell.bubbles.translator import ToTranslate, Translation
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.fake import SteppedClock
from voicewell.hearing import Listener
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.renting import Card
from voicewell.renting.runpod.fake import FakeRunPod

# The Card job.py names, which RunPod offers unless a test says otherwise.
A5000 = Card("NVIDIA RTX A5000", Decimal("0.27"), 24)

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
    return Checkout(folder, lambda _candidate: builds)


def a_bench_folder(tmp_path: Path) -> Path:
    """A Mac's Bench folder of its own for one command: the stepped clock names every run alike, so each gets one."""
    every_run = tmp_path / "bench"
    return every_run / str(len(list(every_run.glob("*"))) if every_run.exists() else 0)


def a_quick_look(mac: Mac, made: str, scenarios: Sequence[Recipe], translated: bool = False) -> QuickLook:
    """A Quick look, translated or not, of the set `made` of `scenarios`, opened on `mac`."""
    return QuickLook(open_test_clip_set(scenarios, made, mac.shelf, mac.local_copies), translated)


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
    intestines: bool = True,
) -> Report:
    """What a Bench run ends in, a Quick look of every Scenario of the set, in the checkout whose Listener's models are
    at `builds`, of `scenarios` in the set `made` on `shelf`, on a Mac of its own, whose clock is `mac_clock` if given;
    translated by `translator`, timed on that clock, if given, as `scripts/bench --translate` translates, its reference
    translations made by `reference`, the translator's fake writing Hangul unless given, or else read as heard. It is
    handed no RunPod. The Mac's Bench folder is `bench_folder` if given. It keeps its Intestines unless `intestines` is
    false, as `--no-intestines` asks."""
    clock = mac_clock or SteppedClock()
    mac = Mac(shelf, bench_folder or a_bench_folder(tmp_path), tmp_path / "bench machine", clock)
    reference = reference or FakeTranslator(clock, 0, in_hangul=True)
    translating = None if translator is None else Translating(translator, clock, TODAYS_BUBBLE_DIALS)
    reading = AS_HEARD if translating is None else TranslatingWithReferences(translating, reference)
    to_play = ToPlay(a_quick_look(mac, made, scenarios, translator is not None), reading, intestines=intestines)
    return start_a_bench_run(mac, to_play, a_checkout(tmp_path, builds))


def results_of(ran: Report) -> tuple[dict[str, Any], str]:
    """The results file and the summary of the Bench run that `ran`."""
    return json.loads((ran.folder / "results.json").read_text()), ran.summary


def hearings_remade(
    shelf: FakeHomeShelf,
    made: str,
    scenarios: Sequence[Recipe],
    tmp_path: Path,
    runpod: FakeRunPod,
) -> HearingsRemade:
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
) -> HearingsRemade:
    """What `scripts/bench remake-hearings` ends in, as `hearings_remade` says, in the checkout whose Listener's models
    are at `builds`, before any GPU it rented has booted."""
    mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
    return remake_hearings(
        mac,
        ToRemake(a_quick_look(mac, made, scenarios), GpuRenting(runpod, {}, "owner@example.com")),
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


def hearing(script: Callable[[Clip], list[Said]]) -> Callable[[Clip, Candidate], Listener]:
    """The Listener's fake of `BUILDS`, hearing each Test clip as `script` has it."""
    return lambda clip, _candidate: FakeListener(script(clip), BUILDS)


hears_every_word = hearing(heard_as_said)


def rented_gpus(
    shelf: FakeHomeShelf,
    scenarios: Sequence[Recipe],
    hears: Callable[[Clip, Candidate], Listener],
) -> FakeRunPod:
    """RunPod offering job.py's Card, on a clock of its own, whose GPUs, once booted, remake the Recorded hearings
    asked for, keeping them on `shelf`, each Test clip of `scenarios` heard by `hears`."""
    runpod = FakeRunPod([A5000], SteppedClock())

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
) -> list[KeptHearing]:
    """Every Recorded hearing kept on `shelf` of the Test clips of `scenarios` in the set `made`, as heard by a
    Listener with models at `BUILDS`, as today's build hears."""
    opened = open_test_clip_set(scenarios, made, shelf, tmp_path / "remaking machine")
    hearings = HearingsShelf(shelf)
    return [
        kept
        for clips in opened.first(max(recipe.clips for recipe in scenarios)).values()
        for clip in clips
        for kept in hearings.kept_of(hearings.way_needed(clip, BUILDS, TODAY))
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
            ToRemake(a_quick_look(mac, made, [typical, noisy]), GpuRenting(runpod, {}, "owner@example.com")),
            a_checkout(tmp_path),
        )
        runpod.boot()
        # The checkout has a change not yet committed.
        checkout = a_checkout(tmp_path)
        (checkout.folder / "src" / "code.py").write_text("# a change not yet committed\n")

        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", SteppedClock())
        looked = start_a_bench_run(
            mac, ToPlay(a_quick_look(mac, made, [typical, noisy]), AS_HEARD, intestines=True), checkout
        )

        assert isinstance(remade, HearingsRemade), remade
        assert remade.said.startswith("3 of the Test clips a Quick look plays have no usable Recorded hearing")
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
        # The wrong-Phone Measure was removed once ADR 120's tuning was finished.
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
        assert remade.said.startswith(f"{missing}\nAsked RunPod for one GPU to remake them")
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
        assert isinstance(first, HearingsRemade), first
        assert first.said.startswith("3 of the Test clips a Quick look plays have no usable Recorded hearing")
        assert isinstance(second, HearingsRemade), second
        assert second.said.startswith("2 of the Test clips a Quick look plays have no usable Recorded hearing")
        assert isinstance(third, HearingsRemade), third
        assert (
            third.said
            == "Every Test clip a Quick look plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n"
        )
        assert list(runpod.started_with) == ["gpu-1", "gpu-2"]
        assert len(hearings_of(shelf, made, [five_clips], tmp_path)) == 3


class TestRemaking:
    def test_a_remake_waits_in_runpods_line_for_the_named_card_returning_at_once_and_hears_once_one_is_free(
        self, tmp_path: Path
    ) -> None:
        two_clips = replace(TINY, clips=2)
        shelf, made = set_made([two_clips], source_meetings(), tmp_path)
        runpod = rented_gpus(shelf, [two_clips], hears_every_word)
        runpod.has_free(A5000, 0)
        mac = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
        secrets = {"HF_TOKEN": "hf-the-secret-token", "TIGRIS_HOME_SECRET": "the-home-shelf-secret"}

        started = remake_hearings(
            mac,
            ToRemake(a_quick_look(mac, made, [two_clips]), GpuRenting(runpod, secrets, "owner@example.com")),
            a_checkout(tmp_path),
        )

        # One request for job.py's Card, waiting 12 hours, its GPU deleting itself an hour after it boots; nothing
        # runs yet, and the remake's code is kept once RunPod accepted.
        (request,) = runpod.queued.values()
        assert (request.card, request.status) == (A5000, "QUEUED")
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
        assert "waiting in line for an NVIDIA RTX A5000 until 2026-01-01 12:00 UTC, at $0.27 an hour" in started.said

        runpod.has_free(A5000, 1)
        runpod.checks_its_queue()
        runpod.boot()

        assert request.status == "DEPLOYED"
        assert list(runpod.running.values()) == [A5000]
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
            ("done", ["fetch", "log kept", "delete 200", "sleeps infinity"], "exit code 0"),
            ("work fails", ["fetch", "log kept", "delete 200", "sleeps infinity"], "exit code 3"),
            (
                "stopped",
                ["fetch", "log kept", "delete 200", "sleeps infinity"],
                "told to stop.\nThe start-up command ended with exit code 143",
            ),
            ("a key missing", ["log kept", "delete 200", "sleeps infinity"], "TIGRIS_HOME_SECRET: unbound"),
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


def start_up_run(tmp_path: Path, ends: str) -> tuple[str, list[str], str]:
    """Runs a remake's GPU's start-up command as RunPod would, its work ending as `ends` says, RunPod confirming its
    deletes. Returns the timer's arming, every other call made, in order, and the log last kept on the Home shelf."""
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
    working = fakes / "working"
    calls = fakes / "calls"
    calls.touch()
    for name, body in {
        "setsid": f'echo "timer: $*" >> {calls}',
        "sleep": f'echo "sleeps $*" >> {calls}',
        "uv": "true",
        # The hearing, the work's last step: it ends as `ends` says, or waits to be told to stop.
        "python3": f"touch {working}; " + {"work fails": "exit 3", "stopped": "/bin/sleep 5"}.get(ends, "exit 0"),
        "curl": f"""
            case "$*" in
              *"-X DELETE"*"https://runpod.fake/pods/gpu-1") echo "delete 200" >> {calls}; echo -n 200 ;;
              *"-o -"*code.tar.gz) echo fetch >> {calls}; cat {fakes}/code.tar.gz ;;
              *astral.sh*) echo true ;;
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
        "HOME": str(tmp_path),
    }
    if ends == "a key missing":
        del environment["TIGRIS_HOME_SECRET"]

    gpu = subprocess.Popen(["bash", "-c", start_up.command], env=environment)
    if ends == "stopped":
        # The timer's delete, or RunPod ending the GPU, stops the start-up command mid-work.
        deadline = time.monotonic() + 60
        while not working.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        gpu.terminate()
    gpu.wait(timeout=60)

    done = calls.read_text().splitlines()
    (timer,) = [call for call in done if call.startswith("timer: ")]
    return timer, [call for call in done if call != timer], (fakes / "kept.log").read_text()


def screens_of(ran: Report, clip: str) -> dict[str, Any]:
    """The screens the Bench run that `ran` kept of its Test clip `clip`, as Watching reads its newest run."""
    saved = newest_saved_run(ran.folder.parent, translated=False)
    assert saved is not None
    (screens,) = [each for each in saved.clips if each["name"] == clip]
    return screens


def cleanup_of(tmp_path: Path, hears: Callable[[Clip, Candidate], Listener], clip_seconds: float) -> list[Any]:
    """The Cleanup lane's moments a Bench run kept of the first Test clip of a tiny set whose clips last `clip_seconds`,
    each heard by `hears`, as Watching reads its newest run."""
    tiny = replace(TINY, clip_seconds=clip_seconds)
    shelf, made = set_made([tiny], source_meetings(), tmp_path)
    hearings_remade(shelf, made, [tiny], tmp_path, rented_gpus(shelf, [tiny], hears))
    intestines = screens_of(bench_run(shelf, made, [tiny], tmp_path), "typical-table-1")["intestines"]
    cleanup = [moment for moment in intestines if moment["lane"] == "Cleanup"]
    return cleanup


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

        saved = newest_saved_run(ran.folder.parent, translated=False)
        assert saved is not None
        assert [each["name"] for each in saved.clips] == ["typical-table-1", "typical-table-2"]
        assert saved.branch == "try-it"
        screens = screens_of(ran, "typical-table-2")
        assert screens["scenario"] == TINY.scenario
        assert [line["speaker"] for line in screens["answer_key"]] == [line.speaker for line in clip.answer_key]
        assert [phone["name"] for phone in screens["phones"]] == list(clip.phones)
        assert len(screens["measures"]) == 6
        said = sorted(word.text for line in clip.answer_key for word in line.words)
        for phone, told in zip(screens["phones"], ("hosts_phone", "guests_phone"), strict=True):
            recording = Path(phone["recording_file"])
            assert recording.name == f"{phone['name']}.flac"
            assert recording.exists()
            received = [(each["at"], each["message"]) for each in phone["received"]]
            assert [at for at, _ in received] == sorted(at for at, _ in received)
            assert received[0][1]["kind"] == told
            lines = {message["id"]: (at, message) for at, message in received if message["kind"] == "line_saved"}
            # Every word said is shown in a Saved line, each Saved line arriving after it was said.
            assert sorted(word for _, line in lines.values() for word in line["words"].split()) == said
            assert all(at >= line["said_at"] for at, line in lines.values())
            # By its end, the Bench has named each voice after its Answer-key person, and the Phone was told so.
            named = {message["name"] for _, message in received if message["kind"] == "voice_named"}
            assert named == {line.speaker for line in clip.answer_key}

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

        first, second = screens_of(bench_run(shelf, made, [late], tmp_path), "typical-table-1")["phones"]

        def on_recording(phone: dict[str, Any], session_seconds: float) -> float:
            start, rate = phone["recording_at_session_start"], phone["recording_seconds_per_session_second"]
            return float(start + rate * session_seconds)

        # Phone 1's Recording is on the session's clock.
        assert on_recording(first, 0.0) == 0.0
        assert on_recording(first, 4.0) == 4.0
        # Phone 2's Recording starts at its tap and ends with the clip, so a message arriving then is heard then.
        assert on_recording(second, 2.0) == pytest.approx(0.0, abs=1e-6)
        assert on_recording(second, 5.0) == pytest.approx(clip.phones["phone-2"].recording.seconds(), abs=1e-3)
        # It was let in before it tapped, so what it was told first comes before its Recording.
        assert on_recording(second, second["received"][0]["at"]) < 0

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

        runs = bench_folder / "runs"
        # The newest Korean run is older than the newest English one, which Watching passes over for Korean.
        assert english.folder.name > korean.folder.name
        as_heard, translated = newest_saved_run(runs, translated=False), newest_saved_run(runs, translated=True)
        assert as_heard is not None and translated is not None
        assert as_heard.clips == [screens_of(english, "typical-table-1")]
        (screens,) = translated.clips
        assert len(screens["measures"]) == 7
        assert "Translation closeness" in screens["measures"][-1]
        # The one person's every word is read in one Korean Bubble, which ends carrying every word the Phone heard.
        said = " ".join(word["text"] for line in screens["answer_key"] for word in line["words"])
        received = [each["message"] for each in screens["phones"][0]["received"]]
        bubbles = [message for message in received if message["kind"] == "bubble"]
        assert {bubble["id"] for bubble in bubbles} == {bubbles[-1]["id"]}
        assert bubbles[-1]["heard"] == said
        assert bubbles[-1]["translated"]
        assert not [letter for letter in bubbles[-1]["translated"] if letter.isascii() and letter.isalpha()]
        # Its Translation lane: each ask of the translator, for the whole session, says what was asked, and each
        # answer comes the fake's 0.5 s later, saying so; a run read as heard asks nothing.
        translation = [moment for moment in screens["intestines"] if moment["lane"] == "Translation"]
        asks = [moment for moment in translation if moment["label"] == "asked"]
        answers = [moment for moment in translation if moment["label"] == "answered"]
        assert asks
        assert len(asks) + len(answers) == len(translation)
        assert {moment["phone"] for moment in translation} == {None}
        for ask, answer in zip(asks, answers, strict=True):
            assert "kor_Hang" in ask["explanation"]
            assert ask["explanation"].split('"')[1] in said
            assert answer["at"] == pytest.approx(ask["at"] + 0.5)
            assert "0.5 s" in answer["explanation"]
        assert said.endswith(asks[-1]["explanation"].split('"')[1])
        assert not [moment for moment in as_heard.clips[0]["intestines"] if moment["lane"] == "Translation"]

    def test_a_bench_runs_no_answer_says_whether_the_translator_timed_out_or_answered_without_a_translation(
        self, tmp_path: Path
    ) -> None:
        shelf, made = answer_key_heard(tmp_path)

        def no_answers(translator: FakeTranslator, run: str) -> list[str]:
            ran = bench_run(shelf, made, [ONE_PERSON], tmp_path / run, translator=translator, mac_clock=clock)
            saved = newest_saved_run(ran.folder.parent, translated=True)
            assert saved is not None
            (screens,) = saved.clips
            return [moment["explanation"] for moment in screens["intestines"] if moment["label"] == "no answer"]

        class FailsAfterTheCheck(FakeTranslator):
            async def translate(self, asked: ToTranslate) -> Translation | None:
                answer = await super().translate(asked)
                self.fails = True
                return answer

        # One answers 3 s after it is asked, past the time limit of 2 s; the other, once past the Bench's first small
        # check, answers at once, with nothing.
        clock = SteppedClock()
        slow = no_answers(FakeTranslator(clock, 3.0), "slow")
        empty = no_answers(FailsAfterTheCheck(clock, 0.0), "failing")

        assert slow
        assert all("timed out at the time limit of 2.0 s" in said for said in slow)
        assert empty
        assert all("the translator gave no translation, within the time limit of 2.0 s" in said for said in empty)

    def test_watching_passes_over_a_newer_run_of_a_candidate_build(self, tmp_path: Path) -> None:
        shelf, made = answer_key_heard(tmp_path)
        candidate = CANDIDATES["1b-half"]
        runpod = rented_gpus(shelf, [ONE_PERSON], hears_every_word)
        remaking = Mac(shelf, a_bench_folder(tmp_path), tmp_path / "bench machine", runpod.clock)
        renting = GpuRenting(runpod, {}, "owner@example.com")
        to_remake = ToRemake(a_quick_look(remaking, made, [ONE_PERSON]), renting, candidate)
        remake_hearings(remaking, to_remake, a_checkout(tmp_path))
        runpod.boot()
        clock = SteppedClock()
        bench_folder = tmp_path / "one mac"

        today = bench_run(shelf, made, [ONE_PERSON], tmp_path, mac_clock=clock, bench_folder=bench_folder)
        # The candidate's run starts a minute after today's.
        asyncio.run(clock.step(60))
        mac = Mac(shelf, bench_folder, tmp_path / "bench machine", clock)
        to_play = ToPlay(a_quick_look(mac, made, [ONE_PERSON]), AS_HEARD, True, candidate)
        of_candidate = start_a_bench_run(mac, to_play, a_checkout(tmp_path))

        assert of_candidate.folder.name > today.folder.name
        assert results_of(of_candidate)[0]["candidate"] == "1b-half"
        saved = newest_saved_run(bench_folder / "runs", translated=False)
        assert saved is not None
        assert saved.started == "1 January 2026 at 00:00 UTC"

    def test_a_bench_run_keeps_a_saved_line_moment_for_each_line_cut_with_why_and_when(self, tmp_path: Path) -> None:
        def ann_pauses_then_bob_talks(clip: Clip) -> list[Said]:
            # Only Phone 1 hears: Ann, then after a 1.3-second pause Ann again, then at once Bob.
            first = dict.fromkeys(list(clip.phones)[:1], 0.1)
            return [
                Said("ann", 0.2, "one two", heard_by=first),
                Said("ann", 2.5, "three", heard_by=first),
                Said("bob", 3.0, "four five", heard_by=first),
            ]

        # Long enough for Bob to be heard well before its end.
        tiny = replace(TINY, clip_seconds=8.0)
        shelf, made = set_made([tiny], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [tiny], tmp_path, rented_gpus(shelf, [tiny], hearing(ann_pauses_then_bob_talks)))

        intestines = screens_of(bench_run(shelf, made, [tiny], tmp_path), "typical-table-1")["intestines"]

        saved = [moment for moment in intestines if moment["label"] == "saved line"]
        assert {(moment["lane"], moment["phone"]) for moment in saved} == {("Lines", "phone-1")}
        by_words = {moment["explanation"].split('"')[1]: moment for moment in saved}
        assert set(by_words) == {"one two", "three", "four five"}
        # "one two" is cut once "three" is heard, 1.3 s after it, at least the pause of 0.7 s; "three" once Bob's
        # "four" is; each after the word that cut it was said, within the 3 s or so Hearing and crediting take.
        assert "pause" in by_words["one two"]["explanation"]
        assert "1.3 s" in by_words["one two"]["explanation"]
        assert "change of speaker" in by_words["three"]["explanation"]
        assert 3.0 < by_words["one two"]["at"] < 6.0
        assert 3.5 < by_words["three"]["at"] < 6.5
        assert by_words["one two"]["at"] <= by_words["three"]["at"] <= by_words["four five"]["at"]

    def test_a_bench_run_keeps_a_correction_pass_re_credit_in_the_cleanup_lane_with_its_room_removed_likeness(
        self, tmp_path: Path
    ) -> None:
        def ann_walks_to_the_far_end(clip: Clip) -> list[Said]:
            # As the session tests' Correction pass has it: Ann's line from the far end, heard only by Phone 2, whose
            # room colours every voice it hears, is shown in a voice of its own, Voice 3, until both rooms can be taken
            # out, once Bob's voice reaches Phone 2 too at 19 s.
            host, guest = list(clip.phones)[:2]
            return [
                Said("ann", 1.0, "so the plan for today is simple", heard_by={host: 0.1}),
                Said("ann", 1.0, "so the plan for today is simple", heard_by={guest: 0.03}, voice_unsure=True),
                Said("ann", 6.0, "first we book the hall", heard_by={host: 0.1}),
                Said("bob", 10.0, "and what about lunch then", heard_by={host: 0.1}),
                Said("ann", 14.0, "then we tell everyone the time", heard_by={guest: 0.1}, voice_unsure=True),
                Said("bob", 19.0, "we could have sandwiches", heard_by={host: 0.1, guest: 0.05}),
                Said("ann", 23.0, "and then we bring the food", heard_by={guest: 0.1}, voice_unsure=True),
            ]

        def hears(clip: Clip, _candidate: Candidate) -> Listener:
            return FakeListener(ann_walks_to_the_far_end(clip), BUILDS, rooms={list(clip.phones)[1]: 0.2})

        cleanup = cleanup_of(tmp_path, hears, clip_seconds=32.0)

        (re_credit,) = [moment for moment in cleanup if moment["label"] == "re-credited"]
        assert re_credit["phone"] == "phone-2"
        explanation = re_credit["explanation"]
        assert '"then we tell everyone the time"' in explanation
        assert "from Voice 3 to Voice 1" in explanation
        assert "with rooms removed" in explanation and "the Room-removed line 0.25" in explanation
        # Once Bob's voice reaches Phone 2 at 19 s and is heard there.
        assert 19.0 < re_credit["at"] < 32.0

    def test_a_bench_run_keeps_two_voices_joined_in_the_cleanup_lane_with_their_likeness(self, tmp_path: Path) -> None:
        def ann_unsure_then_sure(clip: Clip) -> list[Said]:
            # As the session tests' joining has it: two short lines the voiceprint is unsure of start a voice of their
            # own, Voice 1, and her full lines another, Voice 2, until her pooled speech sounds alike.
            heard_by = dict.fromkeys(list(clip.phones)[:2], 0.1)
            return [
                Said("ann", at, words, heard_by=heard_by, voice_unsure=at < 5)
                for at, words in [
                    (1.0, "yes"),
                    (3.5, "mm right"),
                    (8.0, "so the plan for today is simple"),
                    (13.0, "first we book the hall"),
                    (17.5, "then we tell everyone the time"),
                    (22.5, "and then we bring the food"),
                ]
            ]

        cleanup = cleanup_of(tmp_path, hearing(ann_unsure_then_sure), clip_seconds=31.0)

        (joined,) = [moment for moment in cleanup if moment["label"] == "voices joined"]
        assert joined["phone"] is None
        # The voice of her full lines, pooled from fewer turns when it first sounds alike, is joined into the other.
        assert "Voice 2 was joined into Voice 1" in joined["explanation"]
        assert "at least the Joining line 0.42" in joined["explanation"]
        assert 15.0 < joined["at"] < 31.0

    def test_a_bench_run_keeps_a_correction_pass_split_in_the_cleanup_lane_said_as_a_split(
        self, tmp_path: Path
    ) -> None:
        def bob_answers_ann_at_once_by_a_loud_room(clip: Clip) -> list[Said]:
            # Phone 1's room colours its voices so much that Bob, answering Ann there with no pause, is credited to her
            # voice, so one Saved line holds both; Phone 2 hears Bob and Cat apart, so with rooms removed he sounds like
            # himself, and the Correction pass splits the line where the Diarizer marked him start.
            host, guest = list(clip.phones)[:2]
            return [
                Said("bob", 1.0, "good morning to you all", heard_by={guest: 0.1}),
                Said("cat", 4.0, "hello there my friends", heard_by={guest: 0.1}),
                Said("ann", 9.0, "plan for today", heard_by={host: 0.1}),
                Said("bob", 10.5, "and what about lunch then", heard_by={host: 0.1}),
                Said("ann", 16.0, "first we book the hall", heard_by={host: 0.1}),
                Said("bob", 20.0, "we could have sandwiches", heard_by={guest: 0.1}),
            ]

        def hears(clip: Clip, _candidate: Candidate) -> Listener:
            return FakeListener(bob_answers_ann_at_once_by_a_loud_room(clip), BUILDS, rooms={list(clip.phones)[0]: 0.7})

        cleanup = cleanup_of(tmp_path, hears, clip_seconds=30.0)

        (split,) = [moment for moment in cleanup if moment["label"] == "split"]
        assert split["phone"] == "phone-1"
        explanation = split["explanation"]
        assert '"plan for today and what about lunch then", was split at a speaker change into 2 lines' in explanation
        assert '"plan for today" to Voice' in explanation
        assert '"and what about lunch then" to Voice' in explanation
        # The split line is never said as re-credited, only its pieces may be, as later passes decide them.
        re_credited = [moment["explanation"] for moment in cleanup if moment["label"] == "re-credited"]
        assert not [said for said in re_credited if "lunch then" in said and "plan for today" in said]
        assert 13.0 < split["at"] < 30.0

    def test_a_bench_run_keeps_what_each_phone_heard_by_live_line_and_each_word_picked(self, tmp_path: Path) -> None:
        def ann_then_a_word_misheard(clip: Clip) -> list[Said]:
            # Only Phone 1 hears: Ann, then after a pause Ann again, her "house" heard by the speech model as "hause",
            # though it is unsure enough for word statistics to pick "house".
            first = list(clip.phones)[0]
            return [
                Said("ann", 0.2, "one two", heard_by={first: 0.1}),
                Said("ann", 2.5, "the house", heard_by={first: 0.1}, misheard_by={first: "the hause"}, unsure=True),
            ]

        tiny = replace(TINY, clip_seconds=8.0)
        shelf, made = set_made([tiny], source_meetings(), tmp_path)
        hearings_remade(shelf, made, [tiny], tmp_path, rented_gpus(shelf, [tiny], hearing(ann_then_a_word_misheard)))

        intestines = screens_of(bench_run(shelf, made, [tiny], tmp_path), "typical-table-1")["intestines"]

        # "one two" fed one Live line, the one its Saved line replaced; each beat that heard some of it said so.
        saved = next(m for m in intestines if m["label"] == "saved line" and '"one two"' in m["explanation"])
        heard = [moment for moment in intestines if moment["lane"] == "Hearing" and moment["live_line"] is not None]
        assert {moment["phone"] for moment in heard} == {"phone-1"}
        of_one_two = [moment for moment in heard if f"Live line {moment['live_line']}," in saved["explanation"]]
        assert of_one_two
        assert {word for moment in of_one_two for word in moment["label"].split()} == {"one", "two"}
        assert all(moment["at"] <= saved["at"] for moment in of_one_two)
        # The speech model's top guess "hause", 1.0 less likely in log score over a word misheard, so e^-1, 37% sure;
        # word statistics picked "house", a little less likely still.
        [picked] = [moment for moment in intestines if moment["label"].startswith("word picked")]
        assert (picked["lane"], picked["phone"], picked["live_line"]) == ("Hearing", "phone-1", None)
        assert '"house"' in picked["explanation"]
        assert '"hause" (37% sure)' in picked["explanation"]
        assert 3.0 < picked["at"] < 7.0

    def test_a_bench_run_keeps_who_said_it_moments_each_turn_found_credited_and_recognised_with_its_score_and_line(
        self, tmp_path: Path
    ) -> None:
        # The table of four plays, then the same four talk over each other, every word heard on both Phones; the
        # Bench names each voice after its person at the first clip's end, so the second's are recognised.
        shelf, made = set_made([TABLE_OF_FOUR, TALKING], table_of(), tmp_path)
        hearings_remade(
            shelf,
            made,
            [TABLE_OF_FOUR, TALKING],
            tmp_path,
            rented_gpus(shelf, [TABLE_OF_FOUR, TALKING], hears_every_word),
        )

        ran = bench_run(shelf, made, [TABLE_OF_FOUR, TALKING], tmp_path)

        def who_said_it(clip: str) -> list[dict[str, Any]]:
            return [moment for moment in screens_of(ran, clip)["intestines"] if moment["lane"] == "Who said it"]

        first = who_said_it("typical-table-1")
        found = [moment for moment in first if moment["label"] == "turn found"]
        # Each person's turn is found on each Phone, each said once, from its start to its end, once that end is known:
        # when its speaker's next turn starts there, or the Recording ends.
        assert {moment["phone"] for moment in found} == {"phone-1", "phone-2"}
        marked = [
            re.fullmatch(r"The Diarizer marked a turn from (\d+\.\d) s to (\d+\.\d) s\.", m["explanation"])
            for m in found
        ]
        spans = [
            (moment["phone"], float(match[1]), float(match[2]))
            for moment, match in zip(found, marked, strict=True)
            if match
        ]
        assert len(spans) == len(found)
        assert len(set(spans)) == len(spans)
        assert all(start < end <= moment["at"] + 0.05 for (_, start, end), moment in zip(spans, found, strict=True))
        credited = [moment for moment in first if moment["label"].startswith("credited")]
        # Each says which voice: a new one, one a Phone shows, or one no Phone shows yet, by its Temporary voice number.
        assert all(
            re.fullmatch(r"credited to (a new voice|Voice \d|Temporary voice \d+)", moment["label"])
            for moment in credited
        )
        # The first turn credited has no voice to sound like; each person's first turn sounds like nobody before; their
        # turns heard on the other Phone sound like them.
        assert credited[0]["label"] == "credited to a new voice"
        assert re.fullmatch(
            r"The turn from \d+\.\d s to \d+\.\d s was credited to a new voice: there was no voice yet for it to sound "
            r"like\.",
            credited[0]["explanation"],
        )
        new = [moment for moment in credited[1:] if moment["label"] == "credited to a new voice"]
        assert len(new) == 3
        assert all(
            re.fullmatch(
                r"The turn from \d+\.\d s to \d+\.\d s was credited to a new voice: it sounded like no voice, the "
                r"likeliest -?0\.\d\d alike, below the Same-voice line 0\.38\.",
                moment["explanation"],
            )
            for moment in new
        )
        known = [moment for moment in credited if moment["label"] in {f"credited to Voice {n}" for n in (1, 2, 3, 4)}]
        assert known
        assert all(
            re.fullmatch(
                r"The turn from \d+\.\d s to \d+\.\d s was credited to Voice \d: it sounded like it, 0\.\d\d alike, at "
                r"or above the Same-voice line 0\.38\.",
                moment["explanation"],
            )
            for moment in known
        )
        assert all(moment["phone"] in {"phone-1", "phone-2"} for moment in credited)

        recognised = [
            moment for moment in who_said_it("talking-over-each-other-1") if moment["label"].startswith("recognised")
        ]
        assert {moment["label"] for moment in recognised} == {f'recognised as "{name}"' for name in SAID_IN_THE_MEETING}
        assert all(moment["phone"] is None for moment in recognised)
        assert all(
            re.fullmatch(
                r'Voice \d was recognised as the Remembered voice "[a-z]+": 0\.\d\d alike, at or above the Recognising '
                r"line 0\.5\.",
                moment["explanation"],
            )
            for moment in recognised
        )

    def test_a_bench_run_with_no_intestines_keeps_none(self, tmp_path: Path) -> None:
        shelf, made = answer_key_heard(tmp_path)

        ran = bench_run(shelf, made, [ONE_PERSON], tmp_path, intestines=False)

        screens = screens_of(ran, "typical-table-1")
        assert screens["intestines"] is None
        # The phone and the Answer key are kept as ever.
        assert screens["phones"][0]["received"]
        assert screens["answer_key"]

    def test_watching_with_no_saved_run_of_a_language_shows_none(self, tmp_path: Path) -> None:
        assert newest_saved_run(tmp_path / "runs", translated=True) is None
