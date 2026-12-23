"""A Phone's end of one connection to a session's web interface, in memory, as its browser would hold it."""

import asyncio
import json
from typing import Literal, TypeAliasType

from starlette.types import ASGIApp, Message

from voicewell.shared.phone_link.audio_frame import AudioFrame
from voicewell.shared.phone_link.messages import FromPhone, FromPhoneOnText
from voicewell.shared.phone_link.reading_rule import as_sent, read_exactly
from voicewell.shared.phone_link.serving import NOT_LET_IN

# How a web server closes a connection whose app ends without closing it, and how a Phone going away does.
_ENDED_NORMALLY = 1000

# How a session closed a Stand-in Phone's connection: as one it doesn't let in, or any other way.
type ClosedAs = Literal["NOT_LET_IN", "DROPPED"]


class ClosedBySession(Exception):
    """The session closed a Stand-in Phone's connection, as `close` says."""

    def __init__(self, close: ClosedAs) -> None:
        super().__init__(close)
        self.close = close


class Connection:
    """One connection, made by `opened`, which the session sends one kind of message on, reading and writing as the
    Phone page does: what it can't read it drops. Once the session is done with it, what is sent on it goes nowhere."""

    def __init__(self, messages: TypeAliasType) -> None:
        self._messages = messages
        self._to_session: asyncio.Queue[Message] = asyncio.Queue()
        self._from_session: asyncio.Queue[Message] = asyncio.Queue()
        self._serving: asyncio.Task[None] | None = None
        # Whether the session has taken a message it may not yet have dealt with: it has once it asks for the next.
        self._session_dealing = False
        self._session_closed = False
        # What the page has read and not yet handed on, in order, and how the session closed the connection, once it has.
        self._read: list[object] = []
        self._closed_as: ClosedAs | None = None
        # Whether the Phone has let go of it.
        self.let_go = False

    @classmethod
    async def opened(cls, web: ASGIApp, path: str, messages: TypeAliasType) -> "Connection":
        """A connection opened to `web` at `path`, which the session sends `messages` on. One the session then refuses
        is closed by it."""
        connection = cls(messages)
        address, _, query = path.partition("?")
        scope = {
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

        async def serve() -> None:
            await web(scope, connection._receive, connection._sent)

        await connection._to_session.put({"type": "websocket.connect"})
        connection._serving = asyncio.create_task(serve())
        connection._serving.add_done_callback(connection._session_done)
        accepted = await connection._from_session.get()
        assert accepted["type"] == "websocket.accept", f"the session didn't accept a Stand-in Phone: {accepted}"
        return connection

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
        # One the session is done with without closing it closes as a web server would close it.
        if not (self._session_closed or self.let_go):
            self._from_session.put_nowait({"type": "websocket.close", "code": _ENDED_NORMALLY})

    def _session_gone(self) -> bool:
        return self._serving is not None and self._serving.done()

    def _take(self, arrived: Message) -> None:
        if arrived["type"] == "websocket.close":
            self._closed_as = "NOT_LET_IN" if arrived.get("code") == NOT_LET_IN else "DROPPED"
        elif (text := arrived.get("text")) is not None and (read := read_exactly(text, self._messages)) is not None:
            self._read.append(read)

    def closed_as(self) -> ClosedAs | None:
        """How the session closed the connection, once it has, or None while it hasn't."""
        while not self._from_session.empty():
            self._take(self._from_session.get_nowait())
        return self._closed_as

    async def next(self) -> object:
        """The next message the session sends that the page can read. Raises ClosedBySession when the session closes
        the connection first."""
        while not self._read and self._closed_as is None:
            self._take(await self._from_session.get())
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

    async def send(self, message: FromPhone | FromPhoneOnText | AudioFrame) -> None:
        """Sends `message` as the page writes it: a message or a stretch of audio."""
        if self._session_gone():
            return
        if isinstance(message, AudioFrame):
            await self._to_session.put({"type": "websocket.receive", "bytes": message.written()})
        else:
            written = json.dumps({name: _as_browser_writes(value) for name, value in as_sent(message).items()})
            await self._to_session.put({"type": "websocket.receive", "text": written})

    async def settled(self) -> None:
        """Returns once the session has dealt with everything sent on this connection so far."""
        if not self._session_gone():
            await self._to_session.join()

    async def let_go_of(self) -> None:
        """Lets go of this connection, as a Phone going away does, returning once the session is done with it."""
        if self.let_go:
            return
        self.let_go = True
        await self._to_session.put({"type": "websocket.disconnect", "code": _ENDED_NORMALLY})
        assert self._serving is not None
        await self._serving


def _as_browser_writes(value: object) -> object:
    # A whole number without a point, such as a tap when the Phone's clock reads 0.
    return int(value) if isinstance(value, float) and value.is_integer() else value
