"""The Phone link: both ends of every Phone connection, with every message between the Session app and a Phone
defined once, here (ADR 40). At the Session app's end it serves each Phone connection and asks the Session app
one question about each caller, whether it is let in as the Host's Phone or a Guest's Phone, through the interface the
Session app hands it.

Each Phone let in is told, with its state, where to open its audio connection, on which it says when it taps to
record, at what rate it records and when its own clock heard its first sample, and then sends its numbered audio and
answers the timing checks it is sent; the Phone link hands that Recording to the Session app as it arrives.

Its Phone's end, in Python, is the Stand-in Phone: a Phone played by code instead of a person, joining a session's
web interface in memory exactly as a Phone page does, for the session tests and the Bench.

It also holds both ends of every Phone page ask, each defined once here: where on the Front desk the Phone page asks
it and every answer it may get, each answer named by its kind (ADR 69). At the Front desk's end it answers each ask
through the job its definition names, from the jobs the Front desk's startup hands it. A new ask is its definition and
the job that answers it, and nothing else.
"""

import asyncio
import contextlib
import dataclasses
import enum
import json
import secrets
import struct
import typing
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeAliasType
from urllib.parse import urlencode

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import BaseRoute, Route, WebSocketRoute
from starlette.types import ASGIApp, Message
from starlette.websockets import WebSocket, WebSocketDisconnect

__all__ = [
    "Admission",
    "Arrival",
    "ArrivalWithHostPass",
    "ArrivalWithInvite",
    "AudioFrame",
    "Close",
    "ClosedBySession",
    "FromPhone",
    "FrontDeskJobs",
    "GuestsPhone",
    "HostsPhone",
    "PHONE_PAGE_ASKS",
    "Phone",
    "PhoneJobs",
    "PhonePageAsk",
    "Recording",
    "START_SESSION",
    "SessionStart",
    "StandInPhone",
    "StandInPhones",
    "StartFailed",
    "TappedToRecord",
    "TimingCheck",
    "TimingCheckAnswered",
    "ToPhone",
    "ToRecorder",
    "WayIn",
    "as_sent",
    "phone_connections",
    "phone_page_asks",
]

# Where a Phone opens its text connection, under the Session address.
TEXT_CONNECTION_PATH = "/phone"
# Where a Phone opens its audio connection, under the Session address, with the key its state gives (ADR 8).
AUDIO_CONNECTION_PATH = "/phone/audio"


@dataclass(frozen=True)
class HostsPhone:
    """Tells a Phone that its session is ready and it is the Host's Phone, with the session's invite, which lets any
    other Phone that arrives with it in as a Guest's Phone while the session runs, and the path under the Session
    address where this Phone alone opens its audio connection."""

    invite: str
    audio_path: str
    kind: Literal["hosts_phone"] = "hosts_phone"


@dataclass(frozen=True)
class GuestsPhone:
    """Tells a Phone that its session is ready and it is a Guest's Phone, with the path under the Session address
    where this Phone alone opens its audio connection."""

    audio_path: str
    kind: Literal["guests_phone"] = "guests_phone"


# Every message the Session app sends a Phone: its state, one kind for each state a Phone can be in (ADR 40).
type ToPhone = HostsPhone | GuestsPhone


@dataclass(frozen=True)
class TimingCheck:
    """Asks a Phone, on its audio connection, the time on its own clock, to be answered at once with
    TimingCheckAnswered carrying the same `number`."""

    number: int
    kind: Literal["timing_check"] = "timing_check"


# Every message the Session app sends a Phone on its audio connection.
type ToRecorder = TimingCheck


@dataclass(frozen=True)
class TappedToRecord:
    """Tells the session, as the first message on a Phone's audio connection, that the person tapped to record, and
    the rate the Phone records at, in samples a second, such as 48000 or 44100 (ADR 67). The Phone's Recording starts
    here: its first sample is the first it heard after the tap, which it heard when its own clock read `at`.

    A Phone's own clock reads in seconds from any starting point it likes, the same one for every message it sends.
    """

    rate: int
    at: float
    kind: Literal["tapped_to_record"] = "tapped_to_record"


