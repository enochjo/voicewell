import asyncio
import hashlib
import io
import json
import multiprocessing
import re
import wave
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from functools import cache
from pathlib import Path

import httpx2
import numpy as np
import pytest
import soundfile
from starlette.types import ASGIApp

from voicewell.benchmark.command import Outside, bench
from voicewell.benchmark.mac import Mac, Stopped
from voicewell.benchmark.parts.translation.quality_estimator.fake import FakeQualityEstimator
from voicewell.benchmark.run import PlayedOn
from voicewell.benchmark.stored_outputs.on_the_gpu import HearingOrder, heard_on_the_gpu
from voicewell.benchmark.test_set import ClipPhone, ComposedClip, KeptTestSets, Turn, Word
from voicewell.gpus import Gpus
from voicewell.gpus.runpod.fake import FakeGpu, FakeRunPod
from voicewell.played_table import SimulatedPhone
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.config import SHIPPED_CONFIG
from voicewell.session.hearing.build import BUILDS
from voicewell.session.hearing.listener.fake import WORD_SECONDS, FakeListener, Said, sound_at
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.settings import read_settings

MEMORY_MB = 740

TO_KOREAN = ("translation", "eng_Latn→kor_Hang")
TO_JAPANESE = ("translation", "eng_Latn→jpn_Jpan")
PHONES = ("phone-1", "phone-2")
SECRETS = {"TIGRIS_HOME_BUCKET": "bucket", "TIGRIS_HOME_KEY_ID": "id", "TIGRIS_HOME_SECRET": "secret"}


@dataclass(frozen=True)
class Line:
    who: str
    at: float
    said: str
    heard: str | None = None
    voice: str | None = None
    on: tuple[str, ...] = PHONES

    @property
    def as_heard(self) -> Said:
        words = self.said if self.heard is None else self.heard
        return Said(self.voice or self.who, self.at, words, {on: 0.2 / 2**far for far, on in enumerate(self.on)})


@dataclass(frozen=True)
class Tiny:
    clip: ComposedClip
    heard: tuple[Said, ...]


@cache
def talking(name: str, *lines: Line) -> Tiny:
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
    recording = io.BytesIO()
    with wave.open(recording, "wb") as sound:
        sound.setparams((1, 2, 48_000, 0, "NONE", ""))
        sound.writeframes(bytes(round(seconds * 48_000) * 2))
    return Tiny(composed(name, (), [(PHONES[0], recording.getvalue())]), ())


def composed(name: str, turns: Iterable[Turn], recordings: Iterable[tuple[str, bytes]]) -> ComposedClip:
    phones = tuple(
        (ClipPhone(phone, f"{name}/{phone}.flac", hashlib.sha256(sound).hexdigest(), 0.0, SimulatedPhone()), sound)
        for phone, sound in recordings
    )
    turns = tuple(turns)
    return ComposedClip(name, turns, phones, {turn.speaker: {} for turn in turns}, {}, {})


