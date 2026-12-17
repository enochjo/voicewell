"""Hearing: every Phone's Recording laid on the session's clock and heard by the Listener at the beats of the Hearing
grid, every placed Phone together in Shared trips, with what was heard handed on."""

import asyncio
import json
import logging
from dataclasses import asdict, dataclass
from typing import Protocol

from voicewell.clock import Clock
from voicewell.hearing.listener import DiarizerChances, Guesses, Heard, Listener, SpeakerTurn, Voiceprint, Window
from voicewell.hearing.listener.replay import (
    FORMAT as STORED_OUTPUTS_FORMAT,
    HeardWith,
    StoredModelOutputs,
    StoredModelOutputsMaker,
    Replay,
    Replayed,
    heard_with,
)
from voicewell.hearing.timeline import Beat, JumpedPastAwayLimit, Levels, MissingAudio, Timeline
from voicewell.phone_link import Recording

__all__ = [
    "DROWNED_WORD",
    "DrownedWord",
    "STORED_OUTPUTS_FORMAT",
    "HeardWith",
    "StoredModelOutputs",
    "StoredModelOutputsMaker",
    "Replay",
    "Replayed",
    "heard_with",
    "DiarizerChances",
    "Heard",
    "Beat",
    "HeardBeat",
    "Levels",
    "Hearing",
    "Listener",
    "MissingAudio",
    "Guesses",
    "SpeakerTurn",
    "Voiceprint",
]

log = logging.getLogger(__name__)

# How a Drowned word is written as a word: in what a reader is shown and in speech to translate.
DROWNED_WORD = "…"


@dataclass(frozen=True)
class DrownedWord:
    """A Drowned word: at a spot where a word was said but none heard there is likely, each word heard there with its
    chance of being what was said, likeliest first; the chance that `nothing` was said there; and its Guessed word,
    once a guess replaced it."""

    heard: tuple[tuple[str, float], ...]
    nothing: float
    guess: str | None = None


# How long past a beat, in session seconds, a Shared trip waits for a Phone that hasn't sent audio up to it before
# going without it. An unmeasured starting value.
STALL_SECONDS = 1.0


@dataclass(frozen=True)
class HeardBeat:
    """What the Listener heard of some placed Phones at `beat`. `missing` holds each stretch of their Missing audio
    that starts in the beat's middle stretch or later in the window; a later one comes again at the next beat.
    `levels` holds how loud each Phone was since its last beat, so its levels follow on without gaps or overlaps."""

    beat: Beat
    heard: tuple[Heard, ...]
    missing: tuple[MissingAudio, ...]
    levels: tuple[Levels, ...]


class Transcribing(Protocol):
    """What Hearing hands what it hears to."""

    def take(self, heard: HeardBeat) -> None:
        """Takes what was heard at a beat, every Phone heard there with its turns and the speech model's guesses. Each
        Phone's beats are taken in order; a Phone heard late at a beat is taken there after the others were."""
        ...

    def heard_to_the_end(self, phone: str) -> None:
        """The Recording of the Phone named `phone` has ended and every beat of it has been taken: nothing more of it
        will be heard."""
        ...


class Hearing:
    """Hears every Phone's Recording through `listener` from its tap to record, on beats counted from when Hearing is
    made, its levels measured over `level_seconds` each. Each Phone's beats go to `transcribing` in order, then word
    that it was heard to the end. A trip waits a short while for a lagging Phone, which catches up in later trips. Each
    trip writes one App log entry of where its time went; if hearing fails, the session is lost."""

    def __init__(self, listener: Listener, clock: Clock, transcribing: Transcribing, level_seconds: float) -> None:
        self._listener = listener
        self._clock = clock
        self._transcribing = transcribing
        self._started = clock.now()
        self._timeline = Timeline(level_seconds)
        self._tapped: list[str] = []
        self._getting_ready: list[str] = []
        self._heard: list[str] = []
        self._last_beat_released = Beat(0)
        self._waiting_since: float | None = None
        self._hearing: asyncio.Task[None] | None = None
        self._handed_in = asyncio.Event()
        self._lost = asyncio.Event()

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, which starts now, until it ends. If taking it fails or its audio jumps past the Away
        limit, it alone ends there, as if its Phone had left, and one App log entry says why."""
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
        """Hears every ready beat until no Phone records or is still to be heard; a failure loses the session."""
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
        windows = [window for _, window, _, _ in trip]
        heard = await self._hear_trip(windows) if trip else []
        for beat in beats:
            at_beat = [
                (heard, missing, levels)
                for (b, _, missing, levels), heard in zip(trip, heard, strict=True)
                if b == beat
            ]
            self._transcribing.take(
                HeardBeat(
                    beat,
                    tuple(heard for heard, _, _ in at_beat),
                    tuple(gap for _, missing, _ in at_beat for gap in missing),
                    tuple(levels for _, _, levels in at_beat),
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
        """What the Listener heard in `windows`, one Shared trip, with an App log entry of where its time went."""
        now = self._now()
        waited, self._waiting_since = now - (self._waiting_since or now), None
        behind = {
            phone: now - self._timeline.heard_until(phone) for phone in self._heard if self._timeline.sending(phone)
        }
        trip = await self._listener.hear(windows)
        entry = {
            "beats": sorted({Beat(window.beat).at for window in windows}),
            "windows": len(windows),
            "waited": round(waited, 3),
            "behind": {phone: round(seconds, 3) for phone, seconds in behind.items()},
            **(asdict(trip.spent) if trip.spent else {}),
        }
        log.info("Shared trip %s", json.dumps(entry))
        return trip.heard
