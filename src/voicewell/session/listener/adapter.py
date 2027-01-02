from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import torch

from voicewell.session.ids import PhraseId
from voicewell.session.listener import RATE, DiarizerStep, HeardAs, HeardLive, Streaming, Stretch
from voicewell.session.listener.diarizer import Diarizer
from voicewell.session.listener.gpu import Gpu, has_to_fit
from voicewell.session.listener.gpu_jobs import GpuJobs, Job
from voicewell.session.listener.speech_models import LoadedSpeechModels, WordsHeard, load_speech_models
from voicewell.shared.clock import Clock
from voicewell.shared.gpu_steps import say_loaded
from voicewell.shared.languages import SpokenLanguage
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.voiceprint_file import voiceprint_file

_LOUDEST = 0.5
_GUESSES_WHO_BY_SECONDS = 4


def load_listener(speech_models: SpeechModels, gpu: Gpu, clock: Clock) -> "GpuListener":
    torch.set_num_threads(gpu.cpu_threads)
    with has_to_fit():
        diarizer = Diarizer(gpu.diarizer, remembering=gpu.remembering)
        voiceprint = gpu.voiceprint(voiceprint_file())
        words = load_speech_models(
            speech_models.downloads_for(gpu.maker), gpu.jobs.does, encoder=gpu.encoder, llm=gpu.llm, at_once=gpu.at_once
        )
    say_loaded(clock.now())
    models = LoadedModels(words, diarizer, diarizer.streaming, voiceprint)
    return GpuListener(models, gpu.jobs)


@dataclass(frozen=True)
class LoadedModels:
    words: LoadedSpeechModels
    diarizer: Callable[[Sequence[DiarizerStep]], list[torch.Tensor]]
    streaming: Streaming
    voiceprint: Callable[[torch.Tensor], torch.Tensor]


class GpuListener:
    def __init__(self, models: LoadedModels, jobs: GpuJobs) -> None:
        self._models = models
        self._jobs = jobs

    @property
    def streaming(self) -> Streaming:
        return self._models.streaming

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        async with self._jobs.in_turn(Job.TELL_WHO_TALKS):
            return await self._jobs.does(self._models.diarizer, steps)

    async def live(self, talking: Mapping[PhraseId, Stretch]) -> Mapping[PhraseId, HeardLive]:
        async with self._jobs.in_turn(Job.UPDATE_LIVE_WORDS):
            sounds = {phrase: _as_loud(stretch.whole.samples) for phrase, stretch in talking.items()}
            return {
                phrase: HeardLive(
                    words,
                    await self._jobs.does(
                        self._how_it_sounds, [talking[phrase].voice[-_GUESSES_WHO_BY_SECONDS * RATE :]]
                    ),
                )
                for phrase, words in (await self._models.words.live(sounds)).items()
                if words
            }

    async def settled(self, clearest_first: Sequence[Stretch]) -> "_HeardOnTheGpu | None":
        async with self._jobs.in_turn(Job.FINISH_WHAT_WAS_SAID):
            words = await self._models.words.settled([_as_loud(stretch.whole.samples) for stretch in clearest_first])
            if words is None:
                return None
            voices = [stretch.voice for stretch in clearest_first]
            return _HeardOnTheGpu(words, await self._jobs.does(self._how_it_sounds, voices), self._jobs)

    def _how_it_sounds(self, through_each: Sequence[torch.Tensor]) -> tuple[float, ...]:
        voices = [self._models.voiceprint(_as_loud(voice)) for voice in through_each]
        voice = torch.nn.functional.normalize(torch.stack(voices), dim=1).mean(dim=0)
        return tuple(voice.tolist())


@dataclass(frozen=True)
class _HeardOnTheGpu:
    words: WordsHeard
    voiceprint: tuple[float, ...]
    jobs: GpuJobs

    @property
    def hearings(self) -> Sequence[HeardAs]:
        return self.words.hearings

    async def judged(self, readings: Sequence[str], *, language: SpokenLanguage) -> Sequence[HeardAs]:
        async with self.jobs.in_turn(Job.FINISH_WHAT_WAS_SAID):
            return await self.words.judged([(language, words) for words in readings])


def _as_loud(samples: torch.Tensor) -> torch.Tensor:
    return samples / samples.abs().max().clamp(min=1e-6) * _LOUDEST
