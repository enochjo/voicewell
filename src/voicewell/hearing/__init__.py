"""Hearing: every Phone's Recording laid on the session's clock by the Timeline, heard by the Listener at the beats of
the Hearing grid (ADR 23), every placed Phone in Shared trips, each Phone listened to and only the chosen ones
transcribed (ADR 78), and what was heard handed on.

Its interface towards the models is the Listener's port, which listens to every Phone at a beat together and
transcribes the chosen Phones' Grid runs in the same trip; nothing here asks about one Phone alone.
"""

import json
import logging
from dataclasses import asdict, dataclass, replace
from typing import Protocol

from voicewell.clock import Clock
from voicewell.hearing.listener import Guess, Guesses, Heard, Listener, SpeakerTurn, Voiceprint, Window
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
from voicewell.hearing.timeline import (
    CONVERTING_VERSION,
    SPACING_SECONDS,
    TIMES_HEARD,
    WINDOW_SECONDS,
    MissingAudio,
    Timeline,
    middle,
)
from voicewell.hearing.loudness import Levels, Loudness, TurnLoudness
from voicewell.phone_link import Recording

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
    "BeatChoice",
    "BeatToHear",
    "HeardBeat",
    "Levels",
    "Loudness",
    "Hearing",
    "Listener",
    "MissingAudio",
    "Guess",
    "Guesses",
    "SpeakerTurn",
    "Transcribing",
    "TurnLoudness",
    "Voiceprint",
]

log = logging.getLogger(__name__)

# How long past a beat, in session seconds, a Shared trip waits for a Phone that hasn't sent audio up to it before
# going without it (ADR 36). An unmeasured starting value.
STALL_SECONDS = 1.0


@dataclass(frozen=True)
class BeatToHear:
    """One beat of the Hearing grid about to be heard for some placed Phones, before the Listener hears it.

    `beat` is its place on the Hearing grid, counted from 1, the same each time it is about to be heard for more
    Phones. Times are on the session's clock, in seconds from the session's start. The beat falls at `at`. Each Grid
    run's window ends there, and every Grid run at the beat hears the stretch from `middle_from` to `middle_to`, one grid spacing
    long, in the middle of a full window. One beat's middle stretch ends where the next one's starts, so together they
    cover the session's clock without gaps or overlaps. `levels` holds, for each Phone about to be heard here, how loud
    its audio was since its last beat, or since it was first heard, up to this one, so each Phone's levels follow on
    from beat to beat without gaps or overlaps, ready to add to its Loudness.
    """

    beat: int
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


class BeatChoice(Protocol):
    """What was chosen at one beat, before the Listener hears it, and where what it heard there goes."""

    @property
    def transcribed(self) -> frozenset[int]:
        """The Phones, of those about to be heard at the beat, whose Grid runs the speech model is to hear."""
        ...

    def take(self, heard: HeardBeat) -> None:
        """Takes what was heard at the beat, every Phone heard there with its turns and only those transcribed with
        the speech model's guesses. Called once, each Phone's beats taken in order. Beats chosen for together in one
        Shared trip are all chosen for before any is taken, so a beat may be chosen for before what was heard at the
        beat before it is taken."""
        ...


class Transcribing(Protocol):
    """What Hearing asks which Phones the speech model hears, and hands what it hears to."""

    def choose(self, beat: BeatToHear) -> BeatChoice:
        """What is chosen at `beat`, given how loud each Phone about to be heard there was since its last beat. Asked
        once for each Phone at each beat, each Phone's beats in order, before the Listener hears them."""
        ...

    def heard_to_the_end(self, phone: int) -> None:
        """Phone `phone`'s Recording has ended and every beat of it has been taken: nothing more of it will be
        heard."""
        ...


