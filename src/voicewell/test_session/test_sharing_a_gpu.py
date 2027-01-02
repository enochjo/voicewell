import asyncio
from collections.abc import Callable, Coroutine, Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
import torch
from searched import met_in, seeds

from voicewell.session.ids import AudioKey, PhraseId
from voicewell.session.listener import RATE, Heard, Piece, RecordingId, Streaming, Stretch
from voicewell.session.listener.adapter import GpuListener, LoadedModels
from voicewell.session.listener.gpu_jobs import GpuJobs, GpuThreads, Job
from voicewell.session.listener.speech_models import LoadedSpeechModels
from voicewell.session.listener.speech_models.fake import Drafted, FakeSpeechModels
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.tasks import started, stopped

SAID = "shall we start"
HEARD = Stretch(RecordingId(AudioKey("a phone"), 0), Piece(torch.zeros(RATE), 0.0), ())
A_FAST_STEP_SECONDS = 0.01
A_SLOW_STEP_SECONDS = 0.2
WAITS_AT_MOST_SECONDS = 0.5
A_ROUNDING_SECONDS = 1e-6

type Wait = Literal[
    "a job waits for a more important one",
    "a job has waited long enough",
    "a job is given up as it waits",
    "a job is given up during a step",
]


class TestWhatAGpuDoesFirst:
    def test_one_that_does_a_step_at_a_time_settles_a_phrase_then_tells_who_talks_then_updates_live_words(self) -> None:
        gpu = SharedGpu(at_once=1)
        assert gpu.did(gpu.updates_live_words(), gpu.tells_who_talks(), gpu.settles()) == [
            "settled",
            "who talks",
            "live words",
        ]

    def test_one_that_does_two_tells_who_talks_and_updates_live_words_while_a_phrase_is_settled(self) -> None:
        gpu = SharedGpu(at_once=2)
        assert gpu.did(gpu.updates_live_words(), gpu.tells_who_talks(), gpu.settles()) == [
            "who talks",
            "live words",
            "settled",
        ]

    def test_settling_that_takes_long_holds_up_neither_who_talks_nor_live_words_until_it_ends(self) -> None:
        gpu = SharedGpu(at_once=1, step_seconds=A_SLOW_STEP_SECONDS)
        assert gpu.did(gpu.updates_live_words(), gpu.tells_who_talks(), gpu.settles())[-1] == "settled"

    def test_a_phrase_that_ends_while_live_words_are_updated_is_settled_before_the_rest_of_them(self) -> None:
        gpu = SharedGpu(at_once=1)

        async def settles_a_step_later() -> None:
            await gpu.clock.sleep(A_FAST_STEP_SECONDS / 2)
            await gpu.settles()

        assert gpu.did(gpu.updates_live_words(), settles_a_step_later()) == ["settled", "live words"]

    def test_readings_a_caption_waits_for_are_judged_before_live_words_are_updated(self) -> None:
        gpu = SharedGpu(at_once=1)

        async def settles_then_judges_while_live_words_wait() -> None:
            heard = await gpu.listener.settled([HEARD])
            assert heard is not None
            await asyncio.gather(gpu.updates_live_words(), gpu.judges(heard))

        assert gpu.did(settles_then_judges_while_live_words_wait()) == ["judged", "live words"]

    def test_in_any_order_of_events_every_job_is_done_and_none_goes_ahead_of_a_more_important_one_too_soon(
        self,
    ) -> None:
        assert met_in(seeds(60, nightly=3000), lambda seed: BusyGpu(seed).waits_met()) == {
            "a job waits for a more important one",
            "a job has waited long enough",
            "a job is given up as it waits",
            "a job is given up during a step",
        }


@dataclass(frozen=True)
class MadeUpJob:
    job: Job
    asked_at: float
    steps: Sequence[float]
    given_up_after: float | None


@dataclass(frozen=True)
class MadeUpStep:
    of: MadeUpJob
    seconds: float


