import math

import torch
import torchaudio.functional

from voicewell.session.listener import RATE

_STEP = RATE // 50
_WINDOW = RATE // 20
_BANDS = 20
_LOWEST_HERTZ, _HIGHEST_HERTZ = 100.0, 7000.0
_LOUDEST_DECIBELS = 20.0
_QUIETEST = 1e-9
_SILENCE = 10 * math.log10(_QUIETEST)
_SAME_SPEECH = 0.5
_A_MOMENT = 5


class Loudness:
    def __init__(self) -> None:
        self._bands = torchaudio.functional.melscale_fbanks(
            _WINDOW // 2 + 1, _LOWEST_HERTZ, _HIGHEST_HERTZ, _BANDS, RATE
        ).T
        self._window = torch.hann_window(_WINDOW)
        self._pending = torch.zeros(_WINDOW - _STEP)
        self._kept = torch.zeros(_BANDS, 0)
        self._kept_from = 0

    def hear(self, samples: torch.Tensor) -> None:
        self._pending = torch.cat([self._pending, samples])
        steps = (len(self._pending) - _WINDOW) // _STEP + 1
        if steps > 0:
            windows = self._pending.unfold(0, _WINDOW, _STEP) * self._window
            power = self._bands @ torch.fft.rfft(windows).abs().square().T / _WINDOW
            self._kept = torch.cat([self._kept, 10 * power.clamp(min=_QUIETEST).log10()], dim=1)
            self._pending = self._pending[steps * _STEP :].clone()

    def between(self, start: int, *, end: int) -> torch.Tensor:
        since, to = start // _STEP, end // _STEP
        heard = torch.full((_BANDS, to - since), _SILENCE)
        first, last = max(since, self._kept_from), min(to, self._kept_from + self._kept.shape[1])
        if first < last:
            heard[:, first - since : last - since] = self._kept[:, first - self._kept_from : last - self._kept_from]
        return heard

    def quietest(self, start: int, *, end: int) -> int:
        power = (10 ** (self.between(start, end=end) / 10)).sum(dim=0)
        moments = power.unfold(0, _A_MOMENT, 1).sum(dim=1)
        return (start // _STEP + int(moments.argmin())) * _STEP + _A_MOMENT * _STEP // 2

    def forget_before(self, place: int) -> None:
        step = place // _STEP
        if step > self._kept_from:
            self._kept = self._kept[:, step - self._kept_from :].clone()
            self._kept_from = step


def seconds_late(said: torch.Tensor, *, within: torch.Tensor) -> float | None:
    steps = said.shape[1]
    one, others = _shape(said[:, None]), _shape(within.unfold(1, steps, 1))
    sizes = (one.square().sum() * others.square().sum(dim=(0, 2))).sqrt()
    likeness = (one * others).sum(dim=(0, 2)) / sizes.clamp(min=1e-6)
    best = int(likeness.argmax())
    if likeness[best] < _SAME_SPEECH:
        return None
    return (best - (within.shape[1] - steps) // 2) * _STEP / RATE


def _shape(loudness: torch.Tensor) -> torch.Tensor:
    loudest = loudness.amax(dim=2, keepdim=True)
    heard = torch.maximum(loudness, loudest - _LOUDEST_DECIBELS)
    return heard - heard.mean(dim=2, keepdim=True)