@dataclass(frozen=True)
class TimingCheckAnswered:
    """Answers the TimingCheck numbered `number`, sent as soon as it arrived, with the time on the Phone's own clock
    when it answered, `at`, in seconds from the same starting point as its TappedToRecord's."""

    number: int
    at: float
    kind: Literal["timing_check_answered"] = "timing_check_answered"


# Every message a Phone sends as text on its audio connection.
type FromPhone = TappedToRecord | TimingCheckAnswered


def kinds_of(messages: TypeAliasType) -> list[type]:
    """Each kind of message in `messages`, a type alias of one dataclass or a union of them, in the order defined."""
    return list(typing.get_args(messages.__value__) or (messages.__value__,))


def _read(text: str, messages: TypeAliasType) -> object | None:
    # The message `text` sends, as the one of `messages` its kind names, or None when its kind is none of theirs.
    message = json.loads(text)
    for kind in kinds_of(messages):
        if message.get("kind") == kind_of(kind):
            names = [field.name for field in dataclasses.fields(kind) if field.name != "kind"]
            read: object = kind(**{name: message[name] for name in names})
            return read
    return None


def _read_exactly(body: object, messages: TypeAliasType) -> object | None:
    # The one of `messages` that `body`, JSON as received, is exactly: an object with its kind and every other field it
    # defines, each of the type defined, and no other field. None when `body` is none of them.
    for kind in kinds_of(messages):
        types = typing.get_type_hints(kind)
        if (
            isinstance(body, dict)
            and body.get("kind") == kind_of(kind)
            and sorted(body) == sorted(types)
            and all(isinstance(body[name], types[name]) for name in types if name != "kind")
        ):
            read: object = kind(**body)
            return read
    return None


def _read_from_phone(text: str) -> FromPhone | None:
    # Anything else a Phone sends as text is no message the Phone link defines, and is dropped.
    return typing.cast(FromPhone | None, _read(text, FromPhone))


# How an AudioFrame is laid out: its first sample's number, then its samples, each little-endian.
_FRAME_NUMBER = struct.Struct("<I")
_FRAME_SAMPLE = struct.Struct("<h")


@dataclass(frozen=True)
class AudioFrame:
    """One stretch of a Phone's Recording, sent on its audio connection after TappedToRecord, in the order heard.

    Its first sample's number counts its place within the Recording, counting from 0 at the tap, so the next stretch's
    is this one's plus its length. Its `samples` are at the Recording's rate, one channel, each a whole number from
    -32768 to 32767, the mic's full scale being 32768, kept as 16-bit numbers in the machine's own byte order, so they
    can be read straight from their bytes.
    """

    first_sample: int
    samples: array[int]

    def written(self) -> bytes:
        """This stretch as a Phone sends it, one binary message, which the session reads back as the same stretch."""
        return _FRAME_NUMBER.pack(self.first_sample) + self.samples.tobytes()

    @classmethod
    def _read(cls, data: bytes) -> "AudioFrame":
        samples = array("h")
        assert samples.itemsize == _FRAME_SAMPLE.size
        samples.frombytes(data[_FRAME_NUMBER.size :])
        (first_sample,) = _FRAME_NUMBER.unpack_from(data)
        return cls(first_sample, samples)


class Close(enum.Enum):
    """Every way the Session app closes a Phone connection, each named for what the Phone should make of it;
    the Session app closes with no other. Its value is the close's code, as a Phone receives it.
    """

    # Its link doesn't let it into this session.
    NOT_LET_IN = 4003


def as_sent(message: ToPhone | ToRecorder | FromPhone) -> dict[str, object]:
    """`message` as it is sent, to a Phone or by one: one JSON object, its fields by name, `kind` among them."""
    return dataclasses.asdict(message)


class _Arriving:
    @property
    def path(self) -> str:
        """Where a Phone arriving with this opens its text connection, under the Session address."""
        return f"{TEXT_CONNECTION_PATH}?{urlencode(dataclasses.asdict(typing.cast(Any, self)))}"


