"""The Phone link's Phone end in Python, the Stand-in Phone: a Phone played by code instead of a person, joined to a
session's web interface in memory exactly as a Phone page joins it, through the Phone link's own messages; and the
Simulated Phone, a short description of how one Phone behaves, which Stand-in Phones play through a session together,
each sending what it hears at its own rate on its own clock, raw, as a Phone does (ADRs 40, 65), so whoever plays
Phones only describes them. No program Voicewell deploys loads it.
"""

import asyncio
import contextlib
import json
import math
import typing
from array import array
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import TypeAliasType

import numpy as np
from starlette.types import ASGIApp, Message

from voicewell.clock import Clock
from voicewell.phone_link import (
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    AudioFrame,
    Close,
    FromPhone,
    HostsPhone,
    TappedToRecord,
    TimingCheck,
    TimingCheckAnswered,
    ToPhone,
    ToRecorder,
    as_sent,
    read_exactly,
)

__all__ = ["ClosedBySession", "Mic", "SimulatedPhone", "StandInPhone", "StandInPhones", "Table"]

# How often a Stand-in Phone sends what its Simulated Phone has heard since it last sent, in seconds, as a Phone page
# does.
SENDS_EVERY_SECONDS = 0.1


class ClosedBySession(Exception):
    """The session closed a Stand-in Phone's connection, as `close`."""

    def __init__(self, close: Close) -> None:
        super().__init__(close)
        self.close = close


def _as_browser_writes(value: object) -> object:
    return int(value) if isinstance(value, float) and value.is_integer() else value


class _Connection:
    # One connection a Stand-in Phone opens to a session's web interface at `path`, made in this event loop as a
    # Phone's browser makes it. Every message the session sends on it is read as one of `messages`; anything else
    # stops the Stand-in Phone with an error naming what arrived.

    def __init__(self, web: ASGIApp, path: str, messages: TypeAliasType) -> None:
        address, _, query = path.partition("?")
        self._scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "ws",
            "server": ("session.voicewell.stand-in", 443),
            "client": ("stand-in-phone", 1),
            "root_path": "",
            "path": address,
            "raw_path": address.encode(),
            "query_string": query.encode(),
            "headers": [],
            "subprotocols": [],
        }
        self._web = web
        self._messages = messages
        self._to_session: asyncio.Queue[Message] = asyncio.Queue()
        self._from_session: asyncio.Queue[Message] = asyncio.Queue()
        self._serving: asyncio.Task[None] | None = None
        # Whether the session has taken a message it may not yet have dealt with: it has once it asks for the next.
        self._session_dealing = False
        self.closed = False

    async def open(self) -> None:
        await self._to_session.put({"type": "websocket.connect"})
        self._serving = asyncio.create_task(self._serve())
        self._serving.add_done_callback(self._session_done)
        accepted = await self._from_session.get()
        assert accepted["type"] == "websocket.accept", f"the session didn't accept a Stand-in Phone: {accepted}"

    async def _serve(self) -> None:
        await self._web(self._scope, self._receive, self._from_session.put)

    async def _receive(self) -> Message:
        if self._session_dealing:
            self._to_session.task_done()
        message = await self._to_session.get()
        self._session_dealing = True
        return message

    def _session_done(self, _: object) -> None:
        # Once the session is done with the connection, having closed it or seen it close, it deals with nothing more
        # sent on it, so nothing more is waited for.
        if self._session_dealing:
            self._session_dealing = False
            self._to_session.task_done()
        while not self._to_session.empty():
            self._to_session.get_nowait()
            self._to_session.task_done()

    def _message_in(self, sent: Message) -> object:
        if sent["type"] == "websocket.close":
            if sent["code"] not in {close.value for close in Close}:
                raise ValueError(f"the session closed a Stand-in Phone with no Close the Phone link defines: {sent}")
            raise ClosedBySession(Close(sent["code"]))
        read = None
        if sent.get("text") is not None:
            # Text that isn't JSON is no message either, and is named below with what else can't be read.
            with contextlib.suppress(json.JSONDecodeError):
                read = read_exactly(json.loads(sent["text"]), self._messages)
        if read is None:
            raise ValueError(f"a Stand-in Phone can't read what the session sent it: {sent}")
        return read

    async def next(self) -> object:
        """The next message the session sends. Raises ClosedBySession when the session closes the connection."""
        return self._message_in(await self._from_session.get())

    def waiting(self) -> list[object]:
        """Every message the session has sent and the Stand-in Phone hasn't yet read. Raises ClosedBySession when the
        session has closed the connection."""
        messages = []
        while not self._from_session.empty():
            messages.append(self._message_in(self._from_session.get_nowait()))
        return messages

    async def settled(self) -> None:
        """Returns once the session has dealt with everything sent on this connection so far."""
        await self._to_session.join()

    async def send(self, message: FromPhone | AudioFrame | str) -> None:
        if isinstance(message, AudioFrame):
            await self._to_session.put({"type": "websocket.receive", "bytes": message.written()})
        elif isinstance(message, str):
            await self._to_session.put({"type": "websocket.receive", "text": message})
        else:
            # Written as a browser writes it, a whole number without a point, such as a tap when its clock reads 0.
            sent = {name: _as_browser_writes(value) for name, value in as_sent(message).items()}
            await self._to_session.put({"type": "websocket.receive", "text": json.dumps(sent)})

    async def close(self) -> None:
        """Closes the connection as a Phone going away does, once, and waits until the session is done with it."""
        if self.closed:
            return
        self.closed = True
        await self._to_session.put({"type": "websocket.disconnect", "code": 1000})
        assert self._serving is not None
        await self._serving


