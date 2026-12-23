"""Simulated Phones, each a short description of how one Phone behaves, played through a session together by Stand-in
Phones, each sending what it hears at its own rate on its own clock, raw, as a Phone does, so whoever plays Phones only
describes them."""

import asyncio
import math
from array import array
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import TypeAliasType

import numpy as np
from starlette.types import ASGIApp

from voicewell.played_table.connection import ClosedAs, Connection
from voicewell.played_table.stand_in_phone import Received, Shown, StandInPhone
from voicewell.shared import languages
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.phone_link.messages import GuestsPhone, HostsPhone, TimingCheck, ToPhone
from voicewell.shared.phone_link.paths_and_arrivals import (
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    named_audio_path,
)

# How often a Stand-in Phone sends what its Simulated Phone has heard since it last sent, in seconds, as a Phone page
# does.
SENDS_EVERY_SECONDS = 0.1

# What a Simulated Phone's mic hears, given the number of a sample, 0 at its tap, and the moment it hears that one and
# each after: those samples, whole numbers at a full scale of 32768; fewer, or none, once it has heard all it will.
type Mic = Callable[[int, np.ndarray], np.ndarray]


@dataclass(frozen=True)
class SimulatedPhone:
    """How one Phone behaves through a session, for a Stand-in Phone to play. Every moment is in seconds on the
    session's clock from when its table was seated, unless it says otherwise. Every tenth of a second from its tap, it
    sends everything it has heard since it last sent, but its Missing audio. Each "at its first send from then" happens
    before anything else in that send. Phones described alike behave alike."""

    hears: Mic
    # Samples a second it hears, on its own clock.
    rate: int = 48_000
    # When its person taps to record, on its own clock: it hears its first sample then, and says so at its next send.
    taps_at_own_clock: float = 0.0
    # Its own clock reads `clock_offset + t * (1 + drift_ppm / 1e6)` at moment `t`.
    clock_offset: float = 0.0
    drift_ppm: float = 0.0
    # How much later, in seconds of its own clock, it stamps its tap, as a page that learns of its audio late does.
    stamps_late_by: float = 0.0
    # Its Missing audio, in seconds of its own audio from its first sample.
    missing: tuple[tuple[float, float], ...] = ()
    # It arrives, and is let in, at its first send from then; a Host's Phone arrives as its table is seated.
    arrives_at: float = 0.0
    # It leaves at its first send from then, or else when its table's Stand-in Phones are done.
    leaves_at: float | None = None
    # It answers each timing check after a round trip drawn evenly from these seconds, at a moment drawn evenly within.
    round_trips: tuple[float, float] = (0.0, 0.0)
    seed: int = 0
    # Each a moment, a voice's number and a Voice name it asks the session to give, at its first send from then.
    names_voices: tuple[tuple[float, int, str], ...] = ()
    # It asks the session to end for everyone at its first send from then, after any names it gives then.
    ends_session_at: float | None = None
    # The language its reader chooses as My language as soon as it is let in, as the Phone page does, so reads in: by default
    # the first a session may hear, as for a phone whose device is in it; with none, it never chooses.
    reads_in: str | None = languages.speakable()[0]
    # Each a moment and a language its reader then chooses as My language instead, at its first send from then.
    speaks_from: tuple[tuple[float, str], ...] = ()

    def clock[T: (float, np.ndarray)](self, t: T) -> T:
        """What its own clock reads at moment `t`, or at each of several."""
        return self.clock_offset + t * (1 + self.drift_ppm / 1e6)

    def heard_at(self, moments: np.ndarray) -> np.ndarray:
        """The number of the sample it hears at each of `moments`, 0 at its tap and negative before it: also how many
        samples it has heard whole by then. What it sends and a Clip's audio composed for it go by this number."""
        return np.floor((self.clock(moments) - self.taps_at_own_clock) * self.rate).astype(int)

    def moments_of(self, samples: np.ndarray) -> np.ndarray:
        """The moment it hears each of `samples`, numbered from 0 at its tap: one a sample apart on its own clock."""
        return (self.taps_at_own_clock + samples / self.rate - self.clock_offset) / (1 + self.drift_ppm / 1e6)


