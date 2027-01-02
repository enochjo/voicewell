import asyncio
from collections.abc import Callable, Sequence

import torch

from voicewell.session.ids import AudioKey, PhraseId
from voicewell.session.listener import RATE, Piece, RecordingId, Streaming, Stretch
from voicewell.session.listener.adapter import GpuListener, LoadedModels
from voicewell.session.listener.speech_models import LoadedSpeechModels
from voicewell.session.listener.speech_models.fake import Drafted, FakeSpeechModels
from voicewell.shared.tasks import first_done, started

SAID = "shall we start"
TALKING = PhraseId(1)
A_CHANCE_SECONDS = 0.2


class TestLiveWordsWhileAPhraseIsSettled:
    def test_they_wait_for_it_on_a_gpu_that_does_one_thing_at_a_time(self) -> None:
        assert asyncio.run(order_written(does_one_thing_at_a_time=True)) == ["settled", SAID]

    def test_they_go_on_on_a_gpu_that_does_several(self) -> None:
        assert asyncio.run(order_written(does_one_thing_at_a_time=False)) == [SAID, "settled"]


async def does[A, B](work: Callable[[A], B], on: A) -> B:
    return await asyncio.to_thread(work, on)


async def order_written(*, does_one_thing_at_a_time: bool) -> list[str]:
    models = FakeSpeechModels(Drafted(SAID), llm_hears={"eng_Latn": SAID})
    begun, may_go_on = asyncio.Event(), asyncio.Event()

    async def does_once_let[A, B](work: Callable[[A], B], on: A) -> B:
        if not begun.is_set():
            begun.set()
            await may_go_on.wait()
        return work(on)

    def hears_it_said(sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        return models.encoder(models.sounds * len(sounds))

    words = LoadedSpeechModels(hears_it_said, models.llm, models.letters, does=does_once_let, at_once=1)
    loaded = LoadedModels(words, lambda _steps: [], Streaming(160, 48, 1, 1, 0), lambda _speech: torch.ones(2))
    listener = GpuListener(loaded, does, does_one_thing_at_a_time=does_one_thing_at_a_time)
    heard = Stretch(RecordingId(AudioKey("a phone"), 0), Piece(torch.zeros(RATE), 0.0), ())

    written = list[str]()

    async def settles_a_phrase() -> None:
        assert await listener.settled([heard]) is not None
        written.append("settled")

    async def writes_live_words() -> None:
        written.append((await listener.live({TALKING: heard}))[TALKING].words)

    settling = started(settles_a_phrase())
    await begun.wait()
    live = started(writes_live_words())
    await first_done(asyncio.shield(live), asyncio.sleep(A_CHANCE_SECONDS))
    may_go_on.set()
    await asyncio.gather(settling, live)
    return written
