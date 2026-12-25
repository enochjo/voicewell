import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine

from starlette.types import ASGIApp, Message

_ENDED_NORMALLY = 1000


class Connection:
    def __init__(self, web: ASGIApp, path: str, start: Callable[[Coroutine[object, object, None]], object]) -> None:
        self._to_session: asyncio.Queue[Message] = asyncio.Queue()
        self._from_session: asyncio.Queue[Message] = asyncio.Queue()
        self._waiting: list[Message] = []
        self._signal = asyncio.Event()
        self._signal.set()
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
        way = self._to_session.put_nowait if self._signal.is_set() else self._waiting.append
        way({"type": "websocket.receive", "text" if isinstance(said, str) else "bytes": said})

    def lose_signal(self) -> None:
        self._signal.clear()

    def regain_signal(self) -> None:
        for message in self._waiting:
            self._to_session.put_nowait(message)
        self._waiting = []
        self._signal.set()

    def close(self) -> None:
        self._to_session.put_nowait({"type": "websocket.disconnect", "code": _ENDED_NORMALLY})

    async def __aiter__(self) -> AsyncIterator[str]:
        while (sent := await self._from_session.get())["type"] != "websocket.close":
            await self._signal.wait()
            if (text := sent.get("text")) is not None:
                yield text
