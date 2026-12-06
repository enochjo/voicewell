"""Hearing: every Phone's Recording laid on the session's clock by the Timeline, heard by the Listener at the beats of
the Hearing grid (ADR 120), every placed Phone in Shared trips, each Phone listened to and only the chosen ones
transcribed (ADR 120), and what was heard handed on.

Its interface towards the models is the Listener's port, which listens to every Phone at a beat together and
transcribes the chosen Phones' Grid runs in the same trip; nothing here asks about one Phone alone.
"""

import asyncio
import json
import logging
from dataclasses import asdict, dataclass, replace
from typing import Protocol

from voicewell.clock import Clock
from voicewell.hearing.listener import GUESSES, Guess, Guesses, Heard, Listener, SpeakerTurn, Voiceprint, Window
from voicewell.hearing.listener.replay import (
    FORMAT as RECORDED_HEARING_FORMAT,
    PLACE_LIMIT_SAMPLES,
    HeardWith,
    RecordedHearing,
    RecordingListener,
    Refused,
    Replay,
    Replayed,
    heard_with,
)
from voicewell.hearing.timeline import Beat, JumpedPastAwayLimit, Levels, MissingAudio, Timeline
from voicewell.phone_link import Recording

__all__ = [
    "GUESSES",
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
    "Beat",
    "BeatChoice",
    "BeatToHear",
    "HeardBeat",
    "Levels",
    "Hearing",
    "Listener",
    "MissingAudio",
    "Guess",
    "Guesses",
    "SpeakerTurn",
    "Transcribing",
    "Voiceprint",
    "Window",
]

log = logging.getLogger(__name__)

# How long past a beat, in session seconds, a Shared trip waits for a Phone that hasn't sent audio up to it before
# going without it (ADR 120). An unmeasured starting value.
STALL_SECONDS = 1.0


@dataclass(frozen=True)
class BeatToHear:
    """The beat `beat` of the Hearing grid about to be heard for some placed Phones, before the Listener hears it, the
    same beat each time it is about to be heard for more Phones. `levels` holds, for each Phone about to be heard here,
    how loud its audio was since its last beat, or since it was first heard, up to this one, so each Phone's levels
    follow on from beat to beat without gaps or overlaps.
    """

    beat: Beat
    levels: tuple[Levels, ...]


@dataclass(frozen=True)
class HeardBeat:
    """What the Listener heard of some placed Phones at the beat `beat`, and the Missing audio in what they heard:
    `missing` holds each stretch of Missing audio in a Phone heard here that starts within the beat's middle
    stretch or after it in the window; one after it is held again at the next beat."""

    beat: Beat
    heard: tuple[Heard, ...]
    missing: tuple[MissingAudio, ...]


class BeatChoice(Protocol):
    """What was chosen at one beat, before the Listener hears it."""

    @property
    def transcribed(self) -> frozenset[str]:
        """The Phones, of those about to be heard at the beat, whose Grid runs the speech model is to hear."""
        ...


class Transcribing[Chosen: BeatChoice](Protocol):
    """What Hearing asks which Phones the speech model hears, and hands what it hears to."""

    def choose(self, beat: BeatToHear) -> Chosen:
        """What is chosen at `beat`, given how loud each Phone about to be heard there was since its last beat. Asked
        once for each Phone at each beat, each Phone's beats in order, before the Listener hears them."""
        ...

    def take(self, chosen: Chosen, heard: HeardBeat) -> None:
        """Takes what was heard at the beat `chosen` was chosen at, every Phone heard there with its turns and only
        those transcribed with the speech model's guesses. Called once for each choice, each Phone's beats taken in
        order. Beats chosen for together in one Shared trip are all chosen for before any is taken, so a beat may be
        chosen for before what was heard at the beat before it is taken."""
        ...

    def heard_to_the_end(self, phone: str) -> None:
        """The Recording of the Phone named `phone` has ended and every beat of it has been taken: nothing more of it
        will be heard."""
        ...


