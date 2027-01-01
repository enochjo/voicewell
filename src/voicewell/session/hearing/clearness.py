from typing import Self

import torch

from voicewell.session.listener import RATE

_FRAME = RATE // 50
_FRAMES_REMEMBERED = 15 * 50
_QUIETEST = 1e-4
_CLEARER_BY_DECIBELS = 4.0
_TELLS_HOW_CLEAR_FRAMES = 2 * 50


class Clearness:
    def __init__(self) -> None:
        self._loudness = torch.zeros(0)
        self._pending = torch.zeros(0)

    def hear(self, samples: torch.Tensor) -> None:
        self._pending = torch.cat([self._pending, samples])
        loudness = _loudness_of(self._pending)
        self._loudness = torch.cat([self._loudness, loudness])[-_FRAMES_REMEMBERED:]
        self._pending = self._pending[len(loudness) * _FRAME :]

    @property
    def decibels(self) -> float:
        return self._above_the_quiet(self._loudness.quantile(0.9)) if len(self._loudness) else 0.0

    def is_well_above(self, other: Self) -> bool:
        tells = len(self._loudness) >= _TELLS_HOW_CLEAR_FRAMES
        return tells and self.decibels > other.decibels + _CLEARER_BY_DECIBELS

    def of(self, samples: torch.Tensor) -> float:
        return self._above_the_quiet(_loudness_of(samples).median()) if len(samples) >= _FRAME else 0.0

    def _above_the_quiet(self, loudness: torch.Tensor) -> float:
        quiet = self._loudness.quantile(0.1).clamp(min=_QUIETEST)
        return 20 * float((loudness.clamp(min=_QUIETEST) / quiet).log10())


def _loudness_of(samples: torch.Tensor) -> torch.Tensor:
    whole = len(samples) // _FRAME * _FRAME
    return samples[:whole].reshape(-1, _FRAME).square().mean(dim=1).sqrt()
