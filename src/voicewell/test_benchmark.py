"""The Benchmark, as its owner uses it: scripts/bench's words in, and the runs, the bills and the Viewer out. Each test makes
a tiny Test set of its own, whose right answers can be worked out by hand: people say one word each half second, and what
the models hear of them is written beside it. Everything outside is faked."""

import asyncio
import hashlib
import io
import json
import multiprocessing
import os
import re
import subprocess
import tarfile
import threading
import wave
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any

import httpx2
import numpy as np
import pytest
import soundfile

from voicewell.benchmark.command import Outside, bench
from voicewell.benchmark.mac import Mac, Stopped
from voicewell.benchmark.parts.translation.quality_estimator.fake import FakeQualityEstimator
from voicewell.benchmark.run import PlayedOn
from voicewell.benchmark.stored_outputs.on_the_gpu import HearingOrder, heard_on_the_gpu
from voicewell.benchmark.test_set import ClipPhone, ComposedClip, KeptTestSets, Turn, Word
from voicewell.gpus import SESSIONS, Gpus
from voicewell.gpus.runpod.fake import A_CARD, FakeGpu, FakeRunPod, Trouble
from voicewell.played_table import SimulatedPhone
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.config import SHIPPED_CONFIG
from voicewell.session.hearing.build import BUILDS
from voicewell.session.hearing.listener.fake import WORD_SECONDS, FakeListener, Said, sound_at
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.settings import read_settings

# What a run of these tests reserves of the Mac's memory budget, in MB, for torch: its most resident memory, 782 MB under
# /usr/bin/time -l, less a bare pytest run's 42 MB.
MEMORY_MB = 740

TO_KOREAN = ("translation", "eng_Latn→kor_Hang")
TO_JAPANESE = ("translation", "eng_Latn→jpn_Jpan")
PHONES = ("phone-1", "phone-2")
# What a rented GPU is given to reach the Home shelf with.
SECRETS = {"TIGRIS_HOME_BUCKET": "bucket", "TIGRIS_HOME_KEY_ID": "id", "TIGRIS_HOME_SECRET": "secret"}


@dataclass(frozen=True)
class Line:
    """What `who` says from `at`, in seconds, half a second a word; and, where they differ, what the models hear of it, in
    whose voice, and on which Phones. With nothing `said`, the models hear words nobody said."""

    who: str
    at: float
    said: str
    heard: str | None = None
    voice: str | None = None
    on: tuple[str, ...] = PHONES

    @property
    def as_heard(self) -> Said:
        words = self.said if self.heard is None else self.heard
        # The nearest Phone hears it loudest.
        return Said(self.voice or self.who, self.at, words, {on: 0.2 / 2**far for far, on in enumerate(self.on)})


@dataclass(frozen=True)
class Tiny:
    """A Clip made for a test, and what the models hear of it."""

    clip: ComposedClip
    heard: tuple[Said, ...]


@cache
def talking(name: str, *lines: Line) -> Tiny:
    """A Clip of `lines`, heard by two Phones lying side by side, that ends 4 seconds after the last."""
    heard = tuple(line.as_heard for line in lines)
    moments = np.arange(round((max(each.end for each in heard) + 4) * 48_000)) / 48_000
    turns = []
    for line in (line for line in lines if line.said):
        starts = [(text, line.at + place * WORD_SECONDS) for place, text in enumerate(line.said.split())]
        words = tuple(Word(text, start, start + WORD_SECONDS) for text, start in starts)
        turns.append(Turn(line.who, line.at, words[-1].end_s, words, "eng_Latn"))
    recordings = []
    for phone in PHONES:
        flac = io.BytesIO()
        soundfile.write(flac, sound_at(heard, phone, background=0.0005)(0, moments), 48_000, format="FLAC")
        recordings.append((phone, flac.getvalue()))
    return Tiny(composed(name, turns, recordings), heard)