class Hearing[Chosen: BeatChoice]:
    """Hears every Phone's Recording on the Hearing grid, from the moment it taps to record, through `listener`.

    The session's clock starts when Hearing is made, read from `clock`. Its beats fall a grid spacing apart from then
    on. A Phone is heard once the Timeline has placed it, at every beat from the start of the audio kept for it,
    in the Shared trips of the beats it has sent audio up to. A trip waits for every placed Phone to send audio up to
    its beat, but at most STALL_SECONDS past the beat, and a Phone it went without catches up in later trips. Every
    Phone in a trip is listened to, and the speech model hears the Grid runs `transcribing` chooses, asked for each
    beat the trip carries. What the Listener heard of the Phones at each beat is handed to `transcribing`, each
    Phone's beats in order, and once a Phone's Recording has ended and its last beat has been handed on, that it was
    heard to the end.

    Each Phone's Recording only hands its arrivals and its end in, each as it arrives, on the session's clock, so its
    timing checks go out on time whatever is being heard. One hearing task, running while any Phone records or is
    still to be heard, makes every Shared trip, one after another, so their order holds however long the Listener
    takes or however often it waits (ADR 120). A Recording that fails ends alone, as if its Phone had left. If hearing fails, such as when the Listener does, nothing more is heard
    and the session is lost: `lost` returns.

    Each Phone is known by its Recording's name, and the Phones in a trip come in the order they tapped to record.

    Each Shared trip writes one App log entry, "Shared trip " and then a JSON object: `beats`, the beats it carried,
    in session seconds; `windows`, how many Grid runs; `transcribed`, how many of them the speech model heard;
    `waited`, how long it waited for Phones that hadn't reached
    its beat, in seconds; `behind`, for each Phone being heard, by its name, how far its audio lagged the session's
    clock as the trip went, in seconds; and every measure of the trip the Listener gave (ADR 120).
    """

    def __init__(self, listener: Listener, clock: Clock, transcribing: Transcribing[Chosen]) -> None:
        self._listener = listener
        self._clock = clock
        self._transcribing = transcribing
        self._started = clock.now()
        self._timeline = Timeline()
        # Every Phone in the order it tapped to record; Phones getting ready, until the Timeline places them; and
        # Phones being heard, while they have more to hear.
        self._tapped: list[str] = []
        self._getting_ready: list[str] = []
        self._heard: list[str] = []
        # The last beat every placed Phone may be heard up to; a trip never goes past it.
        self._last_beat_released = Beat(0)
        # When the next trip first waited for a Phone that hadn't reached its beat, on the session's clock.
        self._waiting_since: float | None = None
        # The hearing task, while one runs; something handed in since it last looked; and whether the session is lost.
        self._hearing: asyncio.Task[None] | None = None
        self._handed_in = asyncio.Event()
        self._lost = asyncio.Event()

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, which starts now, until it ends, its Phone known by the Recording's name. If taking it
        fails, at its tap or later, or its audio jumps past the Away limit, it ends there, as if its Phone had left,
        and every other Phone is heard as before; one App log entry names its Phone and why."""
        phone = recording.name
        assert phone not in self._tapped, "the Phone link gives every Recording a name of its own"
        # Only a tap the Timeline took has a Phone in Hearing's lists to leave; one that failed there was never in them.
        tapped = False
        try:
            await self._timeline.tapped(recording, self._now())
            tapped = True
            self._tapped.append(phone)
            self._getting_ready.append(phone)
            if self._hearing is None:
                self._hearing = asyncio.create_task(self._hear())
            self._handed_in.set()
            async for arrived in recording:
                await self._timeline.arrived(phone, arrived, self._now())
                self._handed_in.set()
        except JumpedPastAwayLimit as jumped:
            log.warning("The Recording of %s has ended: %s", phone, jumped)
        except Exception:
            log.exception("The Recording of %s failed, so it alone has ended", phone)
        finally:
            if tapped:
                self._timeline.left(phone, self._now())
                self._handed_in.set()

    async def lost(self) -> None:
        """Returns once hearing has failed and the session is lost; never otherwise."""
        await self._lost.wait()

    async def heard_everything(self) -> None:
        """Returns once every Recording has ended and been heard to the end, or hearing has failed. Called once every
        Recording so far has ended."""
        if self._hearing is not None:
            await self._hearing

    def _now(self) -> float:
        return (self._clock.now() - self._started).total_seconds()

    async def _hear(self) -> None:
        """The hearing task: hears every beat ready, each time something is handed in, until no Phone records or is
        still to be heard."""
        try:
            while self._getting_ready or self._heard:
                await self._handed_in.wait()
                self._handed_in.clear()
                await self._hear_ready_beats()
        except Exception:
            log.exception("Hearing failed, so the session is lost")
            self._lost.set()
            return
        self._hearing = None

    async def _hear_ready_beats(self) -> None:
        timeline = self._timeline
        for phone in [phone for phone in self._getting_ready if timeline.next_beat(phone) is not None]:
            self._getting_ready.remove(phone)
            self._heard.append(phone)
        while any(timeline.reached(phone, self._last_beat_released.next()) for phone in self._heard):
            beat = self._last_beat_released.next()
            lagging = [
                phone
                for phone in self._heard
                if timeline.sending(phone) and self._next_beat(phone) <= beat and not timeline.reached(phone, beat)
            ]
            if lagging and self._now() - beat.at < STALL_SECONDS:
                if self._waiting_since is None:
                    self._waiting_since = self._now()
                break
            self._last_beat_released = beat
        trip = [
            (beat, window, missing, levels)
            for phone in self._heard
            for beat, (window, missing, levels) in self._windows_released(phone)
        ]
        trip.sort(key=lambda run: (run[0], self._tapped.index(run[1].phone)))
        beats = sorted({beat for beat, _, _, _ in trip})
        chosen = {
            beat: self._transcribing.choose(BeatToHear(beat, tuple(levels for b, _, _, levels in trip if b == beat)))
            for beat in beats
        }
        windows = [replace(window, transcribed=window.phone in chosen[beat].transcribed) for beat, window, _, _ in trip]
        heard = await self._hear_trip(windows) if trip else []
        for beat in beats:
            at_beat = [(heard, missing) for (b, _, missing, _), heard in zip(trip, heard, strict=True) if b == beat]
            self._transcribing.take(
                chosen[beat],
                HeardBeat(
                    beat,
                    tuple(heard for heard, _ in at_beat),
                    tuple(gap for _, missing in at_beat for gap in missing),
                ),
            )
        self._getting_ready = [phone for phone in self._getting_ready if timeline.sending(phone)]
        for phone in [
            phone
            for phone in self._heard
            if not timeline.sending(phone) and not timeline.reached(phone, self._next_beat(phone))
        ]:
            self._heard.remove(phone)
            self._transcribing.heard_to_the_end(phone)

    def _next_beat(self, phone: str) -> Beat:
        beat = self._timeline.next_beat(phone)
        assert beat is not None, "a Phone being heard is placed"
        return beat

    def _windows_released(self, phone: str) -> list[tuple[Beat, tuple[Window, tuple[MissingAudio, ...], Levels]]]:
        """The Phone's Grid runs at every beat it has reached up to the last beat released, each with its beat."""
        runs = []
        while (beat := self._next_beat(phone)) <= self._last_beat_released and self._timeline.reached(phone, beat):
            runs.append((beat, self._timeline.window(phone)))
        return runs

    async def _hear_trip(self, windows: list[Window]) -> list[Heard]:
        """What the Listener heard in `windows`, one Shared trip, writing where the trip's time went as an App log
        entry (ADR 120)."""
        now = self._now()
        waited, self._waiting_since = now - (self._waiting_since or now), None
        behind = {
            phone: now - self._timeline.heard_until(phone) for phone in self._heard if self._timeline.sending(phone)
        }
        trip = await self._listener.hear(windows)
        entry = {
            "beats": sorted({Beat(window.beat).at for window in windows}),
            "windows": len(windows),
            "transcribed": sum(window.transcribed for window in windows),
            "waited": round(waited, 3),
            "behind": {phone: round(seconds, 3) for phone, seconds in behind.items()},
            **(asdict(trip.spent) if trip.spent else {}),
        }
        log.info("Shared trip %s", json.dumps(entry))
        return trip.heard