class Owner:
    def __init__(self, folder: Path, clips: Sequence[Tiny]) -> None:
        self.clock = SteppedClock()
        self.shelf = FakeHomeShelf(self.clock)
        self.runpod = FakeRunPod(self.clock)
        self.estimator = FakeQualityEstimator()
        self.haiku: list[FakeTranslator] = []
        self.mac = Mac(self.shelf, folder / "benchmark", self.clock)
        self._folder = folder
        self._shown: list[ASGIApp] = []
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
        self.keeps_test_set(clips)

    def _reached_haiku(self, haiku: FakeTranslator) -> FakeTranslator:
        self.haiku.append(haiku)
        return haiku

    def keeps_test_set(self, clips: Sequence[Tiny]) -> None:
        self._clips = {each.clip.name: each for each in clips}
        self._test_sets("maker").keep("eng_Latn", [each.clip for each in clips], "tiny Clips")

    def _test_sets(self, machine: str) -> KeptTestSets:
        return KeptTestSets(self._folder / "material", self.shelf, self._folder / machine)

    def rents(self) -> list[FakeGpu]:
        before = len(self.runpod.gpus)
        bench(["make-stored-model-outputs", "eng_Latn"], self.outside)
        return self.runpod.gpus[before:]

    def runs_on(self, gpu: FakeGpu, each_clip: timedelta = timedelta(minutes=2)) -> list[str]:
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
        before = self.runs()
        bench(words, self.outside)
        (kept,) = self.runs() - before
        asyncio.run(self.clock.sleep(60))
        return Run(self.mac.runs / kept)

    def runs(self) -> set[str]:
        return {run.name for run in self.mac.runs.iterdir()} if self.mac.runs.exists() else set()

    def config(self, **entries: str) -> str:
        text = SHIPPED_CONFIG.read_text()
        for name, value in entries.items():
            text, found = re.subn(rf"^{name} = .*$", f"{name} = {value}", text, flags=re.MULTILINE)
            assert found == 1, f"the shipped Config holds {name} {found} times"
        file = self._folder / f"{'-'.join(entries)}.toml"
        file.write_text(text)
        return str(file)

    def views(self, run: "Run") -> Callable[[str], bytes]:
        bench(["view", run.folder.name], self.outside)
        page = self._shown[-1]

        async def got(address: str) -> bytes:
            transport = httpx2.ASGITransport(page)
            async with httpx2.AsyncClient(transport=transport, base_url="http://viewer.test") as browser:
                return (await browser.get(address)).raise_for_status().content

        return lambda address: asyncio.run(got(address))

    def viewed(self, run: "Run") -> bytes:
        return self.views(run)("/viewed")


@dataclass(frozen=True)
class Run:
    folder: Path

    @property
    def comparison(self) -> str:
        return (self.folder / "comparison.json").read_text()

    @property
    def last_run(self) -> str | None:
        last_run = json.loads(self.comparison)["last_run"]
        return None if last_run is None else str(last_run["run"])

    @property
    def conditions(self) -> dict[str, "Condition"]:
        conditions = json.loads((self.folder / "results.json").read_text())["conditions"]
        return {each.pop("condition"): Condition(each.pop("clips"), each) for each in conditions}


@dataclass(frozen=True)
class Condition:
    clips: list[dict[str, float]]
    figures: dict[str, dict[str, float | None]]


def heard(folder: Path, *clips: Tiny) -> Owner:
    owner = Owner(folder, clips)
    for gpu in owner.rents():
        owner.runs_on(gpu)
    return owner


def clips_of(gpu: FakeGpu) -> list[str]:
    names: list[str] = json.loads(gpu.settings["HEARING_CLIPS"])
    return names


MEETING = talking(
    "meeting",
    Line("ann", 0.5, "apple banana cherry dates"),
    Line("bob", 4.5, "elder figs grape honey", heard="elder figs grape hazel", on=("phone-1",)),
    Line("ann", 8.5, "iris jam kiwi lemon", on=("phone-2",)),
    Line("ann", 16.5, "rice salt tea umber"),
    Line("bob", 24.5, "nut olive peach quince", voice="ann"),
    Line("bob", 34.5, "", heard="vine wheat", on=("phone-1",)),
)
PLAIN = talking(
    "plain",
    Line("ann", 0.5, "apple banana cherry dates elder figs"),
    Line("bob", 6.5, "grape honey iris jam", on=("phone-1",)),
)
SPLIT = talking(
    "split",
    Line("ann", 0.5, "apple banana cherry dates"),
    Line("ann", 4.5, "elder figs grape honey", voice="bob"),
    Line("ann", 8.5, "iris jam kiwi lemon"),
)
CLAUSES = talking(
    "clauses",
    Line("ann", 0.5, "apple banana cherry, dates elder figs grape"),
    Line("bob", 12.5, "quince rice, salt tea umber.", heard="quince rice, salt sea umber."),
)