class BusyGpu:
    def __init__(self, seed: int) -> None:
        lots = np.random.default_rng(seed)
        self._clock = SteppedClock()
        self._at_once = int(lots.integers(1, 3))
        self._jobs = GpuJobs(GpuThreads(self._at_once, self._does), self._clock)
        self._asked = [
            MadeUpJob(
                Job(int(lots.integers(1, 4))),
                round(float(lots.uniform(0, 2)), 3),
                [round(float(lots.uniform(0.01, 0.2)), 3) for _ in range(lots.integers(1, 8))],
                round(float(lots.uniform(0, 0.6)), 3) if lots.random() < 1 / 4 else None,
            )
            for _ in range(8)
        ]
        self._waiting = list[MadeUpJob]()
        self._under_way = list[MadeUpJob]()
        self._met = set[Wait]()

    def waits_met(self) -> Iterator[Wait]:
        asyncio.run(self._all_are_done(), loop_factory=SettlingLoop)
        assert not self._waiting
        yield from self._met

    async def _all_are_done(self) -> None:
        await self._clock.run_until(asyncio.gather(*map(self._is_done_or_given_up, self._asked)))

    async def _is_done_or_given_up(self, asked: MadeUpJob) -> None:
        await self._clock.sleep(asked.asked_at)
        doing = started(self._is_done(asked))
        if asked.given_up_after is not None:
            await self._clock.sleep(asked.given_up_after)
            if not doing.done():
                during = asked in self._under_way
                self._met.add("a job is given up during a step" if during else "a job is given up as it waits")
            await stopped([doing])
        else:
            await doing

    async def _is_done(self, asked: MadeUpJob) -> None:
        does = self._jobs.one(asked.job)
        for seconds in asked.steps:
            self._waiting.append(asked)
            try:
                await does(lambda _step: None, MadeUpStep(asked, seconds))
            finally:
                if asked in self._waiting:
                    self._waiting.remove(asked)

    async def _does[A, B](self, work: Callable[[A], B], on: A) -> B:
        assert isinstance(on, MadeUpStep)
        self._waiting.remove(on.of)
        self._goes_ahead_of(self._waiting, on.of)
        self._under_way.append(on.of)
        assert len(self._under_way) <= self._at_once
        try:
            await self._clock.sleep(on.seconds)
            return work(on)
        finally:
            self._under_way.remove(on.of)

    def _goes_ahead_of(self, others: Sequence[MadeUpJob], asked: MadeUpJob) -> None:
        if any(other.job > asked.job for other in others):
            self._met.add("a job waits for a more important one")
        if any(other.job < asked.job for other in others):
            assert self._clock.elapsed() - asked.asked_at >= WAITS_AT_MOST_SECONDS - A_ROUNDING_SECONDS
            self._met.add("a job has waited long enough")


class SharedGpu:
    def __init__(self, *, at_once: int, step_seconds: float = A_FAST_STEP_SECONDS) -> None:
        models = FakeSpeechModels(Drafted(SAID), llm_hears={"eng_Latn": SAID})
        self.clock = SteppedClock()
        self._step_seconds = step_seconds
        self._done = list[str]()

        def hears_it_said(sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
            return models.encoder(models.sounds * len(sounds))

        words = LoadedSpeechModels(hears_it_said, models.llm, models.letters, at_once=1)
        loaded = LoadedModels(words, lambda _steps: [], Streaming(160, 48, 1, 1, 0), lambda _speech: torch.ones(2))
        self.listener = GpuListener(loaded, GpuJobs(GpuThreads(at_once, self._does), self.clock))

    async def _does[A, B](self, work: Callable[[A], B], on: A) -> B:
        await self.clock.sleep(self._step_seconds)
        return work(on)

    def did(self, *jobs: Coroutine[object, object, None]) -> Sequence[str]:
        async def all_of_them() -> None:
            await self.clock.run_until(asyncio.gather(*jobs))

        asyncio.run(all_of_them(), loop_factory=SettlingLoop)
        return self._done

    async def settles(self) -> None:
        assert await self.listener.settled([HEARD]) is not None
        self._done.append("settled")

    async def judges(self, heard: Heard) -> None:
        await heard.judged([SAID], language="eng_Latn")
        self._done.append("judged")

    async def tells_who_talks(self) -> None:
        await self.listener.who_talks([])
        self._done.append("who talks")

    async def updates_live_words(self) -> None:
        assert await self.listener.live({PhraseId(1): HEARD})
        self._done.append("live words")
