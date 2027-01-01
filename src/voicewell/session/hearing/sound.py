import math
from array import array

import torch
import torchaudio.transforms

from voicewell.session.hearing.lining_up import (
    LINED_UP_WITHIN_STEPS,
    STEP_SECONDS,
    Lateness,
    Loudness,
    sound_different,
)
from voicewell.session.listener import RATE, Piece, Streaming

_TELLS_WHERE_IT_IS_QUIET_SECONDS = 0.12


class Sound:
    def __init__(self, rate: int, streaming: Streaming) -> None:
        self._streaming = streaming
        self._converter = _Converter(rate)
        self._loudness = Loudness()
        self._lateness = Lateness()
        self._kept = torch.zeros(0)
        self._kept_from = 0
        self._starts_at = math.inf

    @property
    def _end(self) -> int:
        return self._kept_from + len(self._kept)

    @property
    def arrived_until(self) -> float:
        return self._arrived_at(self._end)

    def add(self, samples: array[int], *, at: float) -> torch.Tensor:
        received = torch.frombuffer(samples, dtype=torch.int16) if samples else torch.zeros(0)
        new = self._converter.convert(received.to(torch.float32) / 32768)
        self._append(new)
        self._loudness.hear(new)
        self._starts_at = min(self._starts_at, at - self._end / RATE)
        return new

    def end_in_silence(self) -> int:
        self._append(self._converter.rest())
        silent_from = math.ceil(self._end / self._streaming.frame_samples)
        self._append(torch.zeros(self._streaming.closing_silence))
        return silent_from

    def _append(self, samples: torch.Tensor) -> None:
        self._kept = torch.cat([self._kept, samples])

    def time(self, frame: int) -> float:
        return self._arrived_at(frame * self._streaming.frame_samples) - self._late

    def frame(self, time: float) -> int:
        return self._place(time) // self._streaming.frame_samples

    def step(self, frame: int) -> Piece | None:
        step = self._streaming.step(frame)
        if step.stop > self._end:
            return None
        return Piece(self._samples(step), self._arrived_at(frame * self._streaming.frame_samples))

    def holds(self, frames: range) -> bool:
        frame = self._streaming.frame_samples
        return self._kept_from <= frames.start * frame and frames.stop * frame <= self._end

    def piece(self, frames: range) -> Piece:
        frame = self._streaming.frame_samples
        places = range(*(min(max(self._kept_from, at * frame), self._end) for at in (frames.start, frames.stop)))
        return Piece(self._samples(places), self._arrived_at(places.start))

    def _samples(self, places: range) -> torch.Tensor:
        return self._kept[max(0, places.start - self._kept_from) : max(0, places.stop - self._kept_from)]

    def line_up(self, frames: range, *, beside: "Sound") -> None:
        steps, around = round(self._streaming.seconds(len(frames)) / STEP_SECONDS), self._lateness.around
        since = self.time(frames.start) + self._late - (around.stop - 1) * STEP_SECONDS
        self._lateness.hears(
            self.loud(self.time(frames.start), steps=steps), beside=beside.loud(since, steps=steps + len(around) - 1)
        )

    def differs_from(self, other: "Sound", first: int, *, where: torch.Tensor) -> bool:
        frames_a_step = round(STEP_SECONDS / self._streaming.seconds(1))
        in_steps = where[: len(where) // frames_a_step * frames_a_step].reshape(-1, frames_a_step).any(dim=1)
        since, around = self.time(first), LINED_UP_WITHIN_STEPS
        return sound_different(
            self.loud(since, steps=len(in_steps)),
            around=other.loud(since - around * STEP_SECONDS, steps=len(in_steps) + 2 * around),
            where=in_steps,
        )

    def quietest(self, frames: range) -> int:
        if self._streaming.seconds(len(frames)) < _TELLS_WHERE_IT_IS_QUIET_SECONDS:
            return (frames.start + frames.stop) // 2
        frame = self._streaming.frame_samples
        return self._loudness.quietest(frames.start * frame, end=frames.stop * frame) // frame

    def forget_before(self, frame: int, *, loudness_before: int) -> None:
        self._loudness.forget_before(loudness_before * self._streaming.frame_samples)
        place = frame * self._streaming.frame_samples
        if place > self._kept_from:
            self._kept = self._kept[place - self._kept_from :].clone()
            self._kept_from = place

    def loud(self, since: float, *, steps: int) -> torch.Tensor:
        return self._loudness.between(self._place(since), steps=steps)

    @property
    def _late(self) -> float:
        return self._lateness.steps * STEP_SECONDS

    def _arrived_at(self, place: int) -> float:
        return self._starts_at + place / RATE

    def _place(self, time: float) -> int:
        return round((time + self._late - self._starts_at) * RATE)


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