@dataclass(frozen=True)
class ArrivalWithHostPass(_Arriving):
    """A Phone arriving at the session with its Host pass, to be let in as the Host's Phone."""

    host_pass: str


@dataclass(frozen=True)
class ArrivalWithInvite(_Arriving):
    """A Phone arriving at the session with the session's invite, to be let in as a Guest's Phone."""

    invite: str


# What a Phone arrives at the session with: its Host pass or the session's invite.
type Arrival = ArrivalWithHostPass | ArrivalWithInvite


def _read_arrival(query: Mapping[str, str]) -> Arrival:
    for arrival in typing.get_args(Arrival.__value__):
        names = [field.name for field in dataclasses.fields(arrival)]
        if all(name in query for name in names):
            return typing.cast(Arrival, arrival(**{name: query[name] for name in names}))
    # A Phone that arrives with neither arrives with an empty Host pass, which lets no Phone in.
    return ArrivalWithHostPass("")


@dataclass(frozen=True)
class WayIn:
    """What sends the Host's Phone into a session: where it connects, the Session address, and the Host pass it
    arrives with."""

    session_address: str
    host_pass: str
    kind: Literal["way_in"] = "way_in"


@dataclass(frozen=True)
class StartFailed:
    """That a session couldn't start, with `why` in words for the Host. No GPU was left running."""

    why: str
    kind: Literal["start_failed"] = "start_failed"


# Every answer to starting a session: the Host's way in, or that it couldn't start.
type SessionStart = WayIn | StartFailed


class FrontDeskJobs(Protocol):
    """The jobs that answer the Phone page asks, handed to the Phone link by the Front desk's startup. Each job is
    declared here with every answer it may give, and named by its ask's definition."""

    async def start_session(self) -> SessionStart:
        """Starts a session and answers with the Host's way in, or that it couldn't start."""
        ...


# Every Phone page ask, in the order defined, each answered by the Front desk (ADR 69). Only defining an ask adds to it.
PHONE_PAGE_ASKS: "list[PhonePageAsk[Any]]" = []


@dataclass(frozen=True)
class PhonePageAsk[Answer]:
    """One Phone page ask: where on the Front desk it is asked, how, and the job of the Front desk's that answers it,
    whose answers are every answer the ask may get, each named by its kind. Defining an ask adds it to
    PHONE_PAGE_ASKS, so the Front desk answers it and the browser half carries it.
    """

    method: Literal["POST"]
    # Where the ask is made, under the Front desk's address.
    path: str
    # The job that answers the ask, as FrontDeskJobs declares it. It answers with a type alias of one dataclass or a
    # union of them, each of text fields and a `kind` naming it, sent as one JSON object with the same field names.
    answered_by: Callable[[FrontDeskJobs], Awaitable[Answer]]

    def __post_init__(self) -> None:
        # Defining an ask is what has the Front desk answer it, so no ask is ever left without a route (ADR 69).
        PHONE_PAGE_ASKS.append(self)

    @property
    def name(self) -> str:
        """The ask's name, its job's, which the browser half gives it in camel case."""
        return self.answered_by.__name__

    @property
    def answers(self) -> TypeAliasType:
        """Every answer the ask may get, as its job declares them."""
        answers = typing.get_type_hints(self.answered_by)["return"]
        assert isinstance(answers, TypeAliasType), f"{self.name} doesn't answer with a type alias"
        return answers

    async def answer(self, jobs: FrontDeskJobs) -> Answer:
        """The answer the Front desk gives, from its own job in `jobs` that this ask names."""
        job: Callable[[], Awaitable[Answer]] = getattr(jobs, self.name)
        return await job()

    def read(self, body: object) -> Answer:
        """The answer in `body`, JSON as received. Raises ValueError when `body` isn't exactly one of the answers."""
        answer = _read_exactly(body, self.answers)
        if answer is None:
            raise ValueError(f"not an answer to {self.method} {self.path}: {body!r}")
        return typing.cast(Answer, answer)

    def written(self, answer: Answer) -> dict[str, object]:
        """`answer` as JSON to send, `kind` among its fields, which `read` reads back as the same answer."""
        return dataclasses.asdict(typing.cast(Any, answer))


