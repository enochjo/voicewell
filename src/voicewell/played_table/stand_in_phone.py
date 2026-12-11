"""The Phone link's Phone end in Python, the Stand-in Phone: a Phone played by code instead of a person, joined to a
session's web interface in memory exactly as a Phone page joins it, through the Phone link's own messages; and the
Simulated Phone, a short description of how one Phone behaves, which Stand-in Phones play through a session together,
each sending what it hears at its own rate on its own clock, raw, as a Phone does (ADRs 111, 163), so whoever plays
Phones only describes them. No program Voicewell deploys loads it.

It is built in three layers, each kept apart from the others: the in-memory connection, which carries what each end
sends and reads nothing; the Stand-in Phone, which reads and writes on it as the Phone page does and holds its Phone
recorder to the duties the Phone link states; and the Simulated Phone as it is played, a Stand-in Phone that also
has its own clock, its stalls, its Missing audio and its faults, and records only through the Stand-in Phone's
duties.
"""

import asyncio
import json
import math
import typing
from array import array
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TypeAliasType

import numpy as np
from starlette.types import ASGIApp, Message

from voicewell.clock.stepped import SteppedClock
from voicewell.phone_link.audio_frame import AudioFrame
from voicewell.phone_link.closes import SERVER_FAILED, ClosedAs, closed_as
from voicewell.phone_link.what_shows import LineSent, LineShown, bubbles_shown, lines_shown
from voicewell.phone_link.messages import (
    Bubble,
    BubbleEnded,
    Corrected,
    FromPhone,
    FromPhoneOnText,
    GuestsPhone,
    HostsPhone,
    LineSaved,
    LiveLine,
    LiveLineEnded,
    NameVoice,
    PhoneState,
    ReadingLanguageChosen,
    TimingCheck,
    ToPhone,
    ToRecorder,
    UNCHOSEN_READING_LANGUAGE,
    VoiceChanged,
    VoiceNamed,
)
from voicewell.phone_link.paths_and_arrivals import Arrival, ArrivalWithHostPass, ArrivalWithInvite, named_audio_path
from voicewell.phone_link.phone_recorder import PhoneRecorder
from voicewell.phone_link.reading_rule import as_sent, read_exactly

__all__ = [
    "ClosedAs",
    "ClosedBySession",
    "Mic",
    "Received",
    "Shown",
    "SimulatedPhone",
    "StandInPhone",
    "StandInPhones",
    "Table",
]

# How often a Stand-in Phone sends what its Simulated Phone has heard since it last sent, in seconds, as a Phone page
# does.
SENDS_EVERY_SECONDS = 0.1

# How a web server closes a connection whose app ends without closing it, when the app didn't fail; when it did, with
# the Phone link's SERVER_FAILED.
_ENDED_NORMALLY = 1000


class ClosedBySession(Exception):
    """The session closed a Stand-in Phone's connection, and the Stand-in Phone named the close as a Phone page does,
    as `close`: one the Session app makes, or DROPPED for any other."""

    def __init__(self, close: ClosedAs) -> None:
        super().__init__(close)
        self.close = close


@dataclass(frozen=True)
class Shown:
    """What a Phone showed from `at`, in seconds on the session's clock from the session's start, until it next
    showed something else: the `lines` shown, Saved lines and Live lines, in order; each voice's Voice name, by the
    voice's number, of those it was told; the `bubbles` shown, in its Reading language, in order; and the Saved lines,
    by id, and the Bubbles, by id, a correction it was told of as it showed them changed, which it highlights for a
    moment."""

    at: float
    lines: tuple[LineShown, ...]
    names: Mapping[int, str] = field(default_factory=dict)
    bubbles: tuple[Bubble, ...] = ()
    corrected: tuple[int, ...] = ()
    bubbles_corrected: tuple[int, ...] = ()


@dataclass(frozen=True)
class Received:
    """A message a Phone was sent on its text connection, `message`, and `at`, in seconds on the session's clock from
    the session's start, the moment it arrived, as the Phone looked."""

    at: float
    message: ToPhone

    @staticmethod
    def read_message(sent: object) -> ToPhone:
        """`sent`, a message as it was sent, read back as the Phone page reads it, failing on one that is no message."""
        message = read_exactly(json.dumps(sent), ToPhone)
        if message is None:
            raise ValueError(f"{sent} is no message a Phone is sent")
        return typing.cast(ToPhone, message)


