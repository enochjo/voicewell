from collections.abc import Mapping

import torch

from voicewell.session.hearing.listener import RATE

_FRAME = RATE // 50
_FRAMES_REMEMBERED = 15 * 50
_QUIETEST = 1e-4


class Clearness:
    def __init__(self) -> None:
        self._loudness = torch.zeros(0)
        self._pending = torch.zeros(0)

    def hear(self, samples: torch.Tensor) -> None:
        self._pending = torch.cat([self._pending, samples])
        whole = len(self._pending) // _FRAME * _FRAME
        loudness = self._pending[:whole].reshape(-1, _FRAME).square().mean(dim=1).sqrt()
        self._loudness = torch.cat([self._loudness, loudness])[-_FRAMES_REMEMBERED:]
        self._pending = self._pending[whole:]

    @property
    def decibels(self) -> float:
        return self._above_the_quiet(self._loudness.quantile(0.9)) if len(self._loudness) else 0.0

    def of(self, samples: torch.Tensor) -> float:
        return self._above_the_quiet(samples.square().mean().sqrt()) if len(self._loudness) else 0.0

    def _above_the_quiet(self, loudness: torch.Tensor) -> float:
        quiet = self._loudness.quantile(0.1).clamp(min=_QUIETEST)
        return 20 * float((loudness.clamp(min=_QUIETEST) / quiet).log10())


class Ear:
    def __init__(self, clearer_by_decibels: float) -> None:
        self._clearer_by = clearer_by_decibels
        self._phone: str | None = None

    def choose(self, clearness: Mapping[str, float]) -> str | None:
        best = max(clearness, key=clearness.__getitem__, default=None)
        now = None if self._phone is None else clearness.get(self._phone)
        if best is None or now is None or clearness[best] > now + self._clearer_by:
            self._phone = best
        return self._phone
