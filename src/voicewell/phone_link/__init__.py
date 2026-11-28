"""The Phone link: both ends of every Phone connection, with every message between the Session app and a Phone
defined once, here (ADR 40). At the Session app's end it serves each Phone connection and asks the Session app
one question about each caller, whether it is let in as the Host's Phone or a Guest's Phone, through the interface the Session app hands it.

It also holds both ends of every Phone page ask, each defined once here: where on the Front desk the Phone page asks
it and every answer it may get, each answer named by its kind (ADR 69). At the Front desk's end it answers each ask
through the job its definition names, from the jobs the Front desk's startup hands it. A new ask is its definition and
the job that answers it, and nothing else.
"""

import dataclasses
import enum
import typing
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeAliasType
from urllib.parse import urlencode

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import BaseRoute, Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

__all__ = [
    "Admission",
    "Admitting",
    "Arrival",
    "ArrivalWithHostPass",
    "ArrivalWithInvite",
    "Close",
    "FrontDeskJobs",
    "GuestsPhone",
    "HostsPhone",
    "PHONE_PAGE_ASKS",
    "Phone",
    "PhonePageAsk",
    "START_SESSION",
    "SessionStart",
    "StartFailed",
    "ToPhone",
    "WayIn",
    "as_sent",
    "phone_connections",
    "phone_page_asks",
]

# Where a Phone opens its text connection, under the Session address.
TEXT_CONNECTION_PATH = "/phone"


@dataclass(frozen=True)
class HostsPhone:
    """Tells a Phone that its session is ready and it is the Host's Phone, with the session's invite, which lets any
    other Phone that arrives with it in as a Guest's Phone while the session runs."""

    invite: str
    kind: Literal["hosts_phone"] = "hosts_phone"


@dataclass(frozen=True)
class GuestsPhone:
    """Tells a Phone that its session is ready and it is a Guest's Phone."""

    kind: Literal["guests_phone"] = "guests_phone"


# Every message the Session app sends a Phone: its state, one kind for each state a Phone can be in (ADR 40).
type ToPhone = HostsPhone | GuestsPhone


class Close(enum.Enum):
    """Every way the Session app closes a Phone connection, each named for what the Phone should make of it;
    the Session app closes with no other. Its value is the close's code, as a Phone receives it.
    """

    # Its link doesn't let it into this session.
    NOT_LET_IN = 4003


def as_sent(message: ToPhone) -> dict[str, object]:
    """`message` as a Phone receives it: one JSON object, its fields by name, `kind` among them."""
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

    def kinds(self) -> list[type]:
        """Each answer the ask may get, in the order defined."""
        return list(typing.get_args(self.answers.__value__) or (self.answers.__value__,))

    async def answer(self, jobs: FrontDeskJobs) -> Answer:
        """The answer the Front desk gives, from its own job in `jobs` that this ask names."""
        job: Callable[[], Awaitable[Answer]] = getattr(jobs, self.name)
        return await job()

    def read(self, body: object) -> Answer:
        """The answer in `body`, JSON as received. Raises ValueError when `body` isn't exactly one of the answers."""
        for answer in self.kinds():
            names = [field.name for field in dataclasses.fields(answer)]
            if (
                isinstance(body, dict)
                and body.get("kind") == kind_of(answer)
                and sorted(body) == sorted(names)
                and all(isinstance(body[name], str) for name in names)
            ):
                return typing.cast(Answer, answer(**body))
        raise ValueError(f"not an answer to {self.method} {self.path}: {body!r}")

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

    async def tell(self, message: ToPhone) -> None:
        """Sends `message` to this Phone, over its text connection."""
        ...


class Admitting(Protocol):
    """The Session app's answer to the Phone link's one question about each Phone that connects (ADR 40)."""

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Whether the Phone arriving with `arrival` is let in, and as whose Phone, or refused. The Session app may tell a Phone
        it lets in things through `phone` from this call on, while it stays connected, and tells a refused one nothing.
        """
        ...


class _TextConnection:
    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket

    async def tell(self, message: ToPhone) -> None:
        await self._websocket.send_json(as_sent(message))


def phone_connections(admitting: Admitting) -> list[BaseRoute]:
    """The routes of the session's web interface where Phones connect, each at the path an Arrival gives.

    Each Phone that connects is asked about through `admitting`, once. One let in stays connected until it goes;
    one refused is closed as NOT_LET_IN.
    """

    async def serve(websocket: WebSocket) -> None:
        await websocket.accept()
        admission = await admitting.admit(_read_arrival(websocket.query_params), _TextConnection(websocket))
        if admission is Admission.REFUSED:
            await websocket.close(Close.NOT_LET_IN.value)
            return
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            # The Phone went away; nothing of it is kept.
            return

    return [WebSocketRoute(TEXT_CONNECTION_PATH, serve)]
