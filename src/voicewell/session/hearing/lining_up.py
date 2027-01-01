import torch
import torchaudio.functional

from voicewell.session.listener import RATE

_STEP = RATE // 50
_WINDOW = RATE // 20
_BANDS = 20
_LOWEST_HERTZ, _HIGHEST_HERTZ = 100.0, 7000.0
_QUIETEST = 1e-9
_A_MOMENT = 5
_MOST_CHANGE_DECIBELS = 6.0
_MOST_STEPS = 30
_FADES_EACH_TIME = 0.95
_SAME_SOUND = 0.3
_SURELY_THE_SAME_SOUND = 1.0
_TELLS_THE_SAME_SOUND_STEPS = 25

STEP_SECONDS = _STEP / RATE
LINED_UP_WITHIN_STEPS = 2
MOST_LATE_SECONDS = _MOST_STEPS * STEP_SECONDS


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

    def between(self, start: int, *, steps: int) -> torch.Tensor:
        since = round(start / _STEP)
        to = since + steps
        heard = torch.full((_BANDS, to - since), torch.nan)
        first, last = max(since, self._kept_from), min(to, self._kept_from + self._kept.shape[1])
        if first < last:
            heard[:, first - since : last - since] = self._kept[:, first - self._kept_from : last - self._kept_from]
        return heard

    def quietest(self, start: int, *, end: int) -> int:
        power = (
            (10 ** (self.between(start, steps=max(_A_MOMENT, (end - start) // _STEP)) / 10))
            .sum(dim=0)
            .nan_to_num(nan=torch.inf)
        )
        moments = power.unfold(0, _A_MOMENT, 1).sum(dim=1)
        return (round(start / _STEP) + int(moments.argmin())) * _STEP + _A_MOMENT * _STEP // 2

    def forget_before(self, place: int) -> None:
        step = place // _STEP
        if step > self._kept_from:
            self._kept = self._kept[:, step - self._kept_from :].clone()
            self._kept_from = step


class Lateness:
    def __init__(self) -> None:
        self._likeness = torch.zeros(2 * _MOST_STEPS + 1)
        self._middle = 0

    @property
    def steps(self) -> int:
        likeliest = int(self._likeness.argmax())
        return self._middle + likeliest - _MOST_STEPS if self._likeness[likeliest] >= _SAME_SOUND else 0

    @property
    def around(self) -> range:
        return range(self._middle - _MOST_STEPS, self._middle + _MOST_STEPS + 1)

    def hears(self, said: torch.Tensor, *, beside: torch.Tensor) -> None:
        if said.isnan().any() or beside.isnan().any():
            return
        here, there = _changes(said), _changes(beside)
        likeness = _likeness_of(here[:, None], others=there.unfold(1, here.shape[1], 1)).flip(0)
        self._likeness = self._likeness * _FADES_EACH_TIME + likeness.where(likeness >= _SAME_SOUND, 0.0)
        off = self.steps - self._middle
        if self._likeness.max() < _SAME_SOUND:
            self._likeness, self._middle = torch.zeros_like(self._likeness), 0
        elif abs(off) > _MOST_STEPS // 2 and self._likeness.max() >= _SURELY_THE_SAME_SOUND:
            self._likeness = torch.roll(self._likeness, -off)
            self._likeness[range(-off, 0) if off > 0 else range(-off)] = 0.0
            self._middle += off


def sound_different(one: torch.Tensor, *, around: torch.Tensor, where: torch.Tensor) -> bool:
    tells = where[1:]
    if int(tells.sum()) < _TELLS_THE_SAME_SOUND_STEPS:
        return False
    here, there = _changes(one)[:, None, tells], _changes(around).unfold(1, len(tells), 1)[:, :, tells]
    return bool(_likeness_of(here, others=there).max() < _SAME_SOUND)


def _likeness_of(one: torch.Tensor, *, others: torch.Tensor) -> torch.Tensor:
    one, others = one - one.mean(dim=2, keepdim=True), others - others.mean(dim=2, keepdim=True)
    sizes = (one.square().sum(dim=(0, 2)) * others.square().sum(dim=(0, 2))).sqrt()
    likeness: torch.Tensor = (one * others).sum(dim=(0, 2)) / sizes.clamp(min=1e-6)
    return likeness


def _changes(loudness: torch.Tensor) -> torch.Tensor:
    return torch.diff(loudness, dim=1).clamp(-_MOST_CHANGE_DECIBELS, _MOST_CHANGE_DECIBELS).nan_to_num(nan=0.0)