def _sends(phone: SimulatedPhone, samples: np.ndarray) -> np.ndarray:
    """Whether `phone` sends each of `samples`, numbered as its `heard_at` numbers them: each from its tap on but its
    Missing audio."""
    sending: np.ndarray = samples >= 0
    for start_s, end_s in phone.missing:
        sending &= (samples < round(start_s * phone.rate)) | (samples >= round(end_s * phone.rate))
    return sending


class _Playing:
    """`phone` playing one Simulated Phone, `simulated`: tapping, sending what it has heard, answering timing checks and
    leaving."""

    def __init__(self, phone: StandInPhone, simulated: SimulatedPhone) -> None:
        self.phone = phone
        self._simulated = simulated
        self._random = np.random.default_rng(simulated.seed)
        self._tapped = False
        # How many of its samples it has heard by its last send, each sent but its Missing audio.
        self._sent = 0
        # Each timing check to answer, by when its answer arrives at the session, with when its own clock answered it.
        self._answers: list[tuple[float, TimingCheck, float]] = []
        # Each voice it is still to ask to name, from when, in the order asked.
        self._to_name = sorted(simulated.names_voices)
        # When it is still to ask the session to end, or None once it has, or never will.
        self._to_end = simulated.ends_session_at
        # Each language its reader is still to say it speaks, from when, in order.
        self._to_speak = sorted(simulated.speaks_from)

    def next_answer(self) -> float:
        """When the next answer to a timing check arrives at the session, or never if none is to."""
        return min((at for at, _, _ in self._answers), default=math.inf)

    async def catch_up(self, sent_at: float, now: float) -> None:
        """Does what its send at `sent_at` holds, and gives every timing-check answer due by `now`. Leaves after the
        send that reaches its leaving, or as soon as it finds the session closed either of its connections."""
        simulated = self._simulated
        heard = int(simulated.heard_at(np.array([sent_at]))[0])
        if self.phone.left or await self.phone.let_go_if_lost():
            return
        while self._to_name and self._to_name[0][0] <= sent_at:
            _, voice, name = self._to_name.pop(0)
            await self.phone.name_voice(voice, name)
        if self._to_end is not None and self._to_end <= sent_at:
            self._to_end = None
            await self.phone.end_session()
        while self._to_speak and self._to_speak[0][0] <= sent_at:
            _, language = self._to_speak.pop(0)
            await self.phone.speak(language)
        if heard < 0:
            return
        if not self._tapped:
            self._tapped = True
            await self.phone.tap(simulated.rate, simulated.taps_at_own_clock + simulated.stamps_late_by)
        sending = _sends(simulated, np.arange(self._sent, max(self._sent, heard)))
        # Each run of samples alike, sent or lost as Missing audio, as one stretch its Phone recorder numbers on.
        for run in np.split(np.arange(len(sending)), np.flatnonzero(np.diff(sending.astype(int))) + 1):
            if not len(run):
                continue
            first, after = self._sent + int(run[0]), self._sent + int(run[-1]) + 1
            if sending[run[0]]:
                await self.phone.record(self._heard(first, after))
            else:
                self.phone.lose(after - first)
        self._sent = max(self._sent, heard)
        due = [(check, answered_at) for at, check, answered_at in self._answers if at <= now]
        self._answers = [answer for answer in self._answers if answer[0] > now]
        for check, answered_at in due:
            await self.phone.answer(check, answered_at)
        if simulated.leaves_at is not None and sent_at >= simulated.leaves_at:
            self._answers = []
            await self.phone.leave()

    def _heard(self, first: int, after: int) -> array[int]:
        """Its samples numbered from `first` up to `after`, as its `heard_at` numbers them, as its mic hears them."""
        simulated = self._simulated
        moments = simulated.moments_of(np.arange(first, after))
        return array("h", np.asarray(simulated.hears(first, moments), dtype=np.int16).tobytes())

    async def answer_timing_checks(self, now: float) -> None:
        """Answers every timing check the session has sent by `now`, each arriving back after its own round trip,
        unless it has left."""
        if self.phone.left:
            return
        await self.phone.settled()
        if await self.phone.let_go_if_lost():
            return
        for check in self.phone.timing_checks():
            round_trip = float(self._random.uniform(*self._simulated.round_trips))
            answered_at = now + float(self._random.uniform(0, round_trip))
            self._answers.append((now + round_trip, check, self._simulated.clock(answered_at)))