def silent(name: str, seconds: float) -> Tiny:
    """A Clip of nothing, heard by one Phone: enough where only whether it was heard matters."""
    recording = io.BytesIO()
    with wave.open(recording, "wb") as sound:
        sound.setparams((1, 2, 48_000, 0, "NONE", ""))
        sound.writeframes(bytes(round(seconds * 48_000) * 2))
    return Tiny(composed(name, (), [(PHONES[0], recording.getvalue())]), ())


def silents(count: int) -> list[Tiny]:
    """`count` Clips of nothing, no two alike, clip-1 first."""
    return [silent(f"clip-{number}", 1 + number / 100) for number in range(1, count + 1)]


def composed(name: str, turns: Iterable[Turn], recordings: Iterable[tuple[str, bytes]]) -> ComposedClip:
    phones = tuple(
        (ClipPhone(phone, f"{name}/{phone}.flac", hashlib.sha256(sound).hexdigest(), 0.0, SimulatedPhone()), sound)
        for phone, sound in recordings
    )
    turns = tuple(turns)
    return ComposedClip(name, turns, phones, {turn.speaker: {} for turn in turns}, {}, {})


class Owner:
    """The owner at their Mac, in `folder`, with a Test set of `clips` that no GPU has heard yet, on outside systems all faked."""

    def __init__(self, folder: Path, clips: Sequence[Tiny]) -> None:
        self.clock = SteppedClock()
        self.shelf = FakeHomeShelf(self.clock)
        self.runpod = FakeRunPod(self.clock)
        self.estimator = FakeQualityEstimator()
        # Haiku, as each run reached it, in order.
        self.haiku: list[FakeTranslator] = []
        self.mac = Mac(self.shelf, folder / "benchmark", self.clock)
        self._folder = folder
        self._shown: list[Any] = []
        self.outside = Outside(
            mac=self.mac,
            material=folder / "material",
            translator=lambda entries: self._reached_haiku(FakeTranslator(self.clock, 0, model=entries.model)),
            quality_estimator=self.estimator,
            gpus=lambda: (Gpus(self.runpod, self.clock), SECRETS),
            code=lambda: PlayedOn("abc1234", unsaved_changes=False),
            learned_numbers=folder / "learned_numbers.json",
            show=self._shown.append,
        )
        self._clips: dict[str, Tiny] = {}
        self.test_set_is(clips)

    def _reached_haiku(self, haiku: FakeTranslator) -> FakeTranslator:
        self.haiku.append(haiku)
        return haiku

    def test_set_is(self, clips: Sequence[Tiny]) -> None:
        self._clips = {each.clip.name: each for each in clips}
        self._test_sets("maker").keep("eng_Latn", [each.clip for each in clips], "tiny Clips")

    def _test_sets(self, machine: str) -> KeptTestSets:
        return KeptTestSets(self._folder / "material", self.shelf, self._folder / machine)

    def rents(self) -> list[FakeGpu]:
        """Asks for the Test set's Stored model outputs: the GPUs that rented."""
        before = len(self.runpod.gpus)
        bench(["make-stored-model-outputs", "eng_Latn"], self.outside)
        return self.runpod.gpus[before:]

    def runs_on(self, gpu: FakeGpu, each_clip: timedelta = timedelta(minutes=2)) -> list[str]:
        """Runs what `gpu` was rented to, taking `each_clip` to hear a Clip, until it ends itself: the Clips it heard."""
        heard: list[str] = []
        names = iter(clips_of(gpu))

        def listener() -> FakeListener:
            asyncio.run(self.clock.sleep(each_clip.total_seconds()))
            heard.append(next(names))
            return FakeListener(self._clips[heard[-1]].heard, BUILDS)

        heard_on_the_gpu(read_settings(gpu.settings, HearingOrder), self._test_sets(gpu.id), listener, self.clock)
        assert self.clock.now() < gpu.stop_at, "RunPod stopped it first, and still bills for it"
        self.runpod.exits(gpu)
        return heard

    def run(self, *words: str) -> "Run":
        """The run that scripts/bench `words` kept."""
        before = self.runs()
        bench(words, self.outside)
        (kept,) = self.runs() - before
        # The next starts later.
        asyncio.run(self.clock.sleep(60))
        return Run(self.mac.runs / kept)

    def runs(self) -> set[str]:
        return {run.name for run in self.mac.runs.iterdir()} if self.mac.runs.exists() else set()

    def config(self, **entries: str) -> str:
        """A Config file: the shipped Config but for `entries`."""
        text = SHIPPED_CONFIG.read_text()
        for name, value in entries.items():
            text, found = re.subn(rf"^{name} = .*$", f"{name} = {value}", text, flags=re.MULTILINE)
            assert found == 1, f"the shipped Config holds {name} {found} times"
        file = self._folder / f"{'-'.join(entries)}.toml"
        file.write_text(text)
        return str(file)

    def views(self, run: "Run") -> Callable[[str], bytes]:
        """The Viewer on `run`: what it serves at an address."""
        bench(["view", run.folder.name], self.outside)
        page = self._shown[-1]

        async def got(address: str) -> bytes:
            transport = httpx2.ASGITransport(page)
            async with httpx2.AsyncClient(transport=transport, base_url="http://viewer.test") as browser:
                return (await browser.get(address)).raise_for_status().content

        return lambda address: asyncio.run(got(address))

    def viewed(self, run: "Run") -> dict[str, Any]:
        """All the Viewer's page is given of `run`."""
        viewed: dict[str, Any] = json.loads(self.views(run)("/viewed"))
        return viewed


