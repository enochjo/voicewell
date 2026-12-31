import asyncio
import math
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import torch

from voicewell.session.listener import DiarizerStep, HeardAs, HeardLive, Streaming, Stretch
from voicewell.session.listener.diarizer import Diarizer
from voicewell.session.listener.gpu import Gpu, gpu_here, has_to_fit
from voicewell.session.listener.speech_models import WordsHeard, speech_models_on
from voicewell.shared.languages import LanguageCode
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.voiceprints import VoiceprintModel

_LOUDEST = 0.5
_CORES_LEAVING_SOME_FOR_OTHERS = 2
_CGROUPS = Path("/sys/fs/cgroup")


class GpuListener:
    def __init__(self, speech_models: SpeechModels, precision: Precision) -> None:
        self._gpu = gpu_here()
        if sys.platform == "linux":
            torch.set_num_threads(_cores_offered())
        elif self._gpu.falls_behind:
            torch.set_num_threads(_CORES_LEAVING_SOME_FOR_OTHERS)
        with has_to_fit():
            self._words = speech_models_on(self._gpu, speech_models, precision)
            self._diarizer = Diarizer(self._gpu)
            self._voiceprint = VoiceprintModel(self._gpu.device)

    @property
    def streaming(self) -> Streaming:
        return self._diarizer.streaming

    @property
    def catches_up_first(self) -> bool:
        return self._gpu.falls_behind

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
        voices = [self._voiceprint(_as_loud(stretch.voice).to(self._gpu.device)) for stretch in through_each]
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


def _cores_offered() -> int:
    limits = [len(os.sched_getaffinity(0))]
    for v2 in _CGROUPS.glob("cpu.max"):
        quota, period = v2.read_text().split()
        if quota != "max":
            limits.append(math.floor(int(quota) / int(period)))
    for v1 in _CGROUPS.glob("*/cpu.cfs_quota_us"):
        microseconds = int(v1.read_text())
        if microseconds > 0:
            limits.append(math.floor(microseconds / int((v1.parent / "cpu.cfs_period_us").read_text())))
    return min(limits)