class Table:
    """Stand-in Phones seated at a session, each playing one Simulated Phone, on the session's clock: the clock they
    were handed when seated, which only they move while they play."""

    def __init__(
        self,
        host: _Playing,
        seat_guest: Callable[[str, SimulatedPhone], Awaitable[_Playing]],
        clock: SteppedClock,
    ) -> None:
        # Each Phone at the table, in the order seated, or, while still to arrive, its name and Simulated Phone.
        self._places: list[_Playing | tuple[str, SimulatedPhone]] = [host]
        self._seat_guest = seat_guest
        self._clock = clock
        self._now = 0.0
        self._sends = 0

    async def seat_when_it_arrives(self, name: str, guest: SimulatedPhone) -> None:
        """Seats `guest` as a Guest's Phone named `name` now, or once the table plays to its arrival."""
        self._places.append(await self._seat_guest(name, guest) if guest.arrives_at <= 0 else (name, guest))

    @property
    def _playing(self) -> list[_Playing]:
        return [place for place in self._places if isinstance(place, _Playing)]

    @property
    def shown(self) -> list[tuple[Shown, ...]]:
        """For each Phone at the table, in the order seated, what it has shown, and from when, until now, or until it
        left; nothing while it is still to arrive."""
        return [place.phone.shown if isinstance(place, _Playing) else () for place in self._places]

    @property
    def received(self) -> list[tuple[Received, ...]]:
        """For each Phone at the table, in the order seated, every message it was sent on its text connection, and when
        it arrived, until now, or until it left; nothing while it is still to arrive."""
        return [place.phone.received if isinstance(place, _Playing) else () for place in self._places]

    @property
    def closed(self) -> list[tuple[ClosedAs, ...]]:
        """For each Phone at the table, in the order seated, how the session closed each of its connections it closed,
        the text one first; none while it is still to arrive."""
        return [place.phone.closed if isinstance(place, _Playing) else () for place in self._places]

    async def stop_recording(self) -> None:
        """Every Phone at the table that hasn't left stops recording, but stays, showing every line it is sent,
        until it leaves; one still to arrive never arrives."""
        for playing in self._playing:
            if not playing.phone.left:
                await playing.phone.stop_recording()

    async def name_voices(self, names: Mapping[int, str]) -> None:
        """The Host's Phone asks the session to give each voice of `names`, by its number, its Voice name, in turn,
        each once the session has dealt with the one before."""
        host = self._playing[0]
        for voice, name in names.items():
            await host.phone.name_voice(voice, name)

    async def play_until(self, seconds: float) -> None:
        """Plays every Phone at the table together through each moment up to `seconds` after it was seated: each send,
        each timing-check answer's arrival and each end of a sleep on the clock. A next call carries on from there."""
        while self._now <= seconds:
            sent_at = self._sends * SENDS_EVERY_SECONDS
            for index, place in enumerate(self._places):
                if not isinstance(place, _Playing) and place[1].arrives_at <= sent_at:
                    self._places[index] = await self._seat_guest(*place)
            for playing in self._playing:
                await playing.catch_up(sent_at, self._now)
            for playing in self._playing:
                await playing.answer_timing_checks(self._now)
            then = min(
                [
                    (self._sends + 1) * SENDS_EVERY_SECONDS,
                    *(p.next_answer() for p in self._playing),
                    self._now + self._clock.until_woken(),
                ]
            )
            if then == (self._sends + 1) * SENDS_EVERY_SECONDS:
                self._sends += 1
            await self._clock.step(then - self._now)
            self._now = then

    async def look_until(self, done: Awaitable[None]) -> None:
        """Waits for `done`, moving the clock on to each send, and each end of a sleep on it, until it is, every Phone
        at the table looking at each of those moments, as Phones that have stopped recording still look."""
        waiting = asyncio.ensure_future(done)
        while not waiting.done():
            # Lets the session deal with what is due now before the clock moves on.
            await asyncio.sleep(0)
            for playing in self._playing:
                playing.phone.look()
            then = min((self._sends + 1) * SENDS_EVERY_SECONDS, self._now + self._clock.until_woken())
            if then == (self._sends + 1) * SENDS_EVERY_SECONDS:
                self._sends += 1
            await self._clock.step(then - self._now)
            self._now = then
        await waiting