class _Connection:
    # One connection opened to a session's web interface at `path`, in memory, in this event loop, as a Phone's
    # browser opens it. It only carries what each end sends, as sent, and reads none of it. Once the session's end is
    # done with it without closing it, it closes as a web server closes it then.

    def __init__(self, web: ASGIApp, path: str) -> None:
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
        self._to_session: asyncio.Queue[Message] = asyncio.Queue()
        self._from_session: asyncio.Queue[Message] = asyncio.Queue()
        self._serving: asyncio.Task[None] | None = None
        # Whether the session has taken a message it may not yet have dealt with: it has once it asks for the next.
        self._session_dealing = False
        self._session_closed = False
        self.closed = False

    async def open(self) -> None:
        await self._to_session.put({"type": "websocket.connect"})
        self._serving = asyncio.create_task(self._serve())
        self._serving.add_done_callback(self._session_done)
        accepted = await self._from_session.get()
        assert accepted["type"] == "websocket.accept", f"the session didn't accept a Stand-in Phone: {accepted}"

    async def _serve(self) -> None:
        await self._web(self._scope, self._receive, self._sent)

    async def _receive(self) -> Message:
        if self._session_dealing:
            self._session_dealing = False
            self._to_session.task_done()
        message = await self._to_session.get()
        self._session_dealing = True
        return message

    async def _sent(self, message: Message) -> None:
        self._session_closed |= message["type"] == "websocket.close"
        await self._from_session.put(message)

    def _session_done(self, serving: "asyncio.Task[None]") -> None:
        # Once the session is done with the connection, having closed it or seen it close, it deals with nothing more
        # sent on it, so nothing more is waited for.
        if self._session_dealing:
            self._session_dealing = False
            self._to_session.task_done()
        while not self._to_session.empty():
            self._to_session.get_nowait()
            self._to_session.task_done()
        if not (self._session_closed or self.closed):
            failed = serving.cancelled() or serving.exception() is not None
            self._from_session.put_nowait(
                {"type": "websocket.close", "code": SERVER_FAILED if failed else _ENDED_NORMALLY}
            )

    async def arrival(self) -> Message:
        """The next thing the session sends, as sent."""
        return await self._from_session.get()

    def arrived(self) -> list[Message]:
        """Everything the session has sent and nobody has yet taken, as sent, in order."""
        arrived = []
        while not self._from_session.empty():
            arrived.append(self._from_session.get_nowait())
        return arrived

    def _session_gone(self) -> bool:
        return self._serving is not None and self._serving.done()

    async def settled(self) -> None:
        """Returns once the session has dealt with everything sent on this connection so far."""
        if not self._session_gone():
            await self._to_session.join()

    async def send(self, sent: str | bytes) -> None:
        """Sends `sent` as one message, as text or binary. Once the session is done with the connection, what is sent
        on it goes nowhere."""
        if self._session_gone():
            return
        await self._to_session.put(
            {"type": "websocket.receive", "text": sent}
            if isinstance(sent, str)
            else {"type": "websocket.receive", "bytes": sent}
        )

    async def close(self) -> None:
        """Closes the connection as a Phone going away does, once, and waits until the session is done with it."""
        if self.closed:
            return
        self.closed = True
        await self._to_session.put({"type": "websocket.disconnect", "code": 1000})
        assert self._serving is not None
        await self._serving


def _as_browser_writes(value: object) -> object:
    return int(value) if isinstance(value, float) and value.is_integer() else value