@dataclass(frozen=True)
class Run:
    """A run kept in `folder`."""

    folder: Path

    @property
    def results(self) -> dict[str, Any]:
        results: dict[str, Any] = json.loads((self.folder / "results.json").read_text())
        return results

    @property
    def comparison(self) -> dict[str, Any]:
        comparison: dict[str, Any] = json.loads((self.folder / "comparison.json").read_text())
        return comparison

    @property
    def conditions(self) -> dict[str, dict[str, Any]]:
        return {each["condition"]: each for each in self.results["conditions"]}


def heard(folder: Path, *clips: Tiny) -> Owner:
    """The owner, each of `clips` heard already."""
    owner = Owner(folder, clips)
    for gpu in owner.rents():
        owner.runs_on(gpu)
    return owner


def clips_of(gpu: FakeGpu) -> list[str]:
    """The Clips `gpu` was rented to hear."""
    names: list[str] = json.loads(gpu.settings["HEARING_CLIPS"])
    return names


# A Clip in which each thing that can go wrong with a word goes wrong once, more than 5 seconds from the next, as scoring
# lines up a word said with one shown up to 5 seconds away. 20 words are said: 12 by Ann, 8 by Bob.
MEETING = talking(
    "meeting",
    Line("ann", 0.5, "apple banana cherry dates"),
    # One word is shown wrong. Bob is far from the second Phone.
    Line("bob", 4.5, "elder figs grape honey", heard="elder figs grape hazel", on=("phone-1",)),
    # Four words that the first Phone doesn't hear.
    Line("ann", 8.5, "iris jam kiwi lemon", on=("phone-2",)),
    Line("ann", 16.5, "rice salt tea umber"),
    # Four words of Bob's, taken for Ann's.
    Line("bob", 24.5, "nut olive peach quince", voice="ann"),
    # Two words that nobody said, in Bob's voice.
    Line("bob", 34.5, "", heard="vine wheat", on=("phone-1",)),
)
# One in which nothing goes wrong, of 10 words.
PLAIN = talking(
    "plain",
    Line("ann", 0.5, "apple banana cherry dates elder figs"),
    Line("bob", 6.5, "grape honey iris jam", on=("phone-1",)),
)
# Ann alone, 12 words, the middle 4 taken for someone else's.
SPLIT = talking(
    "split",
    Line("ann", 0.5, "apple banana cherry dates"),
    Line("ann", 4.5, "elder figs grape honey", voice="bob"),
    Line("ann", 8.5, "iris jam kiwi lemon"),
)
# Two people in clauses, for translating.
CLAUSES = talking(
    "clauses",
    Line("ann", 0.5, "apple banana cherry, dates elder figs grape"),
    Line("bob", 12.5, "quince rice, salt tea umber.", heard="quince rice, salt sea umber."),
)