class StandInPhone:
    """A Phone played by code instead of a person, joined to a session's web interface in memory exactly as a Phone
    page joins it, through the Phone link's own messages. What it sends on its audio connection is only ever what the
    Simulated Phone it plays says; whoever holds it otherwise only opens that connection, reads its timing checks and
    leaves.

    `told` is the state the session told it when it was let in.
    """

    def __init__(self, phones: "StandInPhones", text: _Connection, told: ToPhone) -> None:
        self._phones = phones
        self._text = text
        self._audio: _Connection | None = None
        self.told = told

    async def open_audio_at(self, path: str) -> None:
        """Opens this Phone's audio connection at `path`, under the Session address, rather than where its state
        says. One the session refuses is closed by it, which settled() waits for and timing_checks() then reports."""
        self._audio = await self._phones._open(path, ToRecorder)

    @property
    def _recorder(self) -> _Connection:
        assert self._audio is not None, "a Stand-in Phone used its audio connection before opening it"
        return self._audio

    async def _send(self, message: FromPhone | AudioFrame | str) -> None:
        """Sends `message` on this Phone's audio connection: its tap to record, a stretch of its Recording, an answer
        to a timing check, or text that is none of these, as it stands."""
        await self._recorder.send(message)

    async def settled(self) -> None:
        """Returns once the session has dealt with everything this Phone has sent on its audio connection so far."""
        await self._recorder.settled()

    def timing_checks(self) -> list[TimingCheck]:
        """Every timing check the session has sent this Phone that it hasn't yet collected, in the order sent. Raises
        ClosedBySession once the session has closed its audio connection."""
        return typing.cast(list[TimingCheck], self._recorder.waiting())

    @property
    def left(self) -> bool:
        """Whether this Phone has left."""
        return self._text.closed

    async def leave(self) -> None:
        """Leaves as a Phone going away does, closing its audio connection and then its text connection, each once the
        session is done with it."""
        if self._audio is not None:
            await self._audio.close()
        await self._text.close()