class Hearing:
    """Hears every Phone's Recording on the Hearing grid, from the moment it taps to record, through `listener`.

    The session's clock starts when Hearing is made, read from `clock`. Its beats fall a grid spacing apart from then
    on. A Phone is heard once the Timeline has placed it, at every beat from the start of the audio kept for it,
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
        self._timeline = Timeline()
        # Phones getting ready, until the Timeline places them, and Phones being heard, while they have more to hear.
        self._getting_ready: list[int] = []
        self._heard: list[int] = []
        self._phones_tapped = 0
        # The last beat every placed Phone may be heard up to; a trip never goes past it.
        self._last_beat_released = 0
        # When the next trip first waited for a Phone that hadn't reached its beat, on the session's clock.
        self._waiting_since: float | None = None

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, which starts now, until it ends. Its Phone is numbered from 1 in the order Phones tapped
        to record."""
        self._phones_tapped += 1
        phone = self._phones_tapped
        self._getting_ready.append(phone)
        try:
            await self._timeline.tapped(phone, recording, self._now())
            async for arrived in recording:
                await self._timeline.arrived(phone, arrived, self._now())
                await self._hear_ready_beats()
        finally:
            self._timeline.left(phone, self._now())
            await self._hear_ready_beats()

    def _now(self) -> float:
        return (self._clock.now() - self._started).total_seconds()

    async def _hear_ready_beats(self) -> None:
        timeline = self._timeline
        for phone in [phone for phone in self._getting_ready if timeline.next_beat(phone) is not None]:
            self._getting_ready.remove(phone)
            self._heard.append(phone)
        while any(timeline.reached(phone, self._last_beat_released + 1) for phone in self._heard):
            beat = self._last_beat_released + 1
            lagging = [
                phone
                for phone in self._heard
                if timeline.sending(phone) and self._next_beat(phone) <= beat and not timeline.reached(phone, beat)
            ]
            if lagging and self._now() - beat * SPACING_SECONDS < STALL_SECONDS:
                if self._waiting_since is None:
                    self._waiting_since = self._now()
                break
            self._last_beat_released = beat
        trip = [
            (window.beat, window, missing, levels)
            for phone in self._heard
            for window, missing, levels in self._windows_released(phone)
        ]
        trip.sort(key=lambda run: (run[0], run[1].phone))
        beats = sorted({beat for beat, _, _, _ in trip})
        chosen = {
            beat: self._transcribing.choose(
                BeatToHear(
                    beat,
                    beat * SPACING_SECONDS,
                    *middle(beat),
                    tuple(levels for b, _, _, levels in trip if b == beat),
                )
            )
            for beat in beats
        }
        windows = [replace(window, transcribed=window.phone in chosen[beat].transcribed) for beat, window, _, _ in trip]
        heard = await self._hear_trip(windows) if trip else []
        for beat in beats:
            at_beat = [(heard, missing) for (b, _, missing, _), heard in zip(trip, heard, strict=True) if b == beat]
            chosen[beat].take(
                HeardBeat(
                    beat * SPACING_SECONDS,
                    *middle(beat),
                    tuple(heard for heard, _ in at_beat),
                    tuple(gap for _, missing in at_beat for gap in missing),
                )
            )
        self._getting_ready = [phone for phone in self._getting_ready if timeline.sending(phone)]
        for phone in [
            phone
            for phone in self._heard
            if not timeline.sending(phone) and not timeline.reached(phone, self._next_beat(phone))
        ]:
            self._heard.remove(phone)
            self._transcribing.heard_to_the_end(phone)

    def _next_beat(self, phone: int) -> int:
        beat = self._timeline.next_beat(phone)
        assert beat is not None, "a Phone being heard is placed"
        return beat

    def _windows_released(self, phone: int) -> list[tuple[Window, tuple[MissingAudio, ...], Levels]]:
        """The Phone's Grid runs at every beat it has reached up to the last beat released."""
        runs = []
        while self._next_beat(phone) <= self._last_beat_released and self._timeline.reached(
            phone, self._next_beat(phone)
        ):
            runs.append(self._timeline.window(phone))
        return runs

    async def _hear_trip(self, windows: list[Window]) -> list[Heard]:
        """What the Listener heard in `windows`, one Shared trip, writing where the trip's time went as an App log
        entry (ADR 36)."""
        now = self._now()
        waited, self._waiting_since = now - (self._waiting_since or now), None
        behind = {
            phone: now - self._timeline.heard_until(phone) for phone in self._heard if self._timeline.sending(phone)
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


def heard_with(builds: tuple[str, ...]) -> HeardWith:
    """Everything besides the Phones' audio that changes what a Listener whose models are at `builds`, as its
    `builds` gives them, hears in a session (ADRs 46, 68)."""
    return HeardWith(builds, WINDOW_SECONDS, TIMES_HEARD, CONVERTING_VERSION)
