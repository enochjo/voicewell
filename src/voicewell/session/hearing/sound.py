import math
from array import array

import torch
import torchaudio.transforms

from voicewell.session.hearing.listener import RATE, Piece


class Sound:
    def __init__(self, rate: int, *, starts_at: float) -> None:
        self._converter = _Converter(rate)
        self._kept = torch.zeros(0)
        self._kept_from = 0
        self._starts_at = starts_at

    @property
    def end(self) -> int:
        return self._kept_from + len(self._kept)

    def add(self, samples: array[int], *, at: float) -> None:
        received = torch.frombuffer(samples, dtype=torch.int16) if samples else torch.zeros(0)
        self._append(self._converter.convert(received.to(torch.float32) / 32768))
        self._starts_at = min(self._starts_at, at - self.end / RATE)

    def end_in_silence(self, samples: int) -> None:
        self._append(self._converter.rest())
        self._append(torch.zeros(samples))

    def _append(self, samples: torch.Tensor) -> None:
        self._kept = torch.cat([self._kept, samples])

    def time(self, place: int) -> float:
        return self._starts_at + place / RATE

    def place(self, time: float) -> int:
        return round((time - self._starts_at) * RATE)

    def between(self, start: int, *, end: int) -> torch.Tensor:
        return self._kept[max(0, start - self._kept_from) : max(0, end - self._kept_from)]

    def heard(self, since: float, *, to: float) -> Piece:
        return Piece(self._kept, self.time(self._kept_from)).within(since, to=to)

    def forget_before(self, place: int) -> None:
        if place > self._kept_from:
            self._kept = self._kept[place - self._kept_from :].clone()
            self._kept_from = place


class _Converter:
    CONTEXT = 64

    def __init__(self, rate: int) -> None:
        common = math.gcd(rate, RATE)
        self._block_in, self._block_out = rate // common, RATE // common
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
