import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

import torch

from voicewell.session.listener import RATE, TELLS_WHO_SECONDS, DiarizerStep, HeardAs, Streaming, Stretch, Word
from voicewell.session.listener.diarizer import Diarizer
from voicewell.session.listener.gpu import gpu_here, has_to_fit
from voicewell.session.listener.speech_models import AmongOthers, WordsHeard, load_speech_models
from voicewell.shared.languages import SpokenLanguage
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.voiceprints import VoiceprintModel

_LOUDEST = 0.5


class GpuListener:
    def __init__(self, speech_models: SpeechModels, precision: Precision) -> None:
        self._gpu = gpu_here(precision)
        torch.set_num_threads(self._gpu.cores)
        with has_to_fit():
            self._words = load_speech_models(
                speech_models, self._gpu.does, encoder=self._gpu.encoder, llm=self._gpu.llm
            )
            self._diarizer = Diarizer(self._gpu.diarizer, self._gpu.voices_on)
            self._voiceprint = VoiceprintModel(self._gpu.voices_on)

    @property
    def streaming(self) -> Streaming:
        return self._diarizer.streaming

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        return await asyncio.to_thread(self._diarizer, steps)

    async def words(self, sounds: Sequence[Stretch]) -> Sequence[Sequence[Word]]:
        written = await self._gpu.does(self._words.as_said, [_as_loud(sound.whole.samples) for sound in sounds])
        return [
            [each.later_by(sound.whole.starts_at) for each in said] for sound, said in zip(sounds, written, strict=True)
        ]

    async def voiceprints(self, voices: Sequence[Stretch]) -> Sequence[tuple[float, ...]]:
        newest = [stretch.voice[-round(TELLS_WHO_SECONDS * RATE) :] for stretch in voices]
        return [await asyncio.to_thread(self._how_it_sounds, voice) for voice in newest]

    async def settled(self, clearest_first: Sequence[Stretch]) -> "_HeardOnTheGpu | None":
        words = await self._words.settled([*map(_among_others, clearest_first)])
        if words is None:
            return None
        return _HeardOnTheGpu(words, await asyncio.to_thread(self._how_it_sounds, clearest_first[0].voice))

    @torch.inference_mode()
    def _how_it_sounds(self, voice: torch.Tensor) -> tuple[float, ...]:
        voiceprint = self._voiceprint(_as_loud(voice).to(self._gpu.voices_on))
        return tuple(torch.nn.functional.normalize(voiceprint, dim=0).tolist())


@dataclass(frozen=True)
class _HeardOnTheGpu:
    words: WordsHeard
    voiceprint: tuple[float, ...]

    @property
    def hearings(self) -> Sequence[HeardAs]:
        return self.words.hearings

    async def judged(self, readings: Sequence[str], *, language: SpokenLanguage) -> Sequence[HeardAs]:
        return await self.words.judged([(language, words) for words in readings])


def _among_others(stretch: Stretch) -> AmongOthers:
    since = stretch.whole.starts_at - stretch.around.starts_at
    return AmongOthers(_as_loud(stretch.around.samples), _as_loud(stretch.whole.samples), since)


def _as_loud(samples: torch.Tensor) -> torch.Tensor:
    return samples / samples.abs().max().clamp(min=1e-6) * _LOUDEST