def kind_of(named: type) -> str:
    """The kind that names `named`, a message to a Phone or an answer to a Phone page ask."""
    (kind,) = typing.get_args(typing.get_type_hints(named)["kind"])
    return str(kind)


# Starting a session, for the Host's Phone: answered with the Host's way in, or that the session couldn't start.
START_SESSION = PhonePageAsk("POST", "/sessions", FrontDeskJobs.start_session)


def phone_page_asks(jobs: FrontDeskJobs) -> list[BaseRoute]:
    """The routes of the Front desk's web interface where the Phone page asks, one per Phone page ask at the place its
    definition gives, each answered through `jobs` with its answer named by its kind.
    """

    def route(ask: PhonePageAsk[Any]) -> BaseRoute:
        async def answer(request: Request) -> JSONResponse:
            return JSONResponse(ask.written(await ask.answer(jobs)))

        return Route(ask.path, answer, methods=[ask.method])

    return [route(ask) for ask in PHONE_PAGE_ASKS]


class Admission(enum.Enum):
    """The Session app's answer about a Phone that connects: let in as the Host's Phone or a Guest's Phone, or
    refused."""

    HOSTS_PHONE = enum.auto()
    GUESTS_PHONE = enum.auto()
    REFUSED = enum.auto()


class Phone(Protocol):
    """One Phone in the session, as the Session app reaches it through the Phone link."""

    @property
    def audio_path(self) -> str:
        """Where this Phone alone opens its audio connection, under the Session address, once it is let in."""
        ...

    async def tell(self, message: ToPhone) -> None:
        """Sends `message` to this Phone, over its text connection."""
        ...


class Recording:
    """One Phone's Recording as it arrives, from the tap to record until the Phone goes away: its rate, the time on
    the Phone's own clock at its first sample, its stretches of audio in the order heard, and the Phone's answers to
    the timing checks it is sent."""

    def __init__(self, tapped: TappedToRecord, websocket: WebSocket) -> None:
        # The rate the Phone records at, in samples a second, and when its own clock heard the first sample, in
        # seconds, as its TappedToRecord states them.
        self.rate = tapped.rate
        self.at = tapped.at
        self._websocket = websocket

    async def __aiter__(self) -> AsyncIterator[AudioFrame | TimingCheckAnswered]:
        """Each stretch of the Recording and each answer to a timing check, in the order they arrive, ending when the
        Phone's audio connection does."""
        while True:
            message = await self._websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("bytes") is not None:
                yield AudioFrame._read(message["bytes"])
            elif message.get("text") is not None and isinstance(
                answer := _read_from_phone(message["text"]), TimingCheckAnswered
            ):
                yield answer

    async def check_timing(self, number: int) -> None:
        """Sends the Phone a TimingCheck numbered `number`, whose answer arrives among the Recording's stretches."""
        await self._websocket.send_json(as_sent(TimingCheck(number)))


class PhoneJobs(Protocol):
    """The jobs the Session app offers the Phone link, handed to it when it is built (ADR 40): the one question about
    each Phone that connects, and hearing each Recording."""

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Whether the Phone arriving with `arrival` is let in, and as whose Phone, or refused. The Session app may tell a Phone
        it lets in things through `phone` from this call on, while it stays connected, and tells a refused one nothing.
        """
        ...

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, one let-in Phone's audio from its tap to record, returning once the Recording ends."""
        ...


class _TextConnection:
    def __init__(self, websocket: WebSocket, audio_key: str) -> None:
        self._websocket = websocket
        self.audio_path = f"{AUDIO_CONNECTION_PATH}?{urlencode({'key': audio_key})}"

    async def tell(self, message: ToPhone) -> None:
        await self._websocket.send_json(as_sent(message))


