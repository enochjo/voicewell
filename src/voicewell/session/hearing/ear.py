from collections.abc import Mapping

import torch

from voicewell.session.hearing.listener import RATE

_CLEARER_BY_DECIBELS = 4.0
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
        return self._above_the_quiet(samples.square().mean().sqrt())

    def _above_the_quiet(self, loudness: torch.Tensor) -> float:
        quiet = self._loudness.quantile(0.1).clamp(min=_QUIETEST)
        return 20 * float((loudness.clamp(min=_QUIETEST) / quiet).log10())


def the_ear[Recorded](before: Recorded | None, clearness: Mapping[Recorded, float]) -> Recorded | None:
    clearest = max(clearness, key=clearness.__getitem__, default=None)
    now = None if before is None else clearness.get(before)
    if clearest is None or now is None or clearness[clearest] > now + _CLEARER_BY_DECIBELS:
        return clearest
    return before