class _PhonesEnd:
    # A Phone's end of one connection that the session sends `messages` on, reading and writing as the Phone page does:
    # what it can't read it drops, and a close it names as the page does, the Phone link's way.

    def __init__(self, connection: _Connection, messages: TypeAliasType) -> None:
        self._connection = connection
        self._messages = messages
        # What it has read and not yet handed on, in order, and how the session closed the connection, once it has.
        self._read: list[object] = []
        self._closed_as: ClosedAs | None = None

    def _take(self, arrived: Message) -> None:
        if arrived["type"] == "websocket.close":
            self._closed_as = closed_as(arrived.get("code", _ENDED_NORMALLY))
        elif (text := arrived.get("text")) is not None and (read := read_exactly(text, self._messages)) is not None:
            self._read.append(read)

    def closed_as(self) -> ClosedAs | None:
        """How the session closed the connection, as the page names it, once it has, or None while it hasn't."""
        for arrived in self._connection.arrived():
            self._take(arrived)
        return self._closed_as

    async def next(self) -> object:
        """The next message the session sends that the page can read. Raises ClosedBySession when the session closes
        the connection first."""
        while not self._read and self._closed_as is None:
            self._take(await self._connection.arrival())
        if self._closed_as is not None:
            raise ClosedBySession(self._closed_as)
        return self._read.pop(0)

    def waiting(self) -> list[object]:
        """Every message the session has sent that the page can read and that hasn't yet been handed on, in order.
        Raises ClosedBySession when the session has closed the connection."""
        if (closed := self.closed_as()) is not None:
            raise ClosedBySession(closed)
        waiting, self._read = self._read, []
        return waiting

    async def send(self, message: FromPhone | FromPhoneOnText | AudioFrame | str | bytes) -> None:
        """Sends `message` as the page writes it: a message or a stretch of audio, or text or a binary message that is
        none, as it stands."""
        if isinstance(message, AudioFrame):
            await self._connection.send(message.written())
        elif isinstance(message, str | bytes):
            await self._connection.send(message)
        else:
            # Written as a browser writes it, a whole number without a point, such as a tap when its clock reads 0.
            await self._connection.send(
                json.dumps({name: _as_browser_writes(value) for name, value in as_sent(message).items()})
            )

    async def settled(self) -> None:
        """Returns once the session has dealt with everything sent on this connection so far."""
        await self._connection.settled()

    @property
    def let_go(self) -> bool:
        """Whether the Phone has let go of this connection."""
        return self._connection.closed

    async def let_go_of(self) -> None:
        """Lets go of this connection, as a Phone going away does, once the session is done with it."""
        await self._connection.close()


