import asyncio
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

import torch

from voicewell.session.ids import PhraseId
from voicewell.session.listener import RATE, DiarizerStep, HeardAs, HeardLive, Streaming, Stretch
from voicewell.session.listener.diarizer import Diarizer
from voicewell.session.listener.gpu import gpu_here, has_to_fit
from voicewell.session.listener.speech_models import Does, LoadedSpeechModels, WordsHeard, load_speech_models
from voicewell.shared.clock import Clock
from voicewell.shared.gpu_steps import say_loaded
from voicewell.shared.languages import SpokenLanguage
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.voiceprints import voiceprint_file

_LOUDEST = 0.5
_GUESSES_WHO_BY_SECONDS = 4


def load_listener(speech_models: SpeechModels, precision: Precision, clock: Clock) -> "GpuListener":
    gpu = gpu_here(precision)
    torch.set_num_threads(gpu.cores)
    with has_to_fit():
        words = load_speech_models(speech_models, gpu.does, maker=gpu.maker, encoder=gpu.encoder, llm=gpu.llm)
        diarizer = Diarizer(gpu.diarizer, remembering=gpu.remembering)
        voiceprint = gpu.voiceprint(voiceprint_file())
    say_loaded(clock.now())
    models = LoadedModels(words, diarizer, diarizer.streaming, voiceprint)
    return GpuListener(models, gpu.does, does_one_thing_at_a_time=gpu.does_one_thing_at_a_time)


@dataclass(frozen=True)
class LoadedModels:
    words: LoadedSpeechModels
    diarizer: Callable[[Sequence[DiarizerStep]], list[torch.Tensor]]
    streaming: Streaming
    voiceprint: Callable[[torch.Tensor], torch.Tensor]


class GpuListener:
    def __init__(self, models: LoadedModels, does: Does, *, does_one_thing_at_a_time: bool) -> None:
        self._models = models
        self._does = does
        self._does_one_thing_at_a_time = does_one_thing_at_a_time
        self._captions = _CaptionsBeingFinished()

    @property
    def streaming(self) -> Streaming:
        return self._models.streaming

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        return await self._does(self._models.diarizer, steps)

    async def live(self, talking: Mapping[PhraseId, Stretch]) -> Mapping[PhraseId, HeardLive]:
        if self._does_one_thing_at_a_time:
            await self._captions.none_left.wait()
        sounds = {phrase: _as_loud(stretch.whole.samples) for phrase, stretch in talking.items()}
        return {
            phrase: HeardLive(
                words,
                await self._does(self._how_it_sounds, [talking[phrase].voice[-_GUESSES_WHO_BY_SECONDS * RATE :]]),
            )
            for phrase, words in (await self._does(self._models.words.live, sounds)).items()
            if words
        }

    async def settled(self, clearest_first: Sequence[Stretch]) -> "_HeardOnTheGpu | None":
        with self._captions.one_more():
            words = await self._models.words.settled([_as_loud(stretch.whole.samples) for stretch in clearest_first])
            if words is None:
                return None
            voices = [stretch.voice for stretch in clearest_first]
            return _HeardOnTheGpu(words, await self._does(self._how_it_sounds, voices))

    def _how_it_sounds(self, through_each: Sequence[torch.Tensor]) -> tuple[float, ...]:
        voices = [self._models.voiceprint(_as_loud(voice)) for voice in through_each]
        voice = torch.nn.functional.normalize(torch.stack(voices), dim=1).mean(dim=0)
        return tuple(voice.tolist())


class _CaptionsBeingFinished:
    def __init__(self) -> None:
        self.none_left = asyncio.Event()
        self.none_left.set()
        self._count = 0

    @contextmanager
    def one_more(self) -> Generator[None]:
        self._count += 1
        self.none_left.clear()
        try:
            yield
        finally:
            self._count -= 1
            if not self._count:
                self.none_left.set()


@dataclass(frozen=True)
class _HeardOnTheGpu:
    words: WordsHeard
    voiceprint: tuple[float, ...]

    @property
    def hearings(self) -> Sequence[HeardAs]:
        return self.words.hearings

    async def judged(self, readings: Sequence[str], *, language: SpokenLanguage) -> Sequence[HeardAs]:
        return await self.words.judged([(language, words) for words in readings])


def _as_loud(samples: torch.Tensor) -> torch.Tensor:
    return samples / samples.abs().max().clamp(min=1e-6) * _LOUDEST