class TestTheFigures:
    def test_who_said_what_is_scored_as_worked_out_by_hand(self, tmp_path: Path) -> None:
        run = heard(tmp_path, MEETING, PLAIN, SPLIT).run("diarization")

        alone, both = (run.conditions[f"2 speakers heard by {phones}"] for phones in ("1 phone", "2 phones"))
        meeting_alone, meeting = (condition.clips[0] for condition in (alone, both))
        assert (meeting["Word error rate"], meeting_alone["Word error rate"]) == (11 / 20, 15 / 20)
        assert (meeting["Deletions"], meeting_alone["Deletions"]) == (0, 4 / 20)
        assert (meeting["Insertions"], meeting_alone["Insertions"]) == (2 / 20, 2 / 20)
        assert (meeting["Coverage"], meeting_alone["Coverage"]) == (8 / 10, 6 / 10)
        assert (meeting["Purity"], meeting_alone["Purity"]) == pytest.approx((8 / 11, 6 / 9), abs=1e-4)
        assert both.figures["Word error rate"] == {"pooled": pytest.approx(11 / 30, abs=1e-4)}
        assert both.figures["Coverage"] == {"median": 0.9, "minimum": 0.8}
        assert both.figures["Speaker count error"] == {"speakers": 2, "voices_median": 2, "voices_farthest": 2}

        split = run.conditions["1 speaker heard by 2 phones"].figures
        assert split["Speaker count error"] == {"speakers": 1, "voices_median": 2, "voices_farthest": 2}
        assert split["Coverage"]["minimum"] == pytest.approx(8 / 12, abs=1e-4)
        assert "Purity" not in split

    def test_translations_are_scored_by_what_the_reader_waited_for_and_read(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        run = owner.run(*TO_KOREAN)

        condition = run.conditions["2 speakers heard by 2 phones"].figures
        viewed = json.loads(owner.viewed(run))
        reader = viewed["this_run"]["clips"][1]["reader"]
        clauses = {"CHERRY,": 2.0, "GRAPE": 4.0, "RICE,": 13.5, "UMBER.": 15.0}
        waited = sorted(
            next(told["at"] for told in reader if word in told["message"].get("final", ())) - said
            for word, said in clauses.items()
        )
        assert condition["Latency"] == {
            "median": pytest.approx((waited[1] + waited[2]) / 2 - 2, abs=0.05),
            "worst": pytest.approx(waited[3] - 2, abs=0.05),
        }
        assert condition["Normalized erasure"] == {"median": 0, "worst": 0}
        assert condition["Quality estimate"] == {"median": 3.04, "worst": 4.05}
        worst = viewed["worst_estimated"][1]["clauses"]
        assert [each["said"] for each in worst][::3] == ["dates elder figs grape", "quince rice,"]


class TestPayingOnce:
    def test_haiku_is_asked_only_what_no_run_asked_before(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        patient = owner.config(bubble_pause_seconds="4.5")
        another_model = owner.config(model='"another-haiku"')
        for played in ((), (patient,), (another_model,), ()):
            owner.run(*TO_KOREAN, *played)

        asked = [len(haiku.requests) for haiku in owner.haiku]
        assert asked[0] > 0
        assert asked == [asked[0], 0, asked[0], 0]
        assert len(owner.estimator.estimated) == len(set(owner.estimator.estimated)) == 4

    def test_a_clip_is_heard_on_a_gpu_once_and_none_is_rented_once_every_clip_is(self, tmp_path: Path) -> None:
        owner = Owner(tmp_path, [PLAIN])
        with pytest.raises(Stopped, match="plain"):
            bench(["diarization"], owner.outside)
        (first,) = owner.rents()
        owner.runs_on(first)

        assert owner.rents() == []
        owner.keeps_test_set([PLAIN, SPLIT])
        (second,) = owner.rents()
        assert owner.runs_on(second) == ["split"]
        assert owner.rents() == []

    def test_what_gpus_heard_before_is_still_found(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, silent("one-second", 1))

        kept = {name.rpartition("/")[0] for name in owner.shelf.files if name.startswith("stored-model-outputs/")}
        audio = "38e593d8f592305bdac92f3ef4eebae7c727e18bbe3479f2ab8afed706aaad61"
        way = "a4613ed98bd8a7d54d39e03c46c498e55c6a1c409315aae7e1b5dcf81daadf9f"
        assert kept == {f"stored-model-outputs/eng_Latn/{audio}/{way}"}


class TestAStoppedRun:
    def test_a_run_that_stops_keeps_nothing_but_what_was_paid_for(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        whole = owner.run(*TO_KOREAN, owner.config(model='"another-haiku"'))
        owner.estimator.cannot_load = True
        owner.estimator.model = "another estimator"
        with pytest.raises(Stopped):
            bench(TO_KOREAN, owner.outside)

        assert owner.runs() == {whole.folder.name}
        owner.estimator.cannot_load = False
        after = owner.run(*TO_KOREAN)
        assert after.last_run == whole.folder.name
        assert [len(haiku.requests) > 0 for haiku in owner.haiku] == [True, True, False]

    def test_a_run_killed_part_way_is_never_the_last_run_nor_shown(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        whole, killed = owner.run(*TO_KOREAN), owner.run(*TO_KOREAN)
        (killed.folder / "comparison.json").unlink()

        assert owner.run(*TO_KOREAN).last_run == whole.folder.name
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
            waiting: asyncio.Event | None = None

            async def sleep(self, seconds: float) -> None:
                if self.waiting is not None:
                    self.waiting.set()
                self.waiting = asyncio.Event()
                await self.waiting.wait()

        owner.outside = replace(owner.outside, translator=lambda _entries: FakeTranslator(AnswersOnceAskedAgain(), 0))
        gives_up = owner.config(time_limit_seconds="1.0", players="1", clips_a_player_plays_at_once="1")

        run = owner.run(*TO_KOREAN, gives_up)

        assert run.conditions["2 speakers heard by 2 phones"].figures["Latency"] == {"median": None, "worst": None}


class TestComparing:
    def test_a_run_is_compared_with_the_last_of_the_same_direction_figure_by_figure(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, CLAUSES)
        patient = owner.config(bubble_pause_seconds="7.0")
        first = owner.run(*TO_KOREAN)
        slower = owner.run(*TO_KOREAN, patient)
        same = owner.run(*TO_KOREAN, patient)
        japanese = owner.run(*TO_JAPANESE)
        quicker = owner.run(*TO_KOREAN)

        assert first.last_run is japanese.last_run is None
        for run, last in ((slower, first), (same, slower), (quicker, same)):
            assert run.last_run == last.folder.name
        nothing_moved, moved = json.loads(same.comparison), json.loads(slower.comparison)["conditions"]
        assert nothing_moved["conditions"] == nothing_moved["clips"] == []
        for condition in moved:
            was, now = (run.conditions[condition["condition"]].figures["Latency"]["worst"] for run in (first, slower))
            assert condition["moved"]["Latency.worst"] == {"last_run": was, "this_run": now}
            assert not any(figure.startswith("Quality estimate") for figure in condition["moved"])
        assert len(moved) == 2

        for run, latency, wrong, slow in (
            (first, "about the same", "found", None),
            (slower, "worse", "still there", "new"),
            (same, "about the same", "still there", "still there"),
            (quicker, "better", "still there", "fixed"),
        ):
            viewed = json.loads(owner.viewed(run))
            errors = {each["error"]: each["status"] for each in viewed["errors"]}
            assert {mark["moved"] for mark in viewed["whole_run"] if mark["name"] == "Latency, worst"} == {latency}
            assert (errors["substitution"], errors.get("slow")) == (wrong, slow)
