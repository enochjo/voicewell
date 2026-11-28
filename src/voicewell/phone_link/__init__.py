"""The Phone link: both ends of every Phone connection, with every message between the Session app and a Phone
defined once, here (ADR 40). At the Session app's end it serves each Phone connection and asks the Session app
one question about each caller, through the interface the Session app hands it.
"""

import dataclasses
import enum
from dataclasses import dataclass
from collections.abc import Mapping
from typing import Literal, Protocol
from urllib.parse import urlencode

from starlette.routing import BaseRoute, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

__all__ = [
    "Admission",
    "Admitting",
    "Arrival",
    "Close",
    "Phone",
    "SessionReady",
    "ToPhone",
    "as_sent",
    "phone_connections",
]

# Where a Phone opens its text connection, under the Session address.
TEXT_CONNECTION_PATH = "/phone"


@dataclass(frozen=True)
class SessionReady:
    """Tells a Phone that its session is ready."""

    kind: Literal["session_ready"] = "session_ready"


# Every message the Session app sends a Phone.
type ToPhone = SessionReady


class Close(enum.Enum):
    """Every way the Session app closes a Phone connection, each named for what the Phone should make of it;
    the Session app closes with no other. Its value is the close's code, as a Phone receives it.
    """

    # Its link doesn't let it into this session.
    NOT_LET_IN = 4003


def as_sent(message: ToPhone) -> dict[str, object]:
    """`message` as a Phone receives it: one JSON object, its fields by name, `kind` among them."""
    return dataclasses.asdict(message)


@dataclass(frozen=True)
class Arrival:
    """What a Phone arrives at the session with: its Host pass."""

    host_pass: str

    @property
    def path(self) -> str:
        """Where a Phone arriving with this opens its text connection, under the Session address."""
        return f"{TEXT_CONNECTION_PATH}?{urlencode(dataclasses.asdict(self))}"

    @classmethod
    def _read(cls, query: Mapping[str, str]) -> "Arrival":
        # A Phone that arrives without its Host pass arrives with an empty one, which lets no Phone in.
        return cls(**{field.name: query.get(field.name, "") for field in dataclasses.fields(cls)})


class Admission(enum.Enum):
    """The Session app's answer about a Phone that connects: let in as the Host's Phone, or refused."""

    HOSTS_PHONE = enum.auto()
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
    """The routes of the session's web interface where Phones connect, each at the path its Arrival gives.

    Each Phone that connects is asked about through `admitting`, once. One let in stays connected until it goes;
    one refused is closed as NOT_LET_IN.
    """

    async def serve(websocket: WebSocket) -> None:
        await websocket.accept()
        admission = await admitting.admit(Arrival._read(websocket.query_params), _TextConnection(websocket))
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
