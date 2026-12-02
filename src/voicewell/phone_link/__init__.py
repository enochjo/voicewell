"""The Phone link: both ends of every Phone connection, with every message between the Session app and a Phone
defined once, here (ADR 111). At the Session app's end it serves each Phone connection and asks the Session app
one question about each caller, whether it is let in as the Host's Phone or a Guest's Phone, through the interface the
Session app hands it.

Each Phone let in is told, with its state, where to open its audio connection, on which it says when it taps to
record, at what rate it records and when its own clock heard its first sample, and then sends its numbered audio and
answers the timing checks it is sent; the Phone link hands that Recording to the Session app as it arrives.

Its Phone's end, in Python, is the Stand-in Phone, in its own module, stand_in_phone, which the programs Voicewell
deploys never load: a Phone played by code instead of a person, joining a session's web interface in memory exactly as
a Phone page does, for the session tests and the Bench, which plays Simulated Phones.

It also holds both ends of every Phone page ask, each defined once here: where on the Front desk the Phone page asks
it and every answer it may get, each answer named by its kind (ADR 111). At the Front desk's end it answers each ask
through the job its definition names, from the jobs the Front desk's startup hands it. A new ask is its definition, its
place in PHONE_PAGE_ASKS and the job that answers it, and nothing else. Beside them is the one other ask the Front desk
answers, the deploy gate's, which the Phone page never makes (ADR 111).

Every ask, a Front desk ask too, is built by its one mechanism, Ask, which reads exactly and writes as every message
here is read and written, and is answered by `answering` (ADR 111).
"""

import asyncio
import dataclasses
import enum
import json
import secrets
import struct
import typing
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Protocol, TypeAliasType
from urllib.parse import urlencode

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

__all__ = [
    "Admission",
    "Arrival",
    "Ask",
    "ArrivalWithHostPass",
    "ArrivalWithInvite",
    "AudioFrame",
    "Close",
    "ClosedAs",
    "DEPLOY_GATE",
    "DROPPED",
    "DeployGateAnswer",
    "FIELD_TYPES",
    "FieldType",
    "FromPhone",
    "FrontDeskJobs",
    "GuestsPhone",
    "HostsPhone",
    "NoSessionLiveOrStarting",
    "PHONE_PAGE_ASKS",
    "Phone",
    "PhoneJobs",
    "PhonePageAsk",
    "PhoneRecorder",
    "Recording",
    "START_SESSION",
    "SessionLiveOrStarting",
    "SERVER_FAILED",
    "SessionStart",
    "StartFailed",
    "TEXT_CONNECTION_PATH",
    "TappedToRecord",
    "TimingCheck",
    "TimingCheckAnswered",
    "ToPhone",
    "ToRecorder",
    "WayIn",
    "answering",
    "answering_at_the_front_desk",
    "as_sent",
    "closed_as",
    "kind_of",
    "kinds_of",
    "named_audio_path",
    "phone_connections",
    "read_exactly",
]

# Where a Phone opens its text connection, under the Session address.
TEXT_CONNECTION_PATH = "/phone"
# Where a Phone opens its audio connection, under the Session address, with the key its state gives (ADR 110).
AUDIO_CONNECTION_PATH = "/phone/audio"
# Where, on the path of its audio connection, a Phone that names itself gives its name.
_PHONES_NAME = "phone"


def named_audio_path(audio_path: str, name: str) -> str:
    """Where a Phone told `audio_path`, as its state gives it, opens its audio connection to have its Recording named
    `name`, as a Stand-in Phone names its Simulated Phone; one named as an earlier Recording was is refused. A Phone
    page names none."""
    return f"{audio_path}&{urlencode({_PHONES_NAME: name})}"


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


# Every message the Session app sends a Phone: its state, one kind for each state a Phone can be in (ADR 111).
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
    the rate the Phone records at, in samples a second, such as 48000 or 44100 (ADR 120). The Phone's Recording starts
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


def kinds_of(messages: TypeAliasType | type) -> list[type]:
    """Each kind of message in `messages`, one dataclass or a type alias of one or a union of them, in the order
    defined."""
    defined = messages.__value__ if isinstance(messages, TypeAliasType) else messages
    return list(typing.get_args(defined) or (defined,))


