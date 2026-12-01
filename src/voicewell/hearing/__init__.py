"""Hearing: every Phone's Recording converted to the models' rate in one place (ADR 67), placed on the session's clock
by the Clock match (ADR 32), heard by the Listener at the beats of the Hearing grid (ADR 23), every placed Phone in
Shared trips, each Phone listened to and only the chosen ones transcribed (ADR 78), and what was heard handed on.

Its interface towards the models is the Listener's port, which listens to every Phone at a beat together and
transcribes the chosen Phones' Grid runs in the same trip; nothing here asks about one Phone alone.
"""

import json
import logging
import math
from dataclasses import asdict, dataclass, replace
from typing import Protocol

import torch
import torchaudio.transforms

from voicewell.clock import Clock
from voicewell.hearing.clock_match import ClockMatch, PhoneAudio
from voicewell.hearing.listener import RATE, Guess, Guesses, Heard, Listener, SpeakerTurn, Voiceprint, Window
from voicewell.hearing.listener.replay import (
    FORMAT as RECORDED_HEARING_FORMAT,
    PLACE_LIMIT_SAMPLES,
    HeardWith,
    RecordedHearing,
    RecordingListener,
    Refused,
    Replay,
    Replayed,
)
from voicewell.phone_link import AudioFrame, Recording, TimingCheckAnswered

__all__ = [
    "PLACE_LIMIT_SAMPLES",
    "RECORDED_HEARING_FORMAT",
    "HeardWith",
    "RecordedHearing",
    "RecordingListener",
    "Refused",
    "Replay",
    "Replayed",
    "heard_with",
    "Heard",
    "BeatToHear",
    "HeardBeat",
    "HeardToTheEnd",
    "Levels",
    "Hearing",
    "Listener",
    "MissingAudio",
    "Guess",
    "Guesses",
    "SpeakerTurn",
    "Transcribing",
    "Voiceprint",
]

log = logging.getLogger(__name__)

# The Grid run's window, in seconds, and Times heard, which together set the Hearing grid's spacing. Chosen on the
# Bench as showing words soonest for the same words (ADR 13; docs/research/windows-and-speech-models.md).
WINDOW_SECONDS = 4.0
TIMES_HEARD = 2
SPACING_SECONDS = WINDOW_SECONDS / TIMES_HEARD
# How long each of a Phone's levels is measured over, in samples at RATE: 20 ms. An unmeasured starting value.
LEVEL_SAMPLES = 320
# The level given to silence, in decibels below full scale, so that every level is a number.
SILENCE_DECIBELS = -100.0
# How long past a beat, in session seconds, a Shared trip waits for a Phone that hasn't sent audio up to it before
# going without it (ADR 36). An unmeasured starting value.
STALL_SECONDS = 1.0


@dataclass(frozen=True)
class MissingAudio:
    """A stretch of Phone `phone`'s Recording with no audio, from `start` to `end` on the session's clock, in seconds
    from the session's start. It is heard as silence."""

    phone: int
    start: float
    end: float


@dataclass(frozen=True)
class Levels:
    """How loud Phone `phone`'s audio was from `start` to `end` on the session's clock, in seconds from the session's
    start, measured over short stretches one after another spread evenly from `start` to `end`, each in decibels
    relative to full scale and never below -100, which is silence."""

    phone: int
    start: float
    end: float
    decibels: tuple[float, ...]


@dataclass(frozen=True)
class BeatToHear:
    """One beat of the Hearing grid about to be heard for some placed Phones, before the Listener hears it.

    Times are on the session's clock, in seconds from the session's start. The beat is `at`. Each Grid run's window
    ends there, and every Grid run at the beat hears the stretch from `middle_from` to `middle_to`, one grid spacing
    long, in the middle of a full window. One beat's middle stretch ends where the next one's starts, so together they
    cover the session's clock without gaps or overlaps. `levels` holds, for each Phone about to be heard here, how loud
    its audio was since its last beat, or since it was first heard, up to this one, so each Phone's levels follow on
    from beat to beat without gaps or overlaps.
    """

    at: float
    middle_from: float
    middle_to: float
    levels: tuple[Levels, ...]


@dataclass(frozen=True)
class HeardBeat:
    """What the Listener heard of some placed Phones at the beat `at`, as BeatToHear gives it, and the Missing audio
    in what they heard: `missing` holds each stretch of Missing audio in a Phone heard here that starts within the
    beat's middle stretch."""

    at: float
    middle_from: float
    middle_to: float
    heard: tuple[Heard, ...]
    missing: tuple[MissingAudio, ...]