class TestTheFigures:
    def test_who_said_what_is_scored_as_worked_out_by_hand(self, tmp_path: Path) -> None:
        run = heard(tmp_path, MEETING, PLAIN, SPLIT).run("diarization")

        alone, both = (run.conditions[f"2 speakers heard by {phones}"] for phones in ("1 phone", "2 phones"))
        meeting_alone, meeting = (condition["clips"][0] for condition in (alone, both))
        # Wrong of 20: 1 shown wrong, 2 added, and each of 4 under the wrong Voice twice, as missing from Bob's and added
        # to Ann's. Heard by its first Phone alone, 4 more are missing.
        assert (meeting["Word error rate"], meeting_alone["Word error rate"]) == (11 / 20, 15 / 20)
        assert (meeting["Deletions"], meeting_alone["Deletions"]) == (0, 4 / 20)
        assert (meeting["Insertions"], meeting_alone["Insertions"]) == (2 / 20, 2 / 20)
        # Of 10 s said, Ann's Voice holds all 6 of hers, and either Voice 2 of Bob's 4; alone, 4 of hers.
        assert (meeting["Coverage"], meeting_alone["Coverage"]) == (8 / 10, 6 / 10)
        # Of 11 s shown, 6 in Ann's Voice are hers and 2 in Bob's are his; alone, 4 and 2 of 9.
        assert (meeting["Purity"], meeting_alone["Purity"]) == pytest.approx((8 / 11, 6 / 9), abs=1e-4)
        # Over both Clips each word weighs the same, but each Clip's share of speech does.
        assert both["Word error rate"] == {"pooled": pytest.approx(11 / 30, abs=1e-4)}
        assert both["Coverage"] == {"median": 0.9, "minimum": 0.8}
        assert both["Speaker count error"] == {"speakers": 2, "voices_median": 2, "voices_farthest": 2}

        split = run.conditions["1 speaker heard by 2 phones"]
        assert split["Speaker count error"] == {"speakers": 1, "voices_median": 2, "voices_farthest": 2}
        assert split["Coverage"]["minimum"] == pytest.approx(8 / 12, abs=1e-4)
        assert "Purity" not in split

    def test_translations_are_scored_by_what_the_reader_waited_for_and_read(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        run = owner.run(*TO_KOREAN)

        condition = run.conditions["2 speakers heard by 2 phones"]
        viewed = owner.viewed(run)
        reader = viewed["this_run"]["clips"][1]["reader"]
        # When the last word of each clause was said, and the clause as the reader reads it.
        clauses = {"CHERRY,": 2.0, "GRAPE": 4.0, "RICE,": 13.5, "UMBER.": 15.0}
        waited = sorted(
            next(told["at"] for told in reader if word in told["message"].get("final", ())) - said
            for word, said in clauses.items()
        )
        # Less the 2 seconds each of Haiku's answers takes in a run. A word is heard to end just before it does.
        assert condition["Latency"] == {
            "median": pytest.approx((waited[1] + waited[2]) / 2 - 2, abs=0.05),
            "worst": pytest.approx(waited[3] - 2, abs=0.05),
        }
        # Nothing the reader read was taken back.
        assert condition["Normalized erasure"] == {"median": 0, "worst": 0}
        # Clauses of 3, 4, 2 and 3 words, each shown with its language before it.
        assert condition["Quality estimate"] == {"median": 3.04, "worst": 4.05}
        worst = viewed["worst_estimated"][1]["clauses"]
        assert [each["said"] for each in worst][::3] == ["dates elder figs grape", "quince rice,"]


class TestPayingOnce:
    def test_haiku_is_asked_only_what_no_run_asked_before(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        # It is asked the same, only later, as Ann's and Bob's Bubbles end later.
        patient = owner.config(bubble_pause_seconds="4.5")
        another_model = owner.config(model='"another-haiku"')
        for played in ((), (patient,), (another_model,), ()):
            owner.run(*TO_KOREAN, *played)

        asked = [len(haiku.requests) for haiku in owner.haiku]
        assert asked[0] > 0
        assert asked == [asked[0], 0, asked[0], 0]
        # Nor does the Quality estimator judge a translation twice.
        assert len(owner.estimator.estimated) == len(set(owner.estimator.estimated)) == 4

    def test_a_clip_is_heard_on_a_gpu_once_and_none_is_rented_once_every_clip_is(self, tmp_path: Path) -> None:
        owner = Owner(tmp_path, [PLAIN])
        with pytest.raises(Stopped, match="plain"):
            bench(["diarization"], owner.outside)
        (first,) = owner.rents()
        owner.runs_on(first)

        assert owner.rents() == []
        owner.test_set_is([PLAIN, SPLIT])
        (second,) = owner.rents()
        assert owner.runs_on(second) == ["split"]
        assert owner.rents() == []

    def test_what_gpus_heard_before_is_still_found(self, tmp_path: Path) -> None:
        # Every Clip heard so far is kept by such a name. Made from the models' builds, the Recordings and the layout of
        # what is kept, it changes only when one of those is meant to, as every Clip is then paid for again.
        owner = heard(tmp_path, silent("one-second", 1))

        kept = {name.rpartition("/")[0] for name in owner.shelf.files if name.startswith("stored-model-outputs/")}
        assert kept == {
            "stored-model-outputs/eng_Latn/"
            "38e593d8f592305bdac92f3ef4eebae7c727e18bbe3479f2ab8afed706aaad61/"
            "a4613ed98bd8a7d54d39e03c46c498e55c6a1c409315aae7e1b5dcf81daadf9f"
        }


class TestRentingGpus:
    def test_a_gpu_slower_than_planned_ends_itself_before_runpod_stops_it_and_the_next_hears_the_rest(
        self, tmp_path: Path
    ) -> None:
        owner = Owner(tmp_path, silents(20))
        (slow,) = owner.rents()

        # 11 Clips of 10 minutes fit in 2 hours, less the 5 minutes it takes to end.
        assert owner.runs_on(slow, each_clip=timedelta(minutes=10)) == [f"clip-{n}" for n in range(1, 12)]
        (next_one,) = owner.rents()
        assert clips_of(next_one) == [f"clip-{n}" for n in range(12, 21)]
        owner.runs_on(next_one)
        assert (owner.rents(), owner.runpod.still_rented) == ([], [])

    def test_many_clips_are_shared_out_so_that_each_gpu_has_time_for_its_own(self, tmp_path: Path) -> None:
        owner = Owner(tmp_path, silents(100))

        gpus = owner.rents()

        assert sorted(name for gpu in gpus for name in clips_of(gpu)) == sorted(f"clip-{n}" for n in range(1, 101))
        for gpu in gpus:
            # As measured, 112 seconds a Clip, after up to 15 minutes of starting.
            assert timedelta(minutes=15) + len(clips_of(gpu)) * timedelta(seconds=112) < timedelta(hours=2)
            # The Front desk ends the GPUs it takes for its sessions'.
            assert not gpu.name.startswith(SESSIONS)
        # On a Card a quarter slower than measured, 2 would run past their stop.
        assert len(gpus) == 3

    def test_asked_again_while_its_gpus_still_hear_it_rents_no_more_and_names_them(self, tmp_path: Path) -> None:
        owner = Owner(tmp_path, silents(100))
        session = f"{SESSIONS}1"
        asyncio.run(owner.runpod.rent(session, A_CARD, "", {}, owner.clock.now() + timedelta(hours=2)))
        hearing = owner.rents()
        assert len(hearing) == 3

        said = bench(["make-stored-model-outputs", "eng_Latn"], owner.outside)

        assert all(gpu.name in said for gpu in hearing)
        assert session not in said
        assert [gpu.name for gpu in owner.runpod.still_rented] == [session, *(gpu.name for gpu in hearing)]

    @pytest.mark.parametrize("trouble", [None, Trouble.ANSWER_LOST])
    def test_a_gpu_that_runpod_is_slow_to_own_up_to_is_never_rented_again(
        self, tmp_path: Path, trouble: Trouble | None
    ) -> None:
        owner = Owner(tmp_path, silents(100))
        owner.runpod.trouble = lambda ask: trouble if ask == "rent" else None
        a_minute = timedelta(minutes=1)
        owner.runpod.shows = lambda gpu: gpu if owner.clock.now() - gpu.rented_at >= a_minute else None

        hearing = owner.rents()

        assert sorted(name for gpu in hearing for name in clips_of(gpu)) == sorted(f"clip-{n}" for n in range(1, 101))
        assert owner.rents() == []

    @pytest.mark.parametrize("fails", ["has none free", "rent", "rented"])
    def test_when_no_gpu_can_be_rented_it_says_so_and_the_next_ask_rents_them_all(
        self, tmp_path: Path, fails: str
    ) -> None:
        owner = Owner(tmp_path, silents(100))
        owner.runpod.has_free = lambda _card: fails != "has none free"
        owner.runpod.trouble = lambda ask: Trouble.NOT_REACHED if ask == fails else None

        with pytest.raises(Stopped):
            owner.rents()

        assert owner.runpod.gpus == []
        owner.runpod.has_free, owner.runpod.trouble = lambda _card: True, lambda _ask: None
        assert len(owner.rents()) == 3

    def test_it_waits_for_a_run_already_playing_as_two_at_once_make_the_mac_swap(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, *silents(2))
        playing, done = threading.Event(), threading.Event()

        def a_run() -> bool:
            with owner.mac.turn("another run"):
                playing.set()
                return done.wait(1)

        with ThreadPoolExecutor() as beside:
            run = beside.submit(a_run)
            playing.wait()
            owner.rents()
            done.set()
            done_while_it_played = run.result()

        assert not done_while_it_played

    def test_a_gpu_whose_hearing_hangs_ends_itself_and_keeps_its_log(self, tmp_path: Path) -> None:
        (gpu,) = Owner(tmp_path, silents(1)).rents()
        assert datetime.fromtimestamp(int(gpu.settings["HEARING_STOPPED_AT"]), gpu.stop_at.tzinfo) < gpu.stop_at
        # The machine: what its script runs, but for a real download, install and hearing, and the shelf's folder.
        machine, shelf = tmp_path / "machine", tmp_path / "shelf"
        machine.mkdir()
        shelf.mkdir()
        with tarfile.open(shelf / "code.tar.gz", "w:gz") as code:
            code.addfile(tarfile.TarInfo("src/voicewell/gpus/runpod/install.sh"))
        for program, does in {
            "curl": '[[ $* == *"-T "* ]] && cp "$(sed "s/.*-T \\([^ ]*\\).*/\\1/" <<< "$*")" "${@: -1}" || cat "${@: -1}"',
            "python3": "echo Hearing; exec sleep 30",
            "timeout": 'seconds=$1; shift; "$@" & hung=$!; sleep "$seconds"; kill "$hung"; wait "$hung"',
        }.items():
            (machine / program).write_text(f"#!/bin/bash\n{does}\n")
            (machine / program).chmod(0o755)
        now = int(shelf.stat().st_mtime)
        settings = {**gpu.settings, "RENTAL_FOLDER": f"{shelf}/", "HEARING_STOPPED_AT": str(now + 2)}

        ended = subprocess.run(
            ["bash", "-c", gpu.start_script],
            env={"PATH": f"{machine}:{os.environ['PATH']}", **settings},
            timeout=20,
            check=False,
        )

        assert ended.returncode != 0
        assert "Hearing" in (shelf / gpu.settings["RENTAL_LOG"]).read_text()


class TestAStoppedRun:
    def test_a_run_that_stops_keeps_nothing_but_what_was_paid_for(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        whole = owner.run(*TO_KOREAN, owner.config(model='"another-haiku"'))
        owner.estimator.cannot_load = True
        # Stopped at its end, once Haiku has answered.
        owner.estimator.model = "another estimator"
        with pytest.raises(Stopped):
            bench(TO_KOREAN, owner.outside)

        assert owner.runs() == {whole.folder.name}
        owner.estimator.cannot_load = False
        after = owner.run(*TO_KOREAN)
        assert after.comparison["last_run"]["run"] == whole.folder.name
        assert [len(haiku.requests) > 0 for haiku in owner.haiku] == [True, True, False]

    def test_a_run_killed_part_way_is_never_the_last_run_nor_shown(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        whole, killed = owner.run(*TO_KOREAN), owner.run(*TO_KOREAN)
        # Its comparison is written last.
        (killed.folder / "comparison.json").unlink()

        assert owner.run(*TO_KOREAN).comparison["last_run"]["run"] == whole.folder.name
        with pytest.raises(Stopped):
            owner.viewed(killed)

    def test_a_player_killed_for_want_of_memory_stops_the_run_rather_than_leaving_it_waiting(
        self, tmp_path: Path
    ) -> None:
        owner = heard(tmp_path, CLAUSES)

        class KillsThePlayers(SteppedClock):
            async def sleep(self, seconds: float) -> None:
                for player in multiprocessing.active_children():
                    player.kill()
                await asyncio.sleep(60)

        owner.outside = replace(owner.outside, translator=lambda _entries: FakeTranslator(KillsThePlayers(), 0))
        with pytest.raises(RuntimeError, match="clauses"):
            bench(TO_KOREAN, owner.outside)

        assert owner.runs() == set()

    def test_a_run_plays_to_its_end_though_haiku_answers_after_it_was_given_up(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES, PLAIN)

        class AnswersOnceAskedAgain(SteppedClock):
            """Has each answer wait for the next request, so a Clip's last comes once the next Clip plays."""

            waiting: asyncio.Event | None = None

            async def sleep(self, seconds: float) -> None:
                if self.waiting is not None:
                    self.waiting.set()
                self.waiting = asyncio.Event()
                await self.waiting.wait()

        owner.outside = replace(owner.outside, translator=lambda _entries: FakeTranslator(AnswersOnceAskedAgain(), 0))
        gives_up = owner.config(time_limit_seconds="1.0", players="1", clips_a_player_plays_at_once="1")

        run = owner.run(*TO_KOREAN, gives_up)

        assert run.conditions["2 speakers heard by 2 phones"]["Latency"] == {"median": None, "worst": None}


class TestComparing:
    def test_a_run_is_compared_with_the_last_of_the_same_direction_figure_by_figure(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        # Bubbles that wait 7 seconds for more words are translated later.
        patient = owner.config(bubble_pause_seconds="7.0")
        first = owner.run(*TO_KOREAN)
        slower = owner.run(*TO_KOREAN, patient)
        same = owner.run(*TO_KOREAN, patient)
        japanese = owner.run(*TO_JAPANESE)
        quicker = owner.run(*TO_KOREAN)

        assert first.comparison["last_run"] is japanese.comparison["last_run"] is None
        for run, last in ((slower, first), (same, slower), (quicker, same)):
            assert run.comparison["last_run"]["run"] == last.folder.name
        assert same.comparison["conditions"] == same.comparison["clips"] == []
        for condition in slower.comparison["conditions"]:
            was, now = (run.conditions[condition["condition"]]["Latency"]["worst"] for run in (first, slower))
            assert condition["moved"]["Latency.worst"] == {"last_run": was, "this_run": now}
            # The translations stayed the same.
            assert not any(figure.startswith("Quality estimate") for figure in condition["moved"])
        assert len(slower.comparison["conditions"]) == 2

        # The Viewer marks what moved, and each Error: one word is heard wrong in every run, and the clause that waits is slow.
        for run, latency, wrong, slow in (
            (first, "about the same", "found", None),
            (slower, "worse", "still there", "new"),
            (same, "about the same", "still there", "still there"),
            (quicker, "better", "still there", "fixed"),
        ):
            viewed = owner.viewed(run)
            errors = {each["error"]: each["status"] for each in viewed["errors"]}
            assert {mark["moved"] for mark in viewed["whole_run"] if mark["name"] == "Latency, worst"} == {latency}
            assert (errors["substitution"], errors.get("slow")) == (wrong, slow)


class TestTheViewer:
    def test_it_shows_what_was_said_what_the_phones_showed_and_each_error_where_it_happened(
        self, tmp_path: Path
    ) -> None:
        owner = heard(tmp_path, MEETING, PLAIN)
        run = owner.run("diarization")

        viewed = owner.viewed(run)
        clips = {clip["name"]: clip for clip in viewed["this_run"]["clips"]}
        assert list(clips) == ["meeting, 1 phone", "plain, 1 phone", "meeting, 2 phones", "plain, 2 phones"]
        found = [
            (
                each["place"],
                each["error"],
                each["from_s"],
                each["to_s"],
                *map(words_alone, (each["said"], each["this_run"])),
            )
            for each in viewed["errors"]
        ]
        shown_wrong = ("substitution", 6.0, 6.5, "honey", "hazel")
        missed = ("deletion", 8.5, 10.5, "iris jam kiwi lemon", "")
        taken_for_ann = ("speaker_confusion", 24.5, 26.5, "nut olive peach quince", "nut olive peach quince")
        assert found == [
            *(("meeting, 1 phone", *error) for error in (shown_wrong, missed, taken_for_ann)),
            *(("meeting, 2 phones", *error) for error in (shown_wrong, taken_for_ann)),
        ]

        meeting = clips["meeting, 2 phones"]
        assert [turn["words"][0]["text"] for turn in meeting["reference"]] == ["apple", "elder", "iris", "rice", "nut"]
        for phone, (_, recording) in zip(meeting["phones"], MEETING.clip.phones, strict=True):
            bubbles: dict[int, str] = {}
            for told in (each["message"] for each in phone["received"] if each["message"]["kind"] == "bubble"):
                bubbles[told["id"]] = " ".join(told["final"])
            assert "elder figs grape hazel" in bubbles.values()
            assert owner.views(run)(f"/recordings/meeting, 2 phones/{phone['name']}") == recording
        # Why each line was saved, once it was said.
        saved = [moment for moment in meeting["moments"] if moment["lane"] == "Lines"]
        assert any("vine wheat" in moment["explanation"] and moment["at"] > 35.5 for moment in saved)

    def test_each_error_listed_is_in_a_clip_the_run_played_so_it_opens(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, MEETING, PLAIN, SPLIT)
        assert "voice_split" in {each["error"] for each in owner.viewed(owner.run("diarization"))["errors"]}
        owner.test_set_is([MEETING, PLAIN])

        viewed = owner.viewed(owner.run("diarization"))

        # A Clip no longer played is not one whose Errors were fixed.
        assert {each["place"] for each in viewed["errors"]} == {"meeting, 1 phone", "meeting, 2 phones"}

    def test_a_run_is_shown_though_the_last_was_kept_by_an_older_viewer(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        old, new = owner.run(*TO_KOREAN), owner.run(*TO_KOREAN)
        (old.folder / "viewer.json").write_text('{"clips": [{"title": "clauses"}]}')

        viewed = owner.viewed(new)

        assert viewed["last_run"] is None
        assert len(viewed["this_run"]["clips"]) == 2
        with pytest.raises(Stopped):
            owner.viewed(old)


def words_alone(said: str) -> str:
    """`said` without who said it."""
    return said.rpartition(": ")[2]