class StandInPhone:
    """A Phone played by code instead of a person, joined to a session's web interface in memory exactly as a Phone
    page joins it, through the Phone link's own messages, and reacting as the page does to whatever arrives: what it
    can't read it drops, a close the Session app doesn't make it takes as DROPPED, and once either of its connections
    is closed it lets go of both and sends nothing more. What it sends on its audio connection is only ever what the
    Simulated Phone it plays says, its Phone recorder held to the duties the Phone link states; whoever holds it
    otherwise only opens that connection, reads its timing checks and leaves.

    `told` is the state the session told it when it was let in. It is told its state once; every line it is sent
    after, it shows as the Phone link says a Phone shows its lines, from whenever it looks, and records what it showed
    and from when, on the session's clock, as `now` reads it.
    """

    def __init__(
        self,
        open_at: Callable[[str], Awaitable[_Connection]],
        text: _PhonesEnd,
        told: PhoneState,
        now: Callable[[], float],
    ) -> None:
        # Opens a connection at a path under the Session address, as its Stand-in Phones open each.
        self._open_at = open_at
        self._text = text
        self._audio: _PhonesEnd | None = None
        # Its Phone recorder, once it has tapped to record.
        self._recorder: PhoneRecorder | None = None
        self.told = told
        self._now = now
        # What it has shown, and from when, in order: nothing, from when it was let in, at first.
        self._shown: list[Shown] = [Shown(now(), ())]
        # Every message it was sent on its text connection, in arrival order: its state, as it was let in, at first.
        self._received: list[Received] = [Received(self._shown[0].at, told)]

    async def open_audio_at(self, path: str) -> None:
        """Opens this Phone's audio connection at `path`, under the Session address, rather than where its state
        says. One the session refuses is closed by it, which settled() waits for and timing_checks() then reports."""
        self._audio = _PhonesEnd(await self._open_at(path), ToRecorder)

    @property
    def _audio_connection(self) -> _PhonesEnd:
        assert self._audio is not None, "a Stand-in Phone used its audio connection before opening it"
        return self._audio

    def _session_lost(self) -> ClosedAs | None:
        """How the session closed either of its connections, as the page names it, or None while it has closed
        neither: the text connection first, as the page hears of it first. Until then, it shows each line that has
        arrived."""
        lost = self._text.closed_as()
        if lost is None:
            self._show(self._text.waiting())
        if lost is None and self._audio is not None:
            lost = self._audio.closed_as()
        return lost

    def _show(self, told: list[object]) -> None:
        """Shows each line, Voice name and Bubble in `told`, what arrived on its text connection since it last looked,
        in order: a voice's name as last told."""
        # The page takes its state only while joining; told it again, it fails, so the Stand-in Phone does too.
        assert all(
            isinstance(
                message,
                LineSaved | LiveLine | LiveLineEnded | VoiceChanged | VoiceNamed | Corrected | Bubble | BubbleEnded,
            )
            for message in told
        ), f"the session told a Phone its state again: {told}"
        self._received.extend(Received(self._now(), typing.cast(ToPhone, message)) for message in told)
        last = self._shown[-1]
        lines_told = [
            message for message in told if not isinstance(message, VoiceNamed | Corrected | Bubble | BubbleEnded)
        ]
        lines = lines_shown([*last.lines, *typing.cast(list[LineSent], lines_told)])
        names = {**last.names, **{named.voice: named.name for named in told if isinstance(named, VoiceNamed)}}
        bubbles = bubbles_shown(
            [*last.bubbles, *(message for message in told if isinstance(message, Bubble | BubbleEnded))]
        )
        corrected = tuple(line for message in told if isinstance(message, Corrected) for line in message.lines)
        bubbles_corrected = tuple(one for message in told if isinstance(message, Corrected) for one in message.bubbles)
        if (lines, names, bubbles) != (last.lines, last.names, last.bubbles) or corrected or bubbles_corrected:
            self._shown.append(Shown(self._now(), lines, names, bubbles, corrected, bubbles_corrected))

    @property
    def shown(self) -> tuple[Shown, ...]:
        """What this Phone has shown, and from when, in order, from when it was let in until now, or until it left: it
        shows every line that has arrived by when it last looked, and looks now."""
        self.look()
        return tuple(self._shown)

    @property
    def received(self) -> tuple[Received, ...]:
        """Every message this Phone was sent on its text connection, and when it arrived, in arrival order, from its
        state as it was let in until now, or until it left; it looks now."""
        self.look()
        return tuple(self._received)

    def look(self) -> None:
        """Looks now, unless it has left, showing every line and Bubble that has arrived."""
        if not self.left:
            self._session_lost()

    async def _let_go_if_lost(self) -> bool:
        """Whether it has left; once the session has closed either of its connections, it lets go of both, as the
        page does, and has left."""
        if not self.left and self._session_lost() is not None:
            await self.leave()
        return self.left

    async def _tap(self, rate: float, at: float) -> None:
        """Taps to record, its mic recording at `rate` from when its own clock read `at`, and says so first."""
        self._recorder, tapped = PhoneRecorder.tap_to_record(rate, at)
        await self._audio_connection.send(tapped)

    async def _record(self, samples: array[int]) -> None:
        """Sends `samples`, the next stretch its mic heard, numbered on by its Phone recorder."""
        assert self._recorder is not None, "a Stand-in Phone recorded before it tapped to record"
        self._recorder, first_sample = self._recorder.heard(len(samples))
        if len(samples):
            await self._audio_connection.send(AudioFrame(first_sample, samples))

    def _lose(self, count: int) -> None:
        """Numbers on by its Phone recorder the next `count` samples its mic heard, which are lost on the way, as
        Missing audio is, and never arrive."""
        assert self._recorder is not None, "a Stand-in Phone recorded before it tapped to record"
        self._recorder, _ = self._recorder.heard(count)

    async def name_voice(self, voice: int, name: str) -> None:
        """Asks the session, as a person at the Phone would, to give the voice numbered `voice` the Voice name `name`,
        and returns once the session has dealt with it."""
        await self._text.send(NameVoice(voice, name))
        await self._text.settled()

    async def _answer(self, check: TimingCheck, at: float) -> None:
        """Answers `check`, when its own clock reads `at`."""
        await self._audio_connection.send(PhoneRecorder.answer_timing_check(check, at))

    async def _send_out_of_turn(self, sent: AudioFrame | str | bytes) -> None:
        """Sends `sent` on its audio connection as it stands, outside its Phone recorder's duties, as a faulty Phone
        page might: audio before its tap, text that is no message, or a binary message that is no stretch of audio."""
        await self._audio_connection.send(sent)

    async def settled(self) -> None:
        """Returns once the session has dealt with everything this Phone has sent on its audio connection so far."""
        await self._audio_connection.settled()

    @property
    def closed(self) -> tuple[ClosedAs, ...]:
        """How the session has closed each of this Phone's connections it has closed, its text connection's first."""
        ends = (self._text, self._audio)
        return tuple(closed for end in ends if end is not None and (closed := end.closed_as()) is not None)

    def timing_checks(self) -> list[TimingCheck]:
        """Every timing check the session has sent this Phone that it hasn't yet collected, in the order sent. Raises
        ClosedBySession once the session has closed either of its connections."""
        if (lost := self._session_lost()) is not None:
            raise ClosedBySession(lost)
        return typing.cast(list[TimingCheck], self._audio_connection.waiting())

    @property
    def left(self) -> bool:
        """Whether this Phone has left."""
        return self._text.let_go

    async def stop_recording(self) -> None:
        """Stops recording, closing its audio connection once the session is done with it, but stays, showing every
        line it is sent, until it leaves."""
        await self._audio_connection.let_go_of()

    async def leave(self) -> None:
        """Leaves as a Phone going away does, closing its audio connection and then its text connection, each once the
        session is done with it."""
        if self._text.closed_as() is None:
            self._show(self._text.waiting())
        if self._audio is not None:
            await self._audio.let_go_of()
        await self._text.let_go_of()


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
        self._connections: list[_Connection] = []

    async def __aenter__(self) -> "StandInPhones":
        return self

    async def __aexit__(self, *_: object) -> None:
        for connection in self._connections:
            await connection.close()

    async def _open(self, path: str) -> _Connection:
        connection = _Connection(self._web, path)
        self._connections.append(connection)
        await connection.open()
        return connection

    async def arrive(self, arrival: Arrival) -> StandInPhone:
        """A Stand-in Phone arriving at the session with `arrival`, let in and told its state. Raises ClosedBySession,
        with the close as the Stand-in Phone names it, when the session closes its connection before telling it."""
        text, told = await self._let_in(arrival)
        return StandInPhone(self._open, text, told, self._now)

    def _now(self) -> float:
        """Now, in seconds on the session's clock from the session's start."""
        return (self._clock.now() - self._started).total_seconds()

    async def _let_in(self, arrival: Arrival) -> tuple[_PhonesEnd, PhoneState]:
        # A Phone's text connection, opened with `arrival`, and the state the session told it when it let it in.
        text = _PhonesEnd(await self._open(arrival.path), ToPhone)
        told = await text.next()
        assert isinstance(told, HostsPhone | GuestsPhone), "the session sent a Phone a line before its state"
        return text, told

    async def seat_simulated(self, host_pass: str, phones: Mapping[str, "SimulatedPhone"]) -> "Table":
        """A table of Stand-in Phones, one for each of `phones` in order, each let in, telling the session its Reading
        language if its reader chooses one, with its audio connection open where its state says, naming its Recording
        by its name in `phones`, to play it on the session's clock from now: the first as the Host's Phone, arriving
        with `host_pass` now, then each as a Guest's Phone, arriving with the invite the Host's Phone is told, now or,
        as its Simulated Phone says, once the table plays to its arrival. Nothing else is sent until the table
        plays."""
        (hosts_name, hosts), *guests = phones.items()
        assert hosts.arrives_at == 0, "the Host's Phone arrives as its table is seated"
        text, told = await self._let_in(ArrivalWithHostPass(host_pass))
        assert isinstance(told, HostsPhone), f"the Host's Phone was told {told}"
        invite = told.invite

        async def seat(name: str, simulated: SimulatedPhone, text: _PhonesEnd, told: PhoneState) -> _Playing:
            if simulated.reads_in is not None:
                await text.send(ReadingLanguageChosen(simulated.reads_in))
                await text.settled()
            playing = _Playing(self._open, text, told, self._now, simulated)
            await playing.open_audio_at(named_audio_path(told.audio_path, name))
            return playing

        async def seat_guest(name: str, simulated: SimulatedPhone) -> _Playing:
            return await seat(name, simulated, *await self._let_in(ArrivalWithInvite(invite)))

        table = Table([await seat(hosts_name, hosts, text, told)], seat_guest, self._clock)
        for name, guest in guests:
            await table.seat_when_it_arrives(name, guest)
        return table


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
    page does, also sends everything it hears from when it arrives until its tap, each tenth of a second's
    stretch numbered from 0. One that `sends_unreadable`, as a faulty Phone page might, also sends, with each send
    from its tap on and before anything else in it, text that is no message the Phone link defines. One that `states_rate`, as a faulty or hostile Phone page might,
    states that rate in its tap rather than `rate`, which it still hears at. One that sends malformed audio from
    `sends_malformed_at`, as a faulty Phone page might, sends at its first send from then, before any audio in it, a
    binary message too short to be a stretch of audio. One that `jumps_ahead`, a moment and a number of seconds, as a
    faulty or hostile Phone page might, numbers on its Recording by that many seconds of audio never heard at its first
    send from then, before any audio in it. It answers each
    timing check after a round trip drawn evenly from `round_trips`, in seconds, and at a moment drawn evenly within
    that trip, the draws seeded by `seed`, so a Phone described alike answers alike. Through each of its `stalls` it goes
    quiet, sending and answering nothing, then sends everything it held back. It arrives, and is let in, at its first
    send from `arrives_at` on, a Host's Phone as its table is seated; it leaves at its first send from `leaves_at` on,
    or otherwise when its table's Stand-in Phones are done. For each of `names_voices`, a moment, a voice's number and
    a Voice name, it asks the session to give that voice that name at its first send from that moment on, before
    anything else it sends then, once let in and until it leaves. Its reader chooses to read in `reads_in`, a Reading
    language's code, as soon as it is let in, or, with none, never chooses, so reads English.
    """

    hears: Mic
    rate: int = 48_000
    taps_at_own_clock: float = 0.0
    clock_offset: float = 0.0
    drift_ppm: float = 0.0
    stamps_late_by: float = 0.0
    sends_before_its_tap: bool = False
    sends_unreadable: bool = False
    states_rate: float | None = None
    sends_malformed_at: float | None = None
    jumps_ahead: tuple[float, float] | None = None
    missing: tuple[tuple[float, float], ...] = ()
    stalls: tuple[tuple[float, float], ...] = ()
    arrives_at: float = 0.0
    leaves_at: float | None = None
    round_trips: tuple[float, float] = (0.0, 0.0)
    seed: int = 0
    names_voices: tuple[tuple[float, int, str], ...] = ()
    reads_in: str | None = None

    @property
    def reading_language(self) -> str:
        """The Reading language its reader reads in: `reads_in`, or, with none, English, as a Phone reads until it
        chooses."""
        return self.reads_in or UNCHOSEN_READING_LANGUAGE

    def clock[T: (float, np.ndarray)](self, t: T) -> T:
        """What its own clock reads at moment `t`, or at each of several."""
        return self.clock_offset + t * (1 + self.drift_ppm / 1e6)

    def heard_at(self, moments: np.ndarray) -> np.ndarray:
        """The number of the sample it hears at each of `moments`, counting from 0 at its tap, negative before it,
        which is also how many samples it has heard whole by then. What it sends, how its Stand-in Phone plays it and
        how a Test clip's audio is composed for it all go by this numbering."""
        return np.floor((self.clock(moments) - self.taps_at_own_clock) * self.rate).astype(int)

    def moments_of(self, samples: np.ndarray) -> np.ndarray:
        """The moment it hears each of `samples`, numbered as `heard_at` numbers them: one a sample apart on its own
        clock from its tap."""
        return (self.taps_at_own_clock + samples / self.rate - self.clock_offset) / (1 + self.drift_ppm / 1e6)


