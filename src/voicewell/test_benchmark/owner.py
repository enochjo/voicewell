import asyncio
import hashlib
import io
import json
import re
import wave
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from functools import cache
from pathlib import Path

import httpx2
import numpy as np
import soundfile
from starlette.types import ASGIApp

from voicewell.benchmark.command import Outside, bench
from voicewell.benchmark.machine import Machine
from voicewell.benchmark.parts.translation.quality_estimator.fake import FakeQualityEstimator
from voicewell.benchmark.run import PlayedOn
from voicewell.benchmark.stored_outputs.on_the_gpu import HearingOrder, heard_on_the_gpu
from voicewell.benchmark.stored_outputs.renting_gpus import Renting
from voicewell.benchmark.test_set import ClipPhone, ComposedClip, KeptTestSets, Turn, Word
from voicewell.gpus import Gpus
from voicewell.gpus.runpod.fake import FakeGpu, FakeRunPod
from voicewell.played_table import IN_STEP
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.config import SHIPPED_CONFIG
from voicewell.session.hearing.build import BUILDS
from voicewell.session.hearing.listener.fake import WORD_SECONDS, FakeListener, Said, sound_at
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.settings import read_settings

TO_KOREAN = ("translation", "eng_Latn→kor_Hang")


PHONES = ("phone-1", "phone-2")


_SECRETS: Mapping[str, str] = {
    "TIGRIS_HOME_BUCKET": "bucket",
    "TIGRIS_HOME_KEY_ID": "id",
    "TIGRIS_HOME_SECRET": "secret",
}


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
        (ClipPhone(phone, f"{name}/{phone}.flac", hashlib.sha256(sound).hexdigest(), 0.0, IN_STEP), sound)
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
        self.machine = Machine(self.shelf, folder / "benchmark", self.clock)
        self._folder = folder
        self._shown: list[ASGIApp] = []
        self.outside = Outside(
            machine=self.machine,
            material=folder / "material",
            translator=lambda entries: self._reached_haiku(FakeTranslator(self.clock, 0, model=entries.model)),
            quality_estimator=self.estimator,
            renting=lambda: Renting(Gpus(self.runpod, self.clock), _SECRETS),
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
        self._test_sets("maker").keep("eng_Latn", [each.clip for each in clips], holds="tiny Clips")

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

        heard_on_the_gpu(read_settings(gpu.settings, HearingOrder), self._test_sets(gpu.id), listener, clock=self.clock)
        assert self.clock.now() < gpu.stop_at, "RunPod stopped it first, and still bills for it"
        self.runpod.exits(gpu)
        return heard

    def run(self, *words: str) -> "Run":
        before = self.runs()
        bench(words, self.outside)
        (kept,) = self.runs() - before
        asyncio.run(self.clock.sleep(60))
        return Run(self.machine.runs / kept)

    def runs(self) -> set[str]:
        return {run.name for run in self.machine.runs.iterdir()} if self.machine.runs.exists() else set()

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
        return {each.pop("condition"): Condition(tuple(each.pop("clips")), each) for each in conditions}


@dataclass(frozen=True)
class Condition:
    clips: tuple[Mapping[str, float], ...]
    figures: Mapping[str, Mapping[str, float | None]]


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