class StandInPhones:
    """Stand-in Phones joining the session whose web interface is `web`, in this event loop. Used with `async with`,
    every connection a Stand-in Phone still holds at its end is closed as a Phone going away closes it, in the order
    opened."""

    def __init__(self, web: ASGIApp) -> None:
        self._web = web
        # Every connection opened, in order, the refused ones among them.
        self._connections: list[_Connection] = []

    async def __aenter__(self) -> "StandInPhones":
        return self

    async def __aexit__(self, *_: object) -> None:
        for connection in self._connections:
            await connection.close()

    async def _open(self, path: str, messages: TypeAliasType) -> _Connection:
        connection = _Connection(self._web, path, messages)
        self._connections.append(connection)
        await connection.open()
        return connection

    async def arrive(self, arrival: Arrival) -> StandInPhone:
        """A Stand-in Phone arriving at the session with `arrival`, let in and told its state. Raises ClosedBySession,
        with its Close, when the session refuses it."""
        text = await self._open(arrival.path, ToPhone)
        return StandInPhone(self, text, typing.cast(ToPhone, await text.next()))

    async def seat_simulated(
        self, host_pass: str, phones: Sequence["SimulatedPhone"], clock: Clock, taps: Callable[[int], None]
    ) -> "Table":
        """A table of Stand-in Phones, one for each of `phones` in order, each let in with its audio connection open
        where its state says, to play it on the session's clock, `clock`, from now: the first as the Host's Phone,
        arriving with `host_pass`, then each as a Guest's Phone, arriving with the invite the Host's Phone is told.
        Nothing is sent until the table plays. As each Phone sends its tap to record, `taps` is handed its place in
        `phones`, counting from 0, before the session can have read the tap."""
        hosts_phone = await self.arrive(ArrivalWithHostPass(host_pass))
        assert isinstance(hosts_phone.told, HostsPhone), f"the Host's Phone was told {hosts_phone.told}"
        seated = [hosts_phone]
        for _ in phones[1:]:
            seated.append(await self.arrive(ArrivalWithInvite(hosts_phone.told.invite)))
        for stand_in in seated:
            await stand_in.open_audio_at(stand_in.told.audio_path)
        playing = [
            _Playing(phone, stand_in, partial(taps, place))
            for place, (phone, stand_in) in enumerate(zip(phones, seated, strict=True))
        ]
        return Table(playing, clock)


# What a Simulated Phone's mic picks up, given the number of a sample, counting from its first after its tap, negative
# before it, and the moments on the session's clock, in seconds, at which it hears that sample and each after it, one
# a sample apart on its own clock: those samples, each a whole number from -32768 to 32767, the mic's full scale being
# 32768; fewer, or none, once it has heard all it will.
type Mic = Callable[[int, np.ndarray], np.ndarray]


@dataclass(frozen=True)
class SimulatedPhone:
    """How one Phone behaves through a session, for a Stand-in Phone to play. Every moment is in seconds on the
    session's clock from when its table was seated, unless it says otherwise.

    It hears as `hears` says, `rate` samples a second on its own clock, which reads
    `clock_offset + t * (1 + drift_ppm / 1e6)` at moment `t`. Its person taps to record when its own clock reads
    `taps_at_own_clock`, which is when it hears its first sample, and it tells the session so at its first send from
    then on, stamping its tap `stamps_late_by` seconds of its own clock later than that, as a page that learns of its
    audio late does.

    Every tenth of a second from its tap, it sends everything it has heard since it last sent, but its Missing audio,
    `missing`, in seconds of its own audio from its first sample. One that `sends_before_its_tap`, as a faulty Phone
    page does, also sends everything it hears from when its table is seated until its tap, each tenth of a second's
    stretch numbered from 0. One that `sends_unreadable`, as a faulty Phone page might, also sends, with each send
    from its tap on and before anything else in it, text that is no message the Phone link defines. It answers each
    timing check after a round trip drawn evenly from `round_trips`, in seconds, and at a moment drawn evenly within
    that trip, the draws seeded by `seed`, so a Phone described alike answers alike. Through each of its `stalls` it goes quiet, sending and answering nothing,
    then sends everything it held back. It leaves at its first send from `leaves_at` on, or otherwise when its table's
    Stand-in Phones are done.
    """

    hears: Mic
    rate: int = 48_000
    taps_at_own_clock: float = 0.0
    clock_offset: float = 0.0
    drift_ppm: float = 0.0
    stamps_late_by: float = 0.0
    sends_before_its_tap: bool = False
    sends_unreadable: bool = False
    missing: tuple[tuple[float, float], ...] = ()
    stalls: tuple[tuple[float, float], ...] = ()
    leaves_at: float | None = None
    round_trips: tuple[float, float] = (0.0, 0.0)
    seed: int = 0

    def clock[T: (float, np.ndarray)](self, t: T) -> T:
        """What its own clock reads at moment `t`, or at each of several."""
        return self.clock_offset + t * (1 + self.drift_ppm / 1e6)

    def samples_sent_at(self, moments: np.ndarray) -> np.ndarray:
        """The sample it hears at each of `moments` that it sends, each numbered from 0 at its tap, in the order of
        `moments`: none before its tap nor in its Missing audio. Its mic may have fewer."""
        samples = _heard_at(self, moments)
        sent: np.ndarray = samples[_sends(self, samples)]
        return sent