@dataclass(frozen=True)
class FieldType:
    """One type a field of a message or an answer may have besides its kind, as both halves of the Phone link read it
    from JSON, which has one kind of number; no field is true or false (ADR 111)."""

    # Its name in the browser half.
    name: str
    # The browser half's type of a value of it.
    typescript_type: str
    # Whether `value`, JSON as read, every number read as JSON's one kind of number, is of this type.
    holds: Callable[[object], bool]
    # The same check, as the browser half makes it of a value named `field`.
    holds_in_typescript: str


# The one reading rule's types, by the Python type a field is defined with. Both halves read every message and answer
# by it: an object with exactly its kind's fields, each of its type here. A whole number is a number with no fraction,
# however it was written.
FIELD_TYPES: Mapping[type, FieldType] = {
    str: FieldType("string", "string", lambda value: isinstance(value, str), 'typeof field === "string"'),
    float: FieldType("number", "number", lambda value: isinstance(value, float), 'typeof field === "number"'),
    int: FieldType(
        "whole number",
        "number",
        lambda value: isinstance(value, float) and value.is_integer(),
        "Number.isInteger(field)",
    ),
}


def _no_json_constant(constant: str) -> object:
    raise ValueError(f"{constant} is no JSON")


def read_exactly(text: str, messages: TypeAliasType | type) -> object | None:
    """The one of `messages` that `text`, as received, is exactly, by the one reading rule both halves read by: JSON of
    an object with its kind and every other field it defines, each of the type FIELD_TYPES gives, and no other field.
    None when `text` isn't JSON or is none of them."""
    try:
        # A browser reads every JSON number as one kind of number, so this end does too.
        body = json.loads(text, parse_int=float, parse_constant=_no_json_constant)
    except (ValueError, RecursionError):
        # Nested deeper than Python reads is no message either, as it is none to a browser.
        return None
    for kind in kinds_of(messages):
        types = typing.get_type_hints(kind)
        fields = [name for name in types if name != "kind"]
        if (
            isinstance(body, dict)
            and body.get("kind") == kind_of(kind)
            and sorted(body) == sorted(types)
            and all(FIELD_TYPES[types[name]].holds(body[name]) for name in fields)
        ):
            read: object = kind(**{name: types[name](body[name]) for name in fields})
            return read
    return None


def _read_from_phone(text: str) -> FromPhone | None:
    # Anything else a Phone sends as text, JSON or not, is no message the Phone link defines, and is dropped.
    return typing.cast(FromPhone | None, read_exactly(text, FromPhone))


