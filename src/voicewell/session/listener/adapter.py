import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

import torch

from voicewell.session.listener import DiarizerStep, HeardAs, HeardLive, Streaming, Stretch
from voicewell.session.listener.diarizer import Diarizer
from voicewell.session.listener.gpu import Gpu, gpu_here, has_to_fit
from voicewell.session.listener.speech_models import WordsHeard, load_speech_models
from voicewell.shared.languages import LanguageCode
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.voiceprints import VoiceprintModel

_LOUDEST = 0.5


class GpuListener:
    def __init__(self, speech_models: SpeechModels, precision: Precision) -> None:
        self._gpu = gpu_here(precision)
        torch.set_num_threads(self._gpu.cores)
        with has_to_fit():
            self._words = load_speech_models(speech_models, encoder=self._gpu.encoder, llm=self._gpu.llm)
            self._diarizer = Diarizer(self._gpu.diarizer, self._gpu.others_on)
            self._voiceprint = VoiceprintModel(self._gpu.others_on)

    @property
    def streaming(self) -> Streaming:
        return self._diarizer.streaming

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        return await asyncio.to_thread(self._diarizer, steps)

    async def live(self, stretches: Sequence[Stretch]) -> list[HeardLive | None]:
        return await self._gpu.does(self._live, stretches)

    async def settled(self, clearest_first: Sequence[Stretch]) -> "_HeardOnTheGpu | None":
        return await self._gpu.does(self._settled, clearest_first)

    @torch.inference_mode()
    def _live(self, stretches: Sequence[Stretch]) -> list[HeardLive | None]:
        written = self._words.live([_as_loud(stretch.whole.samples) for stretch in stretches])
        return [
            HeardLive(words, self._how_it_sounds([stretch])) if words else None
            for words, stretch in zip(written, stretches, strict=True)
        ]

    @torch.inference_mode()
    def _settled(self, clearest_first: Sequence[Stretch]) -> "_HeardOnTheGpu | None":
        words = self._words.settled([_as_loud(stretch.whole.samples) for stretch in clearest_first])
        return _HeardOnTheGpu(words, self._how_it_sounds(clearest_first), self._gpu) if words.hearings else None

    def _how_it_sounds(self, through_each: Sequence[Stretch]) -> tuple[float, ...]:
        voices = [self._voiceprint(_as_loud(stretch.voice).to(self._gpu.others_on)) for stretch in through_each]
        voice = torch.nn.functional.normalize(torch.stack(voices), dim=1).mean(dim=0)
        return tuple(voice.tolist())


@dataclass(frozen=True)
class _HeardOnTheGpu:
    words: WordsHeard
    voiceprint: tuple[float, ...]
    gpu: Gpu

    @property
    def hearings(self) -> Sequence[HeardAs]:
        return self.words.hearings

    async def judged(self, readings: Sequence[str], *, language: LanguageCode) -> Sequence[HeardAs]:
        return await self.gpu.does(self.words.judged, [(language, words) for words in readings])


def _as_loud(samples: torch.Tensor) -> torch.Tensor:
    return samples / samples.abs().max().clamp(min=1e-6) * _LOUDEST