# How a Simulated Phone numbers its samples, which both what it sends and how its Stand-in Phone plays it go by.


def _heard_at(phone: SimulatedPhone, moments: np.ndarray) -> np.ndarray:
    """The number of the sample `phone` hears at each of `moments`, counting from 0 at its tap, negative before it,
    which is also how many samples it has heard whole by then."""
    return np.floor((phone.clock(moments) - phone.taps_at_own_clock) * phone.rate).astype(int)


def _sends(phone: SimulatedPhone, samples: np.ndarray) -> np.ndarray:
    """Whether `phone` sends each of `samples`, numbered as `_heard_at` numbers them: each from its tap on but its
    Missing audio."""
    sending: np.ndarray = samples >= 0
    for start_s, end_s in phone.missing:
        sending &= (samples < round(start_s * phone.rate)) | (samples >= round(end_s * phone.rate))
    return sending


# Text a faulty Phone page might send that is no message the Phone link defines: not JSON, not an object, no kind, a
# field missing, a number written as text, a boolean for a number, and a field too many.
_UNREADABLE = (
    "tapped",
    "[]",
    '{"rate": 48000, "at": 0}',
    '{"kind": "tapped_to_record", "rate": 48000}',
    '{"kind": "tapped_to_record", "rate": "48000", "at": 0}',
    '{"kind": "timing_check_answered", "number": true, "at": 0}',
    '{"kind": "timing_check_answered", "number": 1, "at": 0, "late": true}',
)