@dataclass(frozen=True)
class AudioFrame:
    """One stretch of a Phone's Recording, sent on its audio connection after TappedToRecord, in the order heard.

    Its first sample's number counts its place within the Recording, counting from 0 at the tap, so the next stretch's
    is this one's plus its length. Its `samples` are at the Recording's rate, one channel, each a whole number from
    -32768 to 32767, the mic's full scale being 32768; a sample the mic hears past its full scale is sent as the nearer
    of those two, never wrapped round. It is sent as one binary message: its first sample's number in 4 bytes, then
    each sample in 2, every number little-endian, whatever the machine.
    """

    first_sample: int
    samples: array[int]

    # How it is laid out as sent, and from that, the mic's full scale and the least and most a sample is sent as.
    NUMBER: ClassVar[struct.Struct] = struct.Struct("<I")
    SAMPLE: ClassVar[struct.Struct] = struct.Struct("<h")
    FULL_SCALE: ClassVar[int] = 1 << (8 * SAMPLE.size - 1)
    LEAST: ClassVar[int] = -FULL_SCALE
    MOST: ClassVar[int] = FULL_SCALE - 1

    def written(self) -> bytes:
        """This stretch as a Phone sends it, one binary message, which the session reads back as the same stretch."""
        return self.NUMBER.pack(self.first_sample) + self._samples_laid_out(len(self.samples)).pack(*self.samples)

    @classmethod
    def _read(cls, data: bytes) -> "AudioFrame":
        (first_sample,) = cls.NUMBER.unpack_from(data)
        samples = cls._samples_laid_out((len(data) - cls.NUMBER.size) // cls.SAMPLE.size)
        return cls(first_sample, array("h", samples.unpack(data[cls.NUMBER.size :])))

    @classmethod
    def _samples_laid_out(cls, count: int) -> struct.Struct:
        return struct.Struct(f"<{count}{cls.SAMPLE.format.removeprefix('<')}")


class Close(enum.Enum):
    """Every way the Session app closes a Phone connection, each named for what the Phone should make of it;
    the Session app closes with no other, but drops every connection when its session is lost (ADR 120). Its value is
    the close's code, as a Phone receives it.
    """

    # Its link doesn't let it into this session.
    NOT_LET_IN = 4003


# How a Phone names any close the Session app doesn't make, such as a network drop or a connection that never opened.
DROPPED: Literal["DROPPED"] = "DROPPED"

# How a Phone connection closed, as a Phone names it: as a close the Session app makes, or DROPPED for any other.
type ClosedAs = Close | Literal["DROPPED"]


def closed_as(code: int) -> ClosedAs:
    """How a Phone connection that closed with `code` closed, as a Phone page names it: the Session app's close with
    that code, or DROPPED for any close the Session app doesn't make."""
    return next((close for close in Close if close.value == code), DROPPED)


@dataclass(frozen=True)
class PhoneRecorder:
    """A Phone recorder held to its duties on its Phone's audio connection, stated once here for both halves of the
    Phone link, so the Phone page's pure piece and the Stand-in Phone both follow them: the tap goes first, as
    TappedToRecord, so a Phone recorder exists only once it is sent; then its samples are numbered from 0 at the tap and
    run on without a gap, each stretch sent starting where the last one ended; and a timing check is answered at once
    with its own number.

    Each duty gives what the Phone sends and, where its numbering moves on, the Phone recorder after it. The browser
    half is generated from this definition.
    """

    # The number its next stretch's first sample is sent with.
    next_sample: int

    @classmethod
    def tap_to_record(cls, rate: int, at: float) -> tuple["PhoneRecorder", TappedToRecord]:
        """The person tapped to record, and the Phone's mic records at `rate` from when its own clock read `at`: its
        Phone recorder, which numbers its first sample 0, and what the Phone sends first."""
        return cls(0), TappedToRecord(rate, at)

    def heard(self, count: int) -> tuple["PhoneRecorder", int]:
        """The mic heard `count` samples, the next stretch since the last: the Phone recorder after it, and the number
        the stretch is sent with, on from the last."""
        return PhoneRecorder(self.next_sample + count), self.next_sample

    @staticmethod
    def answer_timing_check(check: TimingCheck, at: float) -> TimingCheckAnswered:
        """The answer to `check`, sent as soon as it arrived, when the Phone's own clock read `at`."""
        return TimingCheckAnswered(check.number, at)


# The code of a server's failure, 1011, which is no Close, so a Phone takes it as it takes a network drop: the Session
# app drops every Phone connection with it when its session is lost (ADR 120), and a web server closes a connection with
# it when the app serving that connection fails.
SERVER_FAILED = 1011


def as_sent(message: "DataclassInstance") -> dict[str, object]:
    """`message`, any message or answer to an ask, as it is sent: one JSON object, its fields by name, `kind` among
    them, which `read_exactly` reads back as the same message."""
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


@dataclass(frozen=True)
class SessionLiveOrStarting:
    """That a session is live or starting, so deploying the Front desk now would cut it off."""

    kind: Literal["session_live_or_starting"] = "session_live_or_starting"


@dataclass(frozen=True)
class NoSessionLiveOrStarting:
    """That no session is live or starting, so the Front desk can be deployed now."""

    kind: Literal["no_session_live_or_starting"] = "no_session_live_or_starting"


# Every answer to the deploy gate: a session is live or starting, or none is (ADR 110).
type DeployGateAnswer = SessionLiveOrStarting | NoSessionLiveOrStarting


class FrontDeskJobs(Protocol):
    """The jobs that answer the asks the Front desk answers, handed to the Phone link by the Front desk's startup.
    Each is named by its ask's definition."""

    async def start_session(self) -> SessionStart:
        """Starts a session and answers with the Host's way in, or that it couldn't start."""
        ...

    async def any_session_live_or_starting(self) -> bool:
        """Whether any session is live or starting, from the moment its GPU is rented until that GPU is ended."""
        ...


@dataclass(frozen=True)
class Ask[Jobs, Answer]:
    """The one mechanism every ask over the web is built by, a Phone page ask and a Front desk ask alike (ADR 111):
    where it is asked, and the job that answers it, whose answers are every answer the ask may get, each named by its
    kind. It reads an answer exactly, as every message is read, writes one, and is answered at its place by `answering`.

    Building an ask registers it nowhere: each kind of ask lists its asks itself, after their definitions.
    """

    # Where the ask is made, under the asked program's address.
    path: str
    # Answers the ask from the jobs handed to its end, the job named for the ask among them. It answers with one
    # dataclass, or a type alias of a union of them, each of fields and a `kind` naming it, sent as one JSON object with
    # the same field names.
    answered_by: Callable[[Jobs], Awaitable[Answer]]

    @property
    def method(self) -> Literal["POST"]:
        """How every ask is made."""
        return "POST"

    @property
    def name(self) -> str:
        """The ask's name, the name of what answers it without the underscore it is kept private by."""
        return self.answered_by.__name__.removeprefix("_")

    @property
    def answers(self) -> TypeAliasType | type:
        """Every answer the ask may get, as its job declares them."""
        answers = typing.get_type_hints(self.answered_by)["return"]
        assert isinstance(answers, TypeAliasType | type), f"{self.name} doesn't answer with a dataclass or type alias"
        return answers

    def read(self, text: str) -> Answer:
        """The answer in `text`, as received. Raises ValueError when `text` isn't exactly one of the answers."""
        answer = read_exactly(text, self.answers)
        if answer is None:
            raise ValueError(f"not an answer to {self.method} {self.path}: {text!r}")
        return typing.cast(Answer, answer)


def answering[Jobs](asks: Iterable[Ask[Jobs, Any]], jobs: Jobs, let_in: Callable[[Request], bool]) -> list[BaseRoute]:
    """The routes that answer each of `asks` at the place its definition gives, through its definition from `jobs`,
    with its answer sent as every message is. An ask `let_in` refuses is answered with a refusal and no answer, and
    reaches no job.
    """

    def route(ask: Ask[Jobs, Any]) -> BaseRoute:
        async def answer(request: Request) -> Response:
            if not let_in(request):
                return Response(status_code=401)
            return JSONResponse(as_sent(await ask.answered_by(jobs)))

        return Route(ask.path, answer, methods=[ask.method])

    return [route(ask) for ask in asks]


# One Phone page ask: where on the Front desk it is asked and the job of the Front desk's that answers it, as
# FrontDeskJobs declares it, whose answers are every answer the ask may get, each named by its kind (ADR 111).
type PhonePageAsk[Answer] = Ask[FrontDeskJobs, Answer]


def kind_of(named: type) -> str:
    """The kind that names `named`, a message or an answer to an ask."""
    (kind,) = typing.get_args(typing.get_type_hints(named)["kind"])
    return str(kind)


async def _start_session(jobs: FrontDeskJobs) -> SessionStart:
    return await jobs.start_session()


# Starting a session, for the Host's Phone: answered with the Host's way in, or that the session couldn't start.
START_SESSION: PhonePageAsk[SessionStart] = Ask("/sessions", _start_session)

# Every Phone page ask, in the order defined, each answered by the Front desk and carried by the browser half (ADR 111).
PHONE_PAGE_ASKS: tuple[PhonePageAsk[Any], ...] = (START_SESSION,)


async def _whether_any_session_is_live_or_starting(jobs: FrontDeskJobs) -> DeployGateAnswer:
    return SessionLiveOrStarting() if await jobs.any_session_live_or_starting() else NoSessionLiveOrStarting()


# The deploy gate: whether any session is live or starting, asked by a merge before it deploys the Front desk (ADR 110).
# The Phone page never makes it, so the browser half doesn't carry it (ADR 111).
DEPLOY_GATE: Ask[FrontDeskJobs, DeployGateAnswer] = Ask("/deploy-gate", _whether_any_session_is_live_or_starting)


def _anyone(request: Request) -> bool:
    # The Phone page asks before anyone has signed in, and the deploy gate is asked from GitHub, so every ask is let in.
    return True


def answering_at_the_front_desk(jobs: FrontDeskJobs) -> list[BaseRoute]:
    """The routes of the Front desk's web interface where it is asked, one per Phone page ask and one for the deploy
    gate, each at the place its definition gives, answered through the job of `jobs` its definition names, with its
    answer named by its kind.
    """
    return answering((*PHONE_PAGE_ASKS, DEPLOY_GATE), jobs, _anyone)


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
    """One Phone's Recording as it arrives, from the tap to record until the Phone goes away: its Phone's name, its
    rate, the time on the Phone's own clock at its first sample, its stretches of audio in the order heard, and the
    Phone's answers to the timing checks it is sent."""

    def __init__(self, name: str, tapped: TappedToRecord, websocket: WebSocket) -> None:
        # The name its Phone gave on its audio connection's path, or, as a Phone page gives none, one made for it: a
        # name no other Recording in the session has.
        self.name = name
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
    """The jobs the Session app offers the Phone link, handed to it when it is built (ADR 111): the one question about
    each Phone that connects, and hearing each Recording."""

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Whether the Phone arriving with `arrival` is let in, and as whose Phone, or refused. The Session app may tell a Phone
        it lets in things through `phone` from this call on, while it stays connected, and tells a refused one nothing.
        """
        ...

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, one let-in Phone's audio from its tap to record, returning once the Recording ends."""
        ...

    async def lost(self) -> None:
        """Returns once the session is lost, and never otherwise."""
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
    NOT_LET_IN. One let in stays connected until it goes. On its audio connection, everything before its
    TappedToRecord is dropped, and from then on its Recording is handed to `jobs` to hear, as it arrives, named as
    `named_audio_path` names it, or by a name made for it. An audio connection at any other key, or naming its
    Recording as an earlier audio connection did, is closed as NOT_LET_IN. Once the session is lost, as `jobs` says, every connection is dropped, those opened later too
    (ADR 120).
    """
    audio_keys: set[str] = set()
    # Every name a Recording has been given, so none is given twice.
    names: set[str] = set()

    async def serve_text(websocket: WebSocket) -> None:
        await websocket.accept()
        await _unless_lost(jobs, websocket, talk(websocket))

    async def serve_audio(websocket: WebSocket) -> None:
        await websocket.accept()
        await _unless_lost(jobs, websocket, record(websocket))

    async def talk(websocket: WebSocket) -> None:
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

    async def record(websocket: WebSocket) -> None:
        name = websocket.query_params.get(_PHONES_NAME) or secrets.token_urlsafe(8)
        if websocket.query_params.get("key") not in audio_keys or name in names:
            await websocket.close(Close.NOT_LET_IN.value)
            return
        names.add(name)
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
        await jobs.record(Recording(name, tapped, websocket))

    return [WebSocketRoute(TEXT_CONNECTION_PATH, serve_text), WebSocketRoute(AUDIO_CONNECTION_PATH, serve_audio)]


async def _unless_lost(jobs: PhoneJobs, websocket: WebSocket, serving: Coroutine[Any, Any, None]) -> None:
    """Serves the accepted `websocket` with `serving` until it is done, unless the session is lost first, when serving
    stops and the connection is dropped. Serving runs in the connection's own task, so connections are dealt with in
    the order their messages arrive."""
    connection = asyncio.current_task()
    assert connection is not None
    lost = False

    async def watch() -> None:
        nonlocal lost
        await jobs.lost()
        lost = True
        connection.cancel()

    watching = asyncio.create_task(watch())
    try:
        await serving
    except asyncio.CancelledError:
        if not lost:
            raise
        connection.uncancel()
        await websocket.close(SERVER_FAILED)
    finally:
        watching.cancel()