def _sends(phone: SimulatedPhone, samples: np.ndarray) -> np.ndarray:
    """Whether `phone` sends each of `samples`, numbered as its `heard_at` numbers them: each from its tap on but its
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
    '{"kind": "timing_check_answered", "number": 1.5, "at": 0}',
    '{"kind": "timing_check_answered", "number": true, "at": 0}',
    '{"kind": "timing_check_answered", "number": 1, "at": 0, "late": true}',
)


class _Playing(StandInPhone):
    """A Stand-in Phone playing one Simulated Phone, `simulated`: tapping, sending what it has heard, answering timing
    checks, stalling and leaving, each through its Stand-in Phone's own duties."""

    def __init__(
        self,
        open_at: Callable[[str], Awaitable[_Connection]],
        text: _PhonesEnd,
        told: PhoneState,
        now: Callable[[], float],
        simulated: SimulatedPhone,
    ) -> None:
        super().__init__(open_at, text, told, now)
        self._simulated = simulated
        self._random = np.random.default_rng(simulated.seed)
        self._tapped = False
        self._sent_malformed = False
        self._jumped = False
        # How many of its samples it has heard by its last send, each sent but its Missing audio; before its tap, as
        # its `heard_at` numbers them, from when it arrived.
        self._sent = (
            int(simulated.heard_at(np.array([simulated.arrives_at]))[0]) if simulated.sends_before_its_tap else 0
        )
        # Each timing check to answer, by when its answer arrives at the session, with when its own clock answered it.
        self._answers: list[tuple[float, TimingCheck, float]] = []
        # Each voice it is still to ask to name, from when, in the order asked.
        self._to_name = sorted(simulated.names_voices)

    def _quiet(self, sent_at: float) -> bool:
        return self.left or any(start < sent_at < end for start, end in self._simulated.stalls)

    def next_answer(self, sent_at: float) -> float:
        """When the next answer to a timing check arrives at the session, or never while it is quiet at the latest
        send, at `sent_at`, holding its answers back."""
        return math.inf if self._quiet(sent_at) else min((at for at, _, _ in self._answers), default=math.inf)

    async def catch_up(self, sent_at: float, now: float) -> None:
        """Asks to name each voice it is to name by the latest send, at `sent_at`; taps once its tap is reached by that
        send, then sends everything heard since, up to then, but its Missing audio; and every answer to a timing check
        that has arrived by `now`. Leaves after the send that reaches its leaving, or as soon as it finds the session
        closed either of its connections."""
        phone = self._simulated
        heard = int(phone.heard_at(np.array([sent_at]))[0])
        if self._quiet(sent_at) or await self._let_go_if_lost():
            return
        while self._to_name and self._to_name[0][0] <= sent_at:
            _, voice, name = self._to_name.pop(0)
            await self.name_voice(voice, name)
        if heard < 0:
            if phone.sends_before_its_tap and heard > self._sent:
                await self._send_out_of_turn(AudioFrame(0, self._heard(self._sent, heard)))
                self._sent = heard
            return
        if phone.sends_unreadable:
            for text in _UNREADABLE:
                await self._send_out_of_turn(text)
        if not self._tapped:
            self._tapped = True
            self._sent = 0
            stated = phone.rate if phone.states_rate is None else phone.states_rate
            await self._tap(stated, phone.taps_at_own_clock + phone.stamps_late_by)
        if phone.sends_malformed_at is not None and sent_at >= phone.sends_malformed_at and not self._sent_malformed:
            self._sent_malformed = True
            await self._send_out_of_turn(b"\x00\x00\x00")
        if phone.jumps_ahead is not None and sent_at >= phone.jumps_ahead[0] and not self._jumped:
            self._jumped = True
            self._lose(round(phone.jumps_ahead[1] * phone.rate))
        sending = _sends(phone, np.arange(self._sent, max(self._sent, heard)))
        # Each run of samples alike, sent or lost as Missing audio, as one stretch its Phone recorder numbers on.
        for run in np.split(np.arange(len(sending)), np.flatnonzero(np.diff(sending.astype(int))) + 1):
            if not len(run):
                continue
            first, after = self._sent + int(run[0]), self._sent + int(run[-1]) + 1
            if sending[run[0]]:
                await self._record(self._heard(first, after))
            else:
                self._lose(after - first)
        self._sent = max(self._sent, heard)
        due = [(check, answered_at) for at, check, answered_at in self._answers if at <= now]
        self._answers = [answer for answer in self._answers if answer[0] > now]
        for check, answered_at in due:
            await self._answer(check, answered_at)
        if phone.leaves_at is not None and sent_at >= phone.leaves_at:
            self._answers = []
            await self.leave()

    def _heard(self, first: int, after: int) -> array[int]:
        """Its samples numbered from `first` up to `after`, as its `heard_at` numbers them, as its mic hears them."""
        phone = self._simulated
        moments = phone.moments_of(np.arange(first, after))
        return array("h", np.asarray(phone.hears(first, moments), dtype=np.int16).tobytes())

    async def answer_timing_checks(self, sent_at: float, now: float) -> None:
        """Answers every timing check the session has sent by `now`, each arriving back after its own round trip,
        unless it is quiet at the latest send, at `sent_at`."""
        if self._quiet(sent_at):
            return
        await self.settled()
        if await self._let_go_if_lost():
            return
        for check in self.timing_checks():
            round_trip = float(self._random.uniform(*self._simulated.round_trips))
            answered_at = now + float(self._random.uniform(0, round_trip))
            self._answers.append((now + round_trip, check, self._simulated.clock(answered_at)))


