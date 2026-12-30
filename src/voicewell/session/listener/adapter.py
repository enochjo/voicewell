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
from voicewell.session.listener.speech_models import LoadedSpeechModels, WordsHeard
from voicewell.shared.languages import LanguageCode
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.voiceprints import VoiceprintModel

_LOUDEST = 0.5
_CGROUPS = Path("/sys/fs/cgroup")


class GpuListener:
    def __init__(self, speech_models: SpeechModels) -> None:
        if not torch.cuda.is_available():
            sys.exit(
                "The GPU listener can't start: PyTorch finds no working GPU on this machine, and the models never run "
                "on a CPU"
            )
        torch.set_num_threads(_cores_offered())
        self._device = torch.device("cuda")
        self._words = LoadedSpeechModels(speech_models, self._device)
        self._diarizer = Diarizer(self._device)
        self._voiceprint = VoiceprintModel(self._device)

    @property
    def streaming(self) -> Streaming:
        return self._diarizer.streaming

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        return await asyncio.to_thread(self._diarizer, steps)

    async def live(self, stretches: Sequence[Stretch]) -> list[HeardLive | None]:
        return await asyncio.to_thread(self._live, stretches)

    async def settled(self, clearest_first: Sequence[Stretch]) -> "_HeardOnTheGpu | None":
        return await asyncio.to_thread(self._settled, clearest_first)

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
        return _HeardOnTheGpu(words, self._how_it_sounds(clearest_first)) if words.hearings else None

    def _how_it_sounds(self, through_each: Sequence[Stretch]) -> tuple[float, ...]:
        voices = [self._voiceprint(_as_loud(stretch.voice).to(self._device)) for stretch in through_each]
        voice = torch.nn.functional.normalize(torch.stack(voices), dim=1).mean(dim=0)
        return tuple(voice.tolist())


@dataclass(frozen=True)
class _HeardOnTheGpu:
    words: WordsHeard
    voiceprint: tuple[float, ...]

    @property
    def hearings(self) -> Sequence[HeardAs]:
        return self.words.hearings

    async def judged(self, readings: Sequence[str], *, language: LanguageCode) -> Sequence[HeardAs]:
        return await asyncio.to_thread(self.words.judged, [(language, words) for words in readings])


def _as_loud(samples: torch.Tensor) -> torch.Tensor:
    return samples / samples.abs().max().clamp(min=1e-6) * _LOUDEST


def _affinity() -> int:
    if sys.platform == "linux":
        return len(os.sched_getaffinity(0))
    raise AssertionError("a GPU to hear on, on a machine that isn't Linux")


def _cores_offered() -> int:
    limits = [_affinity()]
    for v2 in _CGROUPS.glob("cpu.max"):
        quota, period = v2.read_text().split()
        if quota != "max":
            limits.append(math.floor(int(quota) / int(period)))
    for v1 in _CGROUPS.glob("*/cpu.cfs_quota_us"):
        microseconds = int(v1.read_text())
        if microseconds > 0:
            limits.append(math.floor(microseconds / int((v1.parent / "cpu.cfs_period_us").read_text())))
    return min(limits)