class _Playing:
    """One Simulated Phone as its Stand-in Phone plays it: tapping, sending what it has heard, answering timing checks,
    stalling and leaving."""

    def __init__(self, phone: SimulatedPhone, stand_in: StandInPhone, taps: Callable[[], None]) -> None:
        self._phone = phone
        self._stand_in = stand_in
        self._taps = taps
        self._random = np.random.default_rng(phone.seed)
        self._tapped = False
        # How many of its samples it has heard by its last send, each sent but its Missing audio; before its tap, as
        # `_heard_at` numbers them, from when its table was seated.
        self._sent = int(_heard_at(phone, np.array([0.0]))[0]) if phone.sends_before_its_tap else 0
        # Each timing check's answer, by when it arrives at the session.
        self._answers: list[tuple[float, TimingCheckAnswered]] = []

    def _quiet(self, sent_at: float) -> bool:
        return self._stand_in.left or any(start < sent_at < end for start, end in self._phone.stalls)

    def next_answer(self, sent_at: float) -> float:
        """When the next answer to a timing check arrives at the session, or never while it is quiet at the latest
        send, at `sent_at`, holding its answers back."""
        return math.inf if self._quiet(sent_at) else min((at for at, _ in self._answers), default=math.inf)

    async def catch_up(self, sent_at: float, now: float) -> None:
        """Taps once its tap is reached by the latest send, at `sent_at`, then sends everything heard since, up to
        then, but its Missing audio; and every answer to a timing check that has arrived by `now`. Leaves after the
        send that reaches its leaving."""
        phone = self._phone
        heard = int(_heard_at(phone, np.array([sent_at]))[0])
        if self._quiet(sent_at):
            return
        if heard < 0:
            if phone.sends_before_its_tap and heard > self._sent:
                await self._stand_in._send(AudioFrame(0, self._heard(self._sent, heard)))
                self._sent = heard
            return
        if phone.sends_unreadable:
            for text in _UNREADABLE:
                await self._stand_in._send(text)
        if not self._tapped:
            self._tapped = True
            self._sent = 0
            self._taps()
            await self._stand_in._send(TappedToRecord(phone.rate, phone.taps_at_own_clock + phone.stamps_late_by))
        sending = _sends(phone, np.arange(self._sent, max(self._sent, heard)))
        # Each run of samples sent, as one stretch of the Recording.
        edges = np.flatnonzero(np.diff(np.concatenate([[False], sending, [False]]).astype(int)))
        for first, after in zip(edges[::2] + self._sent, edges[1::2] + self._sent, strict=True):
            samples = self._heard(int(first), int(after))
            if len(samples):
                await self._stand_in._send(AudioFrame(int(first), samples))
        self._sent = max(self._sent, heard)
        due = [answer for at, answer in self._answers if at <= now]
        self._answers = [(at, answer) for at, answer in self._answers if at > now]
        for answer in due:
            await self._stand_in._send(answer)
        if phone.leaves_at is not None and sent_at >= phone.leaves_at:
            self._answers = []
            await self._stand_in.leave()

    def _heard(self, first: int, after: int) -> array[int]:
        """Its samples numbered from `first` up to `after`, as `_heard_at` numbers them, as its mic hears them."""
        phone = self._phone
        moments = (phone.taps_at_own_clock + np.arange(first, after) / phone.rate - phone.clock_offset) / (
            1 + phone.drift_ppm / 1e6
        )
        return array("h", np.asarray(phone.hears(first, moments), dtype=np.int16).tobytes())

    async def answer_timing_checks(self, sent_at: float, now: float) -> None:
        """Answers every timing check the session has sent by `now`, each arriving back after its own round trip,
        unless it is quiet at the latest send, at `sent_at`."""
        if self._quiet(sent_at):
            return
        await self._stand_in.settled()
        for check in self._stand_in.timing_checks():
            round_trip = float(self._random.uniform(*self._phone.round_trips))
            answered_at = now + float(self._random.uniform(0, round_trip))
            self._answers.append((now + round_trip, TimingCheckAnswered(check.number, self._phone.clock(answered_at))))


class Table:
    """Stand-in Phones seated at a session, each playing one Simulated Phone, on the session's clock: the clock they
    were handed when seated, which only they move while they play."""

    def __init__(self, playing: list[_Playing], clock: Clock) -> None:
        self._playing = playing
        self._clock = clock
        self._now = 0.0
        self._sends = 0

    async def play_until(self, seconds: float) -> None:
        """Plays every Phone at the table, together, through every moment up to `seconds` after the table was seated,
        each moment at once on the clock, and then moves the clock on to the next moment, where the next call starts.
        A moment is each send, every tenth of a second, and each arrival of an answer to a timing check. At each
        moment every Phone sends what it has to send, the session deals with all of it, and then every Phone takes up
        the timing checks it has been sent."""
        while self._now <= seconds:
            sent_at = self._sends * SENDS_EVERY_SECONDS
            for playing in self._playing:
                await playing.catch_up(sent_at, self._now)
            for playing in self._playing:
                await playing.answer_timing_checks(sent_at, self._now)
            then = min([(self._sends + 1) * SENDS_EVERY_SECONDS, *(p.next_answer(sent_at) for p in self._playing)])
            if then == (self._sends + 1) * SENDS_EVERY_SECONDS:
                self._sends += 1
            await self._clock.sleep(then - self._now)
            self._now = then