class Table:
    """Stand-in Phones seated at a session, each playing one Simulated Phone, on the session's clock: the clock they
    were handed when seated, which only they move while they play."""

    def __init__(
        self,
        seated: list["_Playing"],
        seat_guest: Callable[[str, SimulatedPhone], Awaitable["_Playing"]],
        clock: SteppedClock,
    ) -> None:
        # Each Phone at the table, in the order seated, or, while still to arrive, its name and Simulated Phone.
        self._places: list[_Playing | tuple[str, SimulatedPhone]] = list(seated)
        self._seat_guest = seat_guest
        self._clock = clock
        self._now = 0.0
        self._sends = 0

    async def seat_when_it_arrives(self, name: str, guest: SimulatedPhone) -> None:
        """Seats `guest` as a Guest's Phone named `name` now, or once the table plays to its arrival."""
        self._places.append(await self._seat_guest(name, guest) if guest.arrives_at <= 0 else (name, guest))

    @property
    def _playing(self) -> list["_Playing"]:
        return [place for place in self._places if isinstance(place, _Playing)]

    @property
    def shown(self) -> list[tuple[Shown, ...]]:
        """For each Phone at the table, in the order seated, what it has shown, and from when, until now, or until it
        left; nothing while it is still to arrive."""
        return [place.shown if isinstance(place, _Playing) else () for place in self._places]

    @property
    def received(self) -> list[tuple[Received, ...]]:
        """For each Phone at the table, in the order seated, every message it was sent on its text connection, and when
        it arrived, until now, or until it left; nothing while it is still to arrive."""
        return [place.received if isinstance(place, _Playing) else () for place in self._places]

    @property
    def closed(self) -> list[tuple[ClosedAs, ...]]:
        """For each Phone at the table, in the order seated, how the session has closed each of its connections it
        has closed, its text connection's first; none while it is still to arrive. A Phone the session closed a
        connection of sends nothing more."""
        return [place.closed if isinstance(place, _Playing) else () for place in self._places]

    async def stop_recording(self) -> None:
        """Every Phone at the table that hasn't left stops recording, but stays, showing every line it is sent,
        until it leaves; one still to arrive never arrives."""
        for playing in self._playing:
            if not playing.left:
                await playing.stop_recording()

    async def name_voices(self, names: Mapping[int, str]) -> None:
        """The Host's Phone asks the session to give each voice of `names`, by its number, its Voice name, in turn,
        each once the session has dealt with the one before."""
        host = self._playing[0]
        for voice, name in names.items():
            await host.name_voice(voice, name)

    async def play_until(self, seconds: float) -> None:
        """Plays every Phone at the table, together, through every moment up to `seconds` after the table was seated,
        each moment at once on the clock, and then moves the clock on to the next moment, where the next call starts.
        A moment is each send, every tenth of a second, each arrival of an answer to a timing check, and each end of
        a sleep on the clock, such as a translator's. At each moment every Phone that arrives by its send is let in
        first, then every Phone sends what it has to send, the session deals with all of it, and then every Phone
        takes up the timing checks it has been sent. While the clock is paused, the table waits for it."""
        while self._now <= seconds:
            sent_at = self._sends * SENDS_EVERY_SECONDS
            for index, place in enumerate(self._places):
                if not isinstance(place, _Playing) and place[1].arrives_at <= sent_at:
                    self._places[index] = await self._seat_guest(*place)
            for playing in self._playing:
                await playing.catch_up(sent_at, self._now)
            for playing in self._playing:
                await playing.answer_timing_checks(sent_at, self._now)
            then = min(
                [
                    (self._sends + 1) * SENDS_EVERY_SECONDS,
                    *(p.next_answer(sent_at) for p in self._playing),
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
                playing.look()
            then = min((self._sends + 1) * SENDS_EVERY_SECONDS, self._now + self._clock.until_woken())
            if then == (self._sends + 1) * SENDS_EVERY_SECONDS:
                self._sends += 1
            await self._clock.step(then - self._now)
            self._now = then
        await waiting