@dataclass(frozen=True)
class HeardToTheEnd:
    """Phone `phone`'s Recording has ended and every beat of it has been handed on: nothing more of it will be heard."""

    phone: int


class Transcribing(Protocol):
    """What Hearing hands what it hears to, and asks which Phones the speech model hears."""

    def choose(self, beat: BeatToHear) -> frozenset[int]:
        """The Phones, of those about to be heard at `beat`, whose Grid runs the speech model is to hear, given how
        loud each of them was since its last beat. Asked once for each Phone at each beat, each Phone's beats in
        order, before the Listener hears them. A trip carrying several beats asks for each of them, in order, before
        any is taken, so a beat may be chosen for before what was heard at the beat before it is taken."""
        ...

    def take(self, heard: HeardBeat | HeardToTheEnd) -> None:
        """Takes what was heard of the Phones chosen for at a beat, every Phone heard there with its turns and only
        those chosen with the speech model's guesses; or that a Phone was heard to the end. Each beat is taken once
        chosen for, each Phone's beats in order."""
        ...


class Hearing:
    """Hears every Phone's Recording on the Hearing grid, from the moment it taps to record, through `listener`.

    The session's clock starts when Hearing is made, read from `clock`. Its beats fall a grid spacing apart from then
    on. A Phone is heard once the Clock match has placed it, at every beat from the start of the audio kept for it,
    in the Shared trips of the beats it has sent audio up to. A trip waits for every placed Phone to send audio up to
    its beat, but at most STALL_SECONDS past the beat, and a Phone it went without catches up in later trips. Every
    Phone in a trip is listened to, and the speech model hears the Grid runs `transcribing` chooses, asked for each
    beat the trip carries. What the Listener heard of the Phones at each beat is handed to `transcribing`, each
    Phone's beats in order, and once a Phone's Recording has ended and its last beat has been handed on, that it was
    heard to the end.

    Each Shared trip writes one App log entry, "Shared trip " and then a JSON object: `beats`, the beats it carried,
    in session seconds; `windows`, how many Grid runs; `transcribed`, how many of them the speech model heard;
    `waited`, how long it waited for Phones that hadn't reached
    its beat, in seconds; `behind`, for each Phone being heard, by its number, how far its audio lagged the session's
    clock as the trip went, in seconds; and every measure of the trip the Listener gave (ADRs 36, 78).
    """

    def __init__(self, listener: Listener, clock: Clock, transcribing: Transcribing) -> None:
        self._listener = listener
        self._clock = clock
        self._transcribing = transcribing
        self._started = clock.now()
        self._clock_match = ClockMatch()
        # Phones getting ready, until the Clock match places them, and Phones being heard, while they have more to hear.
        self._getting_ready: list[_Phone] = []
        self._heard: list[_Phone] = []
        self._phones_tapped = 0
        # The last beat every placed Phone may be heard up to; a trip never goes past it.
        self._last_beat_released = 0
        # When the next trip first waited for a Phone that hadn't reached its beat, on the session's clock.
        self._waiting_since: float | None = None

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, which starts now, until it ends. Its Phone is numbered from 1 in the order Phones tapped
        to record."""
        self._phones_tapped += 1
        phone = _Phone(self._phones_tapped, _Converter(recording.rate))
        self._getting_ready.append(phone)
        self._clock_match.tapped(phone.number, phone.audio, self._now(), recording.at)
        try:
            await self._check_timing(phone, recording)
            async for arrived in recording:
                match arrived:
                    case AudioFrame():
                        phone.add(arrived)
                        self._clock_match.heard(phone.number, self._now())
                    case TimingCheckAnswered(number, at):
                        self._clock_match.answered(phone.number, number, at, self._now())
                await self._check_timing(phone, recording)
                await self._hear_ready_beats()
        finally:
            phone.left = True
            self._clock_match.left(phone.number, self._now())
            await self._hear_ready_beats()

    def _now(self) -> float:
        return (self._clock.now() - self._started).total_seconds()

    async def _check_timing(self, phone: "_Phone", recording: Recording) -> None:
        if (number := self._clock_match.timing_check(phone.number, self._now())) is not None:
            await recording.check_timing(number)

    async def _hear_ready_beats(self) -> None:
        for phone in [phone for phone in self._getting_ready if self._clock_match.placed(phone.number)]:
            self._getting_ready.remove(phone)
            self._start_hearing(phone)
            self._heard.append(phone)
        while any(self._has_reached(phone, self._last_beat_released + 1) for phone in self._heard):
            beat = self._last_beat_released + 1
            lagging = [
                phone
                for phone in self._heard
                if not phone.left and phone.next_beat <= beat and not self._has_reached(phone, beat)
            ]
            if lagging and self._now() - beat * SPACING_SECONDS < STALL_SECONDS:
                if self._waiting_since is None:
                    self._waiting_since = self._now()
                break
            self._last_beat_released = beat
        ready: list[tuple[int, _Phone]] = []
        for phone in self._heard:
            while phone.next_beat <= self._last_beat_released and self._has_reached(phone, phone.next_beat):
                ready.append((phone.next_beat, phone))
                phone.next_beat += 1
        trip = [(beat, *self._window(phone, beat)) for beat, phone in sorted(ready, key=lambda r: (r[0], r[1].number))]
        beats = sorted({beat for beat, _, _, _ in trip})
        chosen = {
            beat: self._transcribing.choose(
                BeatToHear(
                    beat * SPACING_SECONDS, *_middle(beat), tuple(levels for b, _, _, levels in trip if b == beat)
                )
            )
            for beat in beats
        }
        windows = [replace(window, transcribed=window.phone in chosen[beat]) for beat, window, _, _ in trip]
        heard = await self._hear_trip(windows) if trip else []
        for beat in beats:
            at_beat = [(heard, missing) for (b, _, missing, _), heard in zip(trip, heard, strict=True) if b == beat]
            self._transcribing.take(
                HeardBeat(
                    beat * SPACING_SECONDS,
                    *_middle(beat),
                    tuple(heard for heard, _ in at_beat),
                    tuple(gap for _, missing in at_beat for gap in missing),
                )
            )
        self._getting_ready = [phone for phone in self._getting_ready if not phone.left]
        for phone in [phone for phone in self._heard if phone.left and not self._has_reached(phone, phone.next_beat)]:
            self._heard.remove(phone)
            self._transcribing.take(HeardToTheEnd(phone.number))

    async def _hear_trip(self, windows: list[Window]) -> list[Heard]:
        """What the Listener heard in `windows`, one Shared trip, writing where the trip's time went as an App log
        entry (ADR 36)."""
        now = self._now()
        waited, self._waiting_since = now - (self._waiting_since or now), None
        behind = {
            phone.number: now - self._clock_match.time(phone.number, phone.audio.end)
            for phone in self._heard
            if not phone.left
        }
        trip = await self._listener.hear(windows)
        entry = {
            "beats": sorted({window.beat * SPACING_SECONDS for window in windows}),
            "windows": len(windows),
            "transcribed": sum(window.transcribed for window in windows),
            "waited": round(waited, 3),
            "behind": {phone: round(seconds, 3) for phone, seconds in behind.items()},
            **(asdict(trip.spent) if trip.spent else {}),
        }
        log.info("Shared trip %s", json.dumps(entry))
        return trip.heard

    def _start_hearing(self, phone: "_Phone") -> None:
        # Heard from the start of the audio kept for it; once some was let go, its first window is a full one, since
        # only a Phone's first window-length of audio may be heard in a shorter one (ADRs 23, 32, 36).
        heard_from = phone.audio.first
        first_window_ends = heard_from + (round(WINDOW_SECONDS * RATE) if heard_from else 1)
        beat = max(1, math.ceil(self._clock_match.time(phone.number, first_window_ends) / SPACING_SECONDS))
        while self._place(phone, beat) < first_window_ends:
            beat += 1
        phone.next_beat = beat
        phone.heard_from = phone.last_place = phone.audio.needed_from = heard_from

    def _place(self, phone: "_Phone", beat: int) -> int:
        return self._clock_match.place(phone.number, beat * SPACING_SECONDS)

    def _has_reached(self, phone: "_Phone", beat: int) -> bool:
        return phone.audio.end >= self._place(phone, beat)

    def _window(self, phone: "_Phone", beat: int) -> tuple[Window, tuple[MissingAudio, ...], Levels]:
        """The Phone's Grid run at `beat`, the Missing audio in its audio that starts within the beat's middle
        stretch, and its levels since its last beat."""
        # Where the beat falls in the Phone's audio: an exact sample, which never moves once given (ADR 23).
        place = self._place(phone, beat)
        start = max(phone.heard_from, place - round(WINDOW_SECONDS * RATE))
        window = Window(
            phone.number,
            phone.audio.between(start, place),
            self._clock_match.time(phone.number, start),
            place - phone.last_place,
            beat,
            place,
            transcribed=False,
        )
        since_last_beat = window.samples[len(window.samples) - window.diarizer_owed :]
        powers = [
            since_last_beat[first : first + LEVEL_SAMPLES].square().mean().item()
            for first in range(0, len(since_last_beat), LEVEL_SAMPLES)
        ]
        levels = Levels(
            phone.number,
            self._clock_match.time(phone.number, phone.last_place),
            self._clock_match.time(phone.number, place),
            tuple(max(SILENCE_DECIBELS, 10 * math.log10(power)) if power else SILENCE_DECIBELS for power in powers),
        )
        phone.last_place = place
        # The next window starts a grid spacing after this one, give or take the few samples drift may move it.
        phone.audio.needed_from = start
        middle_from, middle_to = _middle(beat)
        missing = [
            MissingAudio(
                phone.number, self._clock_match.time(phone.number, first), self._clock_match.time(phone.number, end)
            )
            for first, end in phone.missing
        ]
        # Missing audio that starts before this middle stretch can't start in a later one.
        phone.missing = [
            (first, end) for (first, end), gap in zip(phone.missing, missing, strict=True) if gap.start >= middle_to
        ]
        return window, tuple(gap for gap in missing if middle_from <= gap.start < middle_to), levels


def heard_with(builds: tuple[str, ...]) -> HeardWith:
    """Everything besides the Phones' audio that changes what a Listener whose models are at `builds`, as its
    `builds` gives them, hears in a session (ADRs 46, 68)."""
    return HeardWith(builds, WINDOW_SECONDS, TIMES_HEARD, _Converter.VERSION)


def _middle(beat: int) -> tuple[float, float]:
    """The stretch of the session's clock, in seconds, that every Grid run at `beat` heard in the middle of its window
    (ADR 13)."""
    middle_to = beat * SPACING_SECONDS - (WINDOW_SECONDS - SPACING_SECONDS) / 2
    return middle_to - SPACING_SECONDS, middle_to


class _Phone:
    def __init__(self, number: int, converter: "_Converter") -> None:
        self.number = number
        self.audio = PhoneAudio()
        self.left = False
        # Of the Phone's Recording at its own rate, how many samples have arrived, Missing audio included.
        self.received = 0
        # Each stretch of Missing audio, by the numbers of its first sample and the one after it in `audio`.
        self.missing: list[tuple[int, int]] = []
        self._converter = converter
        # Once heard: the next beat it is heard at, the first sample heard, and where its last beat fell.
        self.next_beat = 0
        self.heard_from = 0
        self.last_place = 0

    def add(self, frame: AudioFrame) -> None:
        gap = frame.first_sample - self.received
        assert gap >= 0, "a Phone sends its audio in the order heard"
        if gap:
            self.missing.append(
                (
                    round(self.received * RATE / self._converter.rate),
                    round(frame.first_sample * RATE / self._converter.rate),
                )
            )
        # From the bytes, about 25 times quicker than sample by sample; torch refuses an empty frame's bytes.
        received = torch.frombuffer(frame.samples, dtype=torch.int16) if frame.samples else torch.zeros(0)
        samples = torch.cat([torch.zeros(gap), received.to(torch.float32) / 32768])
        self.received = frame.first_sample + len(frame.samples)
        self.audio.add(self._converter.convert(samples))


class _Converter:
    """Converts one Recording to RATE, stretch by stretch, giving exactly what converting it whole would."""

    # Raised with every change to what it gives, which makes every Recorded hearing stale (ADR 68).
    VERSION = 1

    # Samples kept either side of what is converted, past the converting filter's reach (about 19 at 48 kHz).
    CONTEXT = 64

    def __init__(self, rate: int) -> None:
        common = math.gcd(rate, RATE)
        self.rate = rate
        self._block_in, self._block_out = rate // common, RATE // common
        self._context = self._block_in * math.ceil(self.CONTEXT / self._block_in)
        # Silence before the first sample, as converting the whole Recording would assume.
        self._pending = torch.zeros(self._context)
        # Its filter made once rather than for every stretch: about 4% of replaying a Test clip on the Mac (#105).
        self._resample = torchaudio.transforms.Resample(rate, RATE, dtype=torch.float32)

    def convert(self, samples: torch.Tensor) -> torch.Tensor:
        """`samples`, the next of the Recording at its own rate, as the next of it at RATE that are ready, which lag
        behind by a few milliseconds."""
        self._pending = torch.cat([self._pending, samples])
        ready = (len(self._pending) - 2 * self._context) // self._block_in * self._block_in
        if ready <= 0:
            return torch.zeros(0)
        converted: torch.Tensor = self._resample(self._pending[: ready + 2 * self._context])
        skip = self._context // self._block_in * self._block_out
        self._pending = self._pending[ready:]
        return converted[skip : skip + ready // self._block_in * self._block_out]
