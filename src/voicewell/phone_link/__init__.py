"""The Phone link: both ends of every Phone connection, with every message between the Session app and a Phone
defined once, here (ADR 40). At the Session app's end it serves each Phone connection and asks the Session app
one question about each caller, whether it is let in as the Host's Phone or a Guest's Phone, through the interface the
Session app hands it.

Each Phone let in is told, with its state, where to open its audio connection, on which it says when it taps to
record, at what rate it records and when its own clock heard its first sample, and then sends its numbered audio and
answers the timing checks it is sent; the Phone link hands that Recording to the Session app as it arrives.

Its Phone's end, in Python, is the Stand-in Phone, in its own module, stand_in_phone, which the programs Voicewell
deploys never load: a Phone played by code instead of a person, joining a session's web interface in memory exactly as
a Phone page does, for the session tests and the Bench, which plays Simulated Phones.

It also holds both ends of every Phone page ask, each defined once here: where on the Front desk the Phone page asks
it and every answer it may get, each answer named by its kind (ADR 69). At the Front desk's end it answers each ask
through the job its definition names, from the jobs the Front desk's startup hands it. A new ask is its definition, its
place in PHONE_PAGE_ASKS and the job that answers it, and nothing else.

Every ask, a Front desk ask too, is built by its one mechanism, Ask, which reads exactly and writes as every message
here is read and written, and is answered by `answering` (ADR 80).
"""

import dataclasses
import enum
import json
import secrets
import struct
import typing
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol, TypeAliasType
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
    "StartFailed",
    "TappedToRecord",
    "TimingCheck",
    "TimingCheckAnswered",
    "ToPhone",
    "ToRecorder",
    "WayIn",
    "answering",
    "as_sent",
    "phone_connections",
    "phone_page_asks",
    "read_exactly",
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


def kinds_of(messages: TypeAliasType | type) -> list[type]:
    """Each kind of message in `messages`, one dataclass or a type alias of one or a union of them, in the order
    defined."""
    defined = messages.__value__ if isinstance(messages, TypeAliasType) else messages
    return list(typing.get_args(defined) or (defined,))


def _is_json_of(value: object, defined: type) -> bool:
    # JSON has one kind of number, which a browser writes without a point when whole, and no message has a boolean (#312).
    if isinstance(value, bool):
        return False
    return isinstance(value, defined) or (defined is float and isinstance(value, int))


def read_exactly(body: object, messages: TypeAliasType | type) -> object | None:
    """The one of `messages` that `body`, JSON as received, is exactly: an object with its kind and every other field it
    defines, each of the type defined, and no other field. A whole number is a number with a fraction too, and true or
    false is no number. None when `body` is none of them."""
    for kind in kinds_of(messages):
        types = typing.get_type_hints(kind)
        if (
            isinstance(body, dict)
            and body.get("kind") == kind_of(kind)
            and sorted(body) == sorted(types)
            and all(_is_json_of(body[name], types[name]) for name in types if name != "kind")
        ):
            read: object = kind(**body)
            return read
    return None


def _read_from_phone(text: str) -> FromPhone | None:
    # Anything else a Phone sends as text, JSON or not, is no message the Phone link defines, and is dropped.
    try:
        body = json.loads(text)
    except json.JSONDecodeError:
        return None
    return typing.cast(FromPhone | None, read_exactly(body, FromPhone))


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


class FrontDeskJobs(Protocol):
    """The jobs that answer the Phone page asks, handed to the Phone link by the Front desk's startup. Each job is
    declared here with every answer it may give, and named by its ask's definition."""

    async def start_session(self) -> SessionStart:
        """Starts a session and answers with the Host's way in, or that it couldn't start."""
        ...


@dataclass(frozen=True)
class Ask[Jobs, Answer]:
    """The one mechanism every ask over the web is built by, a Phone page ask and a Front desk ask alike (ADR 80):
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

    def read(self, body: object) -> Answer:
        """The answer in `body`, JSON as received. Raises ValueError when `body` isn't exactly one of the answers."""
        answer = read_exactly(body, self.answers)
        if answer is None:
            raise ValueError(f"not an answer to {self.method} {self.path}: {body!r}")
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
# FrontDeskJobs declares it, whose answers are every answer the ask may get, each named by its kind (ADR 69).
type PhonePageAsk[Answer] = Ask[FrontDeskJobs, Answer]


def kind_of(named: type) -> str:
    """The kind that names `named`, a message or an answer to an ask."""
    (kind,) = typing.get_args(typing.get_type_hints(named)["kind"])
    return str(kind)


async def _start_session(jobs: FrontDeskJobs) -> SessionStart:
    return await jobs.start_session()


# Starting a session, for the Host's Phone: answered with the Host's way in, or that the session couldn't start.
START_SESSION: PhonePageAsk[SessionStart] = Ask("/sessions", _start_session)

# Every Phone page ask, in the order defined, each answered by the Front desk and carried by the browser half (ADR 69).
PHONE_PAGE_ASKS: tuple[PhonePageAsk[Any], ...] = (START_SESSION,)


def _anyone(request: Request) -> bool:
    # The Phone page asks before anyone has signed in, so every ask is let in.
    return True


def phone_page_asks(jobs: FrontDeskJobs) -> list[BaseRoute]:
    """The routes of the Front desk's web interface where the Phone page asks, one per Phone page ask at the place its
    definition gives, each answered through the job of `jobs` its definition names, with its answer named by its kind.
    """
    return answering(PHONE_PAGE_ASKS, jobs, _anyone)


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
