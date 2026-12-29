import math
from array import array

import torch
import torchaudio.transforms

from voicewell.session.hearing.lining_up import Loudness
from voicewell.session.listener import RATE, Piece


class Sound:
    def __init__(self, rate: int) -> None:
        self._converter = _Converter(rate)
        self._loudness = Loudness()
        self._kept = torch.zeros(0)
        self._kept_from = 0
        self._starts_at = math.inf

    @property
    def end(self) -> int:
        return self._kept_from + len(self._kept)

    def add(self, samples: array[int], *, at: float) -> torch.Tensor:
        received = torch.frombuffer(samples, dtype=torch.int16) if samples else torch.zeros(0)
        new = self._converter.convert(received.to(torch.float32) / 32768)
        self._append(new)
        self._loudness.hear(new)
        self._starts_at = min(self._starts_at, at - self.end / RATE)
        return new

    def end_in_silence(self, samples: int) -> None:
        self._append(self._converter.rest())
        self._append(torch.zeros(samples))

    def _append(self, samples: torch.Tensor) -> None:
        self._keep(torch.cat([self._kept, samples]), since=self._kept_from)

    def time(self, place: int) -> float:
        return self._starts_at + place / RATE

    def between(self, start: int, *, end: int) -> torch.Tensor:
        return self._kept[max(0, start - self._kept_from) : max(0, end - self._kept_from)]

    def heard(self, since: float, *, to: float) -> Piece:
        return Piece(self._kept, self.time(self._kept_from)).within(since, to=to)

    def loudness(self, since: float, *, to: float) -> torch.Tensor:
        return self._loudness.between(self._place(since), end=self._place(to))

    def forget_before(self, time: float, *, loudness_before: float) -> None:
        self._loudness.forget_before(self._place(loudness_before))
        place = self._place(time)
        if place > self._kept_from:
            self._keep(self._kept[place - self._kept_from :].clone(), since=place)

    def _keep(self, sound: torch.Tensor, *, since: int) -> None:
        self._kept, self._kept_from = sound, since

    def _place(self, time: float) -> int:
        return round((time - self._starts_at) * RATE)


class _Converter:
    CONTEXT = 64

    def __init__(self, rate: int) -> None:
        divides_both = math.gcd(rate, RATE)
        self._block_in, self._block_out = rate // divides_both, RATE // divides_both
        self._context = self._block_in * math.ceil(self.CONTEXT / self._block_in)
        self._pending = torch.zeros(self._context)
        self._resample = torchaudio.transforms.Resample(rate, RATE, dtype=torch.float32)

    def convert(self, samples: torch.Tensor) -> torch.Tensor:
        self._pending = torch.cat([self._pending, samples])
        ready = (len(self._pending) - 2 * self._context) // self._block_in * self._block_in
        if ready <= 0:
            return torch.zeros(0)
        converted: torch.Tensor = self._resample(self._pending[: ready + 2 * self._context])
        skip = self._context // self._block_in * self._block_out
        self._pending = self._pending[ready:]
        return converted[skip : skip + ready // self._block_in * self._block_out]

    def rest(self) -> torch.Tensor:
        return self.convert(torch.zeros(self._context + self._block_in))
