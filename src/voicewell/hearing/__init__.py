"""Hearing: every Phone's Recording converted to the models' rate in one place (ADR 67), heard by the Listener at the
beats of the Hearing grid (ADR 23), every Phone at a beat in one Shared trip (ADR 36), and what was heard handed on.

Its interface towards the models is the Listener's port, which hears every Phone at a beat together; nothing here
asks about one Phone alone.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

import torch
import torchaudio.functional

from voicewell.clock import Clock
from voicewell.hearing.listener import RATE, Heard, HeardWord, Listener, SpeakerTurn, Window
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.phone_link import Recording

__all__ = [
    "WORD_SECONDS",
    "FakeListener",
    "Heard",
    "HeardBeat",
    "HeardWord",
    "Hearing",
    "Listener",
    "Said",
    "SpeakerTurn",
]

# The Grid run's window, in seconds, and Times heard, which together set the Hearing grid's spacing. Chosen on the
# Bench as showing words soonest for the same words (ADR 13; docs/research/windows-and-speech-models.md).
WINDOW_SECONDS = 4.0
TIMES_HEARD = 2
SPACING_SECONDS = WINDOW_SECONDS / TIMES_HEARD


@dataclass(frozen=True)
class HeardBeat:
    """What the Listener heard of every Phone being heard at one beat of the Hearing grid.

    Times are on the session's clock, in seconds from the session's start. The beat is `at`. Each Grid run's window
    ends there, and every Grid run at the beat heard the stretch from `middle_from` to `middle_to`, one grid spacing
    long, in the middle of a full window. One beat's middle stretch ends where the next one's starts, so together they
    cover the session's clock without gaps or overlaps.
    """

    at: float
    middle_from: float
    middle_to: float
    heard: tuple[Heard, ...]


class Hearing:
    """Hears every Phone's Recording on the Hearing grid, from the moment it taps to record, through `listener`.

    The session's clock starts when Hearing is made, read from `clock`. Its beats fall a grid spacing apart from then
    on. Each Phone is heard at every beat after its tap, and each beat is heard once every Phone being heard has sent
    audio up to it. What the Listener heard at each beat is handed to `hand_on`, beat after beat, in order.
    """

    def __init__(self, listener: Listener, clock: Clock, hand_on: Callable[[HeardBeat], None]) -> None:
        self._listener = listener
        self._clock = clock
        self._hand_on = hand_on
        self._started = clock.now()
        self._phones: list[_Phone] = []
        self._phones_tapped = 0
        self._next_beat = 1

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, which starts now, until it ends. Its Phone is numbered from 1 in the order Phones tapped
        to record."""
        self._phones_tapped += 1
        # One Phone alone is the session's reference: its tap places its audio on the session's clock (ADR 32).
        tapped_at = (self._clock.now() - self._started).total_seconds()
        phone = _Phone(self._phones_tapped, tapped_at, _Converter(recording.rate))
        self._phones.append(phone)
        try:
            async for frame in recording:
                assert frame.first_sample == phone.received, "Missing audio comes with the Clock match (#67)"
                phone.add(torch.tensor(frame.samples, dtype=torch.float32) / 32768)
                await self._hear_ready_beats()
        finally:
            self._phones.remove(phone)

    async def _hear_ready_beats(self) -> None:
        while self._phones:
            at = self._next_beat * SPACING_SECONDS
            due = [phone for phone in self._phones if phone.tapped_at < at]
            if not due:
                self._next_beat += 1
                continue
            if any(not phone.has_reached(at) for phone in due):
                return
            windows = [phone.window(at) for phone in due]
            middle_to = at - (WINDOW_SECONDS - SPACING_SECONDS) / 2
            self._hand_on(
                HeardBeat(at, middle_to - SPACING_SECONDS, middle_to, tuple(await self._listener.hear(windows)))
            )
            self._next_beat += 1


class _Phone:
    def __init__(self, number: int, tapped_at: float, converter: "_Converter") -> None:
        self.number = number
        self.tapped_at = tapped_at
        self.received = 0
        self._converter = converter
        # The Phone's audio at RATE, the first sample being its `_kept_from`th; only what later windows need is kept.
        self._audio = torch.zeros(0)
        self._kept_from = 0
        self._last_place = 0

    def add(self, samples: torch.Tensor) -> None:
        self.received += len(samples)
        self._audio = torch.cat([self._audio, self._converter.convert(samples)])

    def has_reached(self, at: float) -> bool:
        return self._kept_from + len(self._audio) >= self._place(at)

    def window(self, at: float) -> Window:
        place = self._place(at)
        start = max(0, place - round(WINDOW_SECONDS * RATE))
        window = Window(
            self.number,
            self._audio[start - self._kept_from : place - self._kept_from],
            self.tapped_at + start / RATE,
            place - self._last_place,
        )
        self._last_place = place
        next_start = self._place(at + SPACING_SECONDS) - round(WINDOW_SECONDS * RATE)
        if next_start > self._kept_from:
            self._audio = self._audio[next_start - self._kept_from :]
            self._kept_from = next_start
        return window

    def _place(self, at: float) -> int:
        # Where the beat falls in the Phone's audio: an exact sample, which never moves once given (ADR 23).
        return round((at - self.tapped_at) * RATE)


class _Converter:
    """Converts one Recording to RATE, stretch by stretch, giving exactly what converting it whole would."""

    # Samples kept either side of what is converted, past the converting filter's reach (about 19 at 48 kHz).
    CONTEXT = 64

    def __init__(self, rate: int) -> None:
        common = math.gcd(rate, RATE)
        self._rate = rate
        self._block_in, self._block_out = rate // common, RATE // common
        self._context = self._block_in * math.ceil(self.CONTEXT / self._block_in)
        # Silence before the first sample, as converting the whole Recording would assume.
        self._pending = torch.zeros(self._context)

    def convert(self, samples: torch.Tensor) -> torch.Tensor:
        """`samples`, the next of the Recording at its own rate, as the next of it at RATE that are ready, which lag
        behind by a few milliseconds."""
        self._pending = torch.cat([self._pending, samples])
        ready = (len(self._pending) - 2 * self._context) // self._block_in * self._block_in
        if ready <= 0:
            return torch.zeros(0)
        converted: torch.Tensor = torchaudio.functional.resample(
            self._pending[: ready + 2 * self._context], self._rate, RATE
        )
        skip = self._context // self._block_in * self._block_out
        self._pending = self._pending[ready:]
        return converted[skip : skip + ready // self._block_in * self._block_out]