class StandInPhones:
    """Stand-in Phones joining the session whose web interface is `web`, in this event loop, on the session's clock,
    `clock`, which only they step, the session having started at `started`. Used with `async with`,
    every connection a Stand-in Phone still holds at its end is closed as a Phone going away closes it, in the order
    opened."""

    def __init__(self, web: ASGIApp, clock: SteppedClock, started: datetime) -> None:
        self._web = web
        self._clock = clock
        self._started = started
        # Every connection opened, in order, the refused ones among them.
        self._connections: list[Connection] = []

    async def __aenter__(self) -> "StandInPhones":
        return self

    async def __aexit__(self, *_: object) -> None:
        for connection in self._connections:
            await connection.let_go_of()

    async def _open(self, path: str, messages: TypeAliasType) -> Connection:
        connection = await Connection.opened(self._web, path, messages)
        self._connections.append(connection)
        return connection

    async def arrive(self, arrival: Arrival) -> StandInPhone:
        """A Stand-in Phone arriving at the session with `arrival`, let in and told its state. Raises ClosedBySession
        when the session closes its connection before telling it."""
        text = await self._open(arrival.path, ToPhone)
        told = await text.next()
        assert isinstance(told, HostsPhone | GuestsPhone), "the session sent a Phone a line before its state"
        return StandInPhone(self._open, text, told, self._now)

    def _now(self) -> float:
        """Now, in seconds on the session's clock from the session's start."""
        return (self._clock.now() - self._started).total_seconds()

    async def seat_simulated(self, host_pass: str, phones: Mapping[str, SimulatedPhone]) -> Table:
        """A table of Stand-in Phones to play `phones` from now, each Recording named by its Phone's name: the first as
        the Host's Phone, with `host_pass`, then Guests' Phones with its invite, each as it arrives."""

        async def seat(name: str, simulated: SimulatedPhone, arrival: Arrival) -> _Playing:
            phone = await self.arrive(arrival)
            if simulated.reads_in is not None:
                await phone.speak(simulated.reads_in)
            await phone.open_audio_at(named_audio_path(phone.told.audio_path, name))
            return _Playing(phone, simulated)

        (hosts_name, hosts), *guests = phones.items()
        assert hosts.arrives_at == 0, "the Host's Phone arrives as its table is seated"
        host = await seat(hosts_name, hosts, ArrivalWithHostPass(host_pass))
        assert isinstance(host.phone.told, HostsPhone), f"the Host's Phone was told {host.phone.told}"
        invite = ArrivalWithInvite(host.phone.told.invite)
        table = Table(host, lambda name, guest: seat(name, guest, invite), self._clock)
        for name, guest in guests:
            await table.seat_when_it_arrives(name, guest)
        return table
