import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import torch

from voicewell.session.ids import PhraseId
from voicewell.session.listener import RATE, DiarizerStep, HeardAs, HeardLive, Streaming, Stretch
from voicewell.session.listener.diarizer import Diarizer
from voicewell.session.listener.gpu import Gpu, has_to_fit
from voicewell.session.listener.speech_models import WordsHeard, load_speech_models
from voicewell.shared.clock import Clock
from voicewell.shared.gpu_steps import say_loaded
from voicewell.shared.languages import SpokenLanguage
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.voiceprints import VoiceprintModel

_LOUDEST = 0.5
_GUESSES_WHO_BY_SECONDS = 4


class GpuListener:
    def __init__(self, speech_models: SpeechModels, gpu: Gpu, clock: Clock) -> None:
        self._gpu = gpu
        torch.set_num_threads(self._gpu.cpu_threads)
        with has_to_fit():
            self._words = load_speech_models(
                speech_models.downloads_for(self._gpu.maker),
                self._gpu.does,
                encoder=self._gpu.encoder,
                llm=self._gpu.llm,
                at_once=self._gpu.at_once,
            )
            self._diarizer = Diarizer(self._gpu.diarizer, self._gpu.voices_on)
            self._voiceprint = VoiceprintModel(self._gpu.voices_on)
        say_loaded(clock.now())

    @property
    def streaming(self) -> Streaming:
        return self._diarizer.streaming

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        return await asyncio.to_thread(self._diarizer, steps)

    async def live(self, talking: Mapping[PhraseId, Stretch]) -> Mapping[PhraseId, HeardLive]:
        sounds = {phrase: _as_loud(stretch.whole.samples) for phrase, stretch in talking.items()}
        return {
            phrase: HeardLive(
                words,
                await asyncio.to_thread(
                    self._how_it_sounds, [talking[phrase].voice[-_GUESSES_WHO_BY_SECONDS * RATE :]]
                ),
            )
            for phrase, words in (await self._gpu.does(self._words.live, sounds)).items()
            if words
        }

    async def settled(self, clearest_first: Sequence[Stretch]) -> "_HeardOnTheGpu | None":
        words = await self._words.settled([_as_loud(stretch.whole.samples) for stretch in clearest_first])
        if words is None:
            return None
        return _HeardOnTheGpu(
            words, await asyncio.to_thread(self._how_it_sounds, [stretch.voice for stretch in clearest_first])
        )

    @torch.inference_mode()
    def _how_it_sounds(self, through_each: Sequence[torch.Tensor]) -> tuple[float, ...]:
        voices = [self._voiceprint(_as_loud(voice).to(self._gpu.voices_on)) for voice in through_each]
        voice = torch.nn.functional.normalize(torch.stack(voices), dim=1).mean(dim=0)
        return tuple(voice.tolist())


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