def phone_connections(jobs: PhoneJobs) -> list[BaseRoute]:
    """The routes of the session's web interface where Phones connect: each text connection at the path an Arrival
    gives, and each audio connection at the path its Phone's audio_path gives.

    Each Phone that connects on its text connection is asked about through `jobs`, once. One refused is closed as
    NOT_LET_IN. One let in stays connected until it goes. On its audio connection, everything before its TappedToRecord is dropped, and from then on
    its Recording is handed to `jobs` to hear, as it arrives. An audio connection at any other key is closed as
    NOT_LET_IN.
    """
    audio_keys: set[str] = set()

    async def serve_text(websocket: WebSocket) -> None:
        await websocket.accept()
        audio_key = secrets.token_urlsafe(16)
        admission = await jobs.admit(_read_arrival(websocket.query_params), _TextConnection(websocket, audio_key))
        if admission is Admission.REFUSED:
            await websocket.close(Close.NOT_LET_IN.value)
            return
        audio_keys.add(audio_key)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            # The Phone went away; nothing of it is kept.
            return

    async def serve_audio(websocket: WebSocket) -> None:
        await websocket.accept()
        if websocket.query_params.get("key") not in audio_keys:
            await websocket.close(Close.NOT_LET_IN.value)
            return
        # Audio before the tap is never heard (story 5 of #58), so it is dropped unread.
        tapped = None
        while tapped is None:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("text") is not None and isinstance(
                read := _read_from_phone(message["text"]), TappedToRecord
            ):
                tapped = read
        await jobs.record(Recording(tapped, websocket))

    return [WebSocketRoute(TEXT_CONNECTION_PATH, serve_text), WebSocketRoute(AUDIO_CONNECTION_PATH, serve_audio)]


class ClosedBySession(Exception):
    """The session closed a Stand-in Phone's connection, as `close`."""

    def __init__(self, close: Close) -> None:
        super().__init__(close)
        self.close = close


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
                read = _read_exactly(json.loads(sent["text"]), self._messages)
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

    async def send(self, message: FromPhone | AudioFrame) -> None:
        if isinstance(message, AudioFrame):
            await self._to_session.put({"type": "websocket.receive", "bytes": message.written()})
        else:
            await self._to_session.put({"type": "websocket.receive", "text": json.dumps(as_sent(message))})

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
    page joins it, through the Phone link's own messages. Whoever plays it decides when it taps, what it sends, when
    it answers its timing checks and when it leaves.

    `told` is the state the session told it when it was let in.
    """

    def __init__(self, phones: "StandInPhones", text: _Connection, told: ToPhone) -> None:
        self._phones = phones
        self._text = text
        self._audio: _Connection | None = None
        self.told = told

    async def open_audio(self) -> None:
        """Opens this Phone's audio connection where its state says."""
        await self.open_audio_at(self.told.audio_path)

    async def open_audio_at(self, path: str) -> None:
        """Opens this Phone's audio connection at `path`, under the Session address, rather than where its state
        says. One the session refuses is closed by it, which settled() waits for and timing_checks() then reports."""
        self._audio = await self._phones._open(path, ToRecorder)

    @property
    def _recorder(self) -> _Connection:
        assert self._audio is not None, "a Stand-in Phone used its audio connection before opening it"
        return self._audio

    async def send(self, message: FromPhone | AudioFrame) -> None:
        """Sends `message` on this Phone's audio connection: its tap to record, a stretch of its Recording, or an
        answer to a timing check."""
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

    async def seat(self, host_pass: str, how_many: int) -> list[StandInPhone]:
        """A table of `how_many` Stand-in Phones let in, each with its audio connection open where its state says:
        the Host's Phone first, arriving with `host_pass`, then each Guest's Phone, arriving with the invite the Host's
        Phone is told."""
        hosts_phone = await self.arrive(ArrivalWithHostPass(host_pass))
        assert isinstance(hosts_phone.told, HostsPhone), f"the Host's Phone was told {hosts_phone.told}"
        table = [hosts_phone]
        for _ in range(how_many - 1):
            table.append(await self.arrive(ArrivalWithInvite(hosts_phone.told.invite)))
        for phone in table:
            await phone.open_audio()
        return table
