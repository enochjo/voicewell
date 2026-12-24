"""A Phone's end of one web socket to a session, in memory, as its browser would hold it."""

import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

from starlette.types import ASGIApp, Message

# How a web server closes a connection whose app ends without closing it, and how a Phone going away does.
_ENDED_NORMALLY = 1000


class Connection:
    """A web socket opened at `path` of the session's web app `web`, which is served as a task `start` starts. What is sent
    once either end has closed it goes nowhere."""

    def __init__(self, web: ASGIApp, path: str, start: Callable[[Coroutine[Any, Any, None]], object]) -> None:
        self._to_session: asyncio.Queue[Message] = asyncio.Queue()
        self._from_session: asyncio.Queue[Message] = asyncio.Queue()
        # What was sent while the Phone had no signal, in order.
        self._waiting: list[Message] = []
        self._signal = asyncio.Event()
        self._signal.set()
        # The code the session closed it with, once it has.
        self.closed_with: int | None = None
        self._to_session.put_nowait({"type": "websocket.connect"})
        start(self._served(web, path))

    async def _served(self, web: ASGIApp, path: str) -> None:
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "ws",
            "server": ("session.voicewell.played", 443),
            "client": ("a-played-phone", 1),
            "root_path": "",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [],
            "subprotocols": [],
        }
        try:
            await web(scope, self._to_session.get, self._from_session.put)
        finally:
            self._from_session.put_nowait({"type": "websocket.close", "code": _ENDED_NORMALLY})

    def send(self, said: str | bytes) -> None:
        """Sends `said` to the session, after everything sent before."""
        way = self._to_session.put_nowait if self._signal.is_set() else self._waiting.append
        way({"type": "websocket.receive", "text" if isinstance(said, str) else "bytes": said})

    def lose_signal(self) -> None:
        """From now on what either end sends waits, neither knowing, until `regain_signal`."""
        self._signal.clear()

    def regain_signal(self) -> None:
        """All that waited arrives at once."""
        for message in self._waiting:
            self._to_session.put_nowait(message)
        self._waiting = []
        self._signal.set()

    def close(self) -> None:
        """Closes it, as a Phone going away does. What still waits for a signal is lost."""
        self._to_session.put_nowait({"type": "websocket.disconnect", "code": _ENDED_NORMALLY})

    async def __aiter__(self) -> AsyncIterator[str]:
        """Each message the session sends, as it arrives, until the session is done with it."""
        while (sent := await self._from_session.get())["type"] != "websocket.close":
            await self._signal.wait()
            if (text := sent.get("text")) is not None:
                yield text
        self.closed_with = sent["code"]
