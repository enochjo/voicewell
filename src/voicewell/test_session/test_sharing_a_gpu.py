import asyncio
from collections.abc import Callable, Sequence

import torch

from voicewell.session.ids import AudioKey, PhraseId
from voicewell.session.listener import RATE, Heard, Piece, RecordingId, Streaming, Stretch
from voicewell.session.listener.adapter import GpuListener, LoadedModels
from voicewell.session.listener.gpu_jobs import GpuJobs
from voicewell.session.listener.speech_models import LoadedSpeechModels
from voicewell.session.listener.speech_models.fake import Drafted, FakeSpeechModels
from voicewell.shared.tasks import first_done, started

SAID = "shall we start"
TALKING = PhraseId(1)
HEARD = Stretch(RecordingId(AudioKey("a phone"), 0), Piece(torch.zeros(RATE), 0.0), ())
A_CHANCE_SECONDS = 0.1
LONGER_THAN_ANY_JOB_WAITS_SECONDS = 10.0


class TestWhatAGpuDoesFirst:
    def test_one_that_does_a_job_at_a_time_settles_a_phrase_then_tells_who_talks_then_updates_live_words(self) -> None:
        assert asyncio.run(order_done_while_settling(at_once=1)) == ["settled", "who talks", SAID]

    def test_one_that_does_several_tells_who_talks_and_updates_live_words_while_a_phrase_is_settled(self) -> None:
        assert asyncio.run(order_done_while_settling(at_once=2)) == ["who talks", SAID, "settled"]

    def test_settling_that_takes_long_holds_up_neither_who_talks_nor_live_words_until_it_ends(self) -> None:
        done = asyncio.run(order_done_while_settling(at_once=1, chance_seconds=LONGER_THAN_ANY_JOB_WAITS_SECONDS))
        assert done[-1] == "settled"

    def test_readings_a_caption_waits_for_are_judged_before_live_words_are_updated(self) -> None:
        assert asyncio.run(order_done_while_judging()) == ["judged", SAID]


async def order_done_while_settling(*, at_once: int, chance_seconds: float = A_CHANCE_SECONDS) -> list[str]:
    gpu = SharedGpu(at_once=at_once)
    both = asyncio.gather(started(gpu.updates_live_words()), started(gpu.tells_who_talks()))
    await gpu.lets_it_finish_after_a_chance_for(both, started(gpu.settles()), chance_seconds=chance_seconds)
    return gpu.done


async def order_done_while_judging() -> list[str]:
    gpu = SharedGpu(at_once=1)
    heard = await gpu.listener.settled([HEARD])
    assert heard is not None
    live = started(gpu.updates_live_words())
    await gpu.lets_it_finish_after_a_chance_for(live, started(gpu.judges(heard)), chance_seconds=A_CHANCE_SECONDS)
    return gpu.done


class SharedGpu:
    def __init__(self, *, at_once: int) -> None:
        models = FakeSpeechModels(Drafted(SAID), llm_hears={"eng_Latn": SAID})
        self.begun, self.may_go_on = asyncio.Event(), asyncio.Event()
        self.done = list[str]()
        self._finishing: asyncio.Task[None] | None = None

        def hears_it_said(sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
            return models.encoder(models.sounds * len(sounds))

        words = LoadedSpeechModels(hears_it_said, models.llm, models.letters, does=self._does_once_let, at_once=1)
        loaded = LoadedModels(words, lambda _steps: [], Streaming(160, 48, 1, 1, 0), lambda _speech: torch.ones(2))
        self.listener = GpuListener(loaded, GpuJobs.at_once(at_once))

    async def _does_once_let[A, B](self, work: Callable[[A], B], on: A) -> B:
        if asyncio.current_task() is self._finishing:
            self.begun.set()
            await self.may_go_on.wait()
        return work(on)

    async def lets_it_finish_after_a_chance_for[Done](
        self, others: asyncio.Future[Done], finishing: asyncio.Task[None], *, chance_seconds: float
    ) -> None:
        self._finishing = finishing
        await self.begun.wait()
        await first_done(asyncio.shield(others), asyncio.sleep(chance_seconds))
        self.may_go_on.set()
        await asyncio.gather(others, finishing)

    async def settles(self) -> None:
        assert await self.listener.settled([HEARD]) is not None
        self.done.append("settled")

    async def judges(self, heard: Heard) -> None:
        await heard.judged([SAID], language="eng_Latn")
        self.done.append("judged")

    async def tells_who_talks(self) -> None:
        await self.listener.who_talks([])
        self.done.append("who talks")

    async def updates_live_words(self) -> None:
        self.done.append((await self.listener.live({TALKING: HEARD}))[TALKING].words)
