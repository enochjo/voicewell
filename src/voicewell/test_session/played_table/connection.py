import asyncio
from collections.abc import Callable, Coroutine

from starlette.types import ASGIApp, Message


class Connection:
    def __init__(self, web: ASGIApp, path: str, start: Callable[[Coroutine[object, object, None]], object]) -> None:
        self.signal = asyncio.Event()
        self.signal.set()
        self._closed = False
        self._to_session: asyncio.Queue[Message] = asyncio.Queue()
        self._to_session.put_nowait({"type": "websocket.connect"})
        self._to_phone: asyncio.Queue[Message] = asyncio.Queue()
        start(self._served(web, path))

    async def send(self, said: str | bytes) -> None:
        self._to_session.put_nowait({"type": "websocket.receive", "text" if isinstance(said, str) else "bytes": said})

    async def recv(self) -> str:
        told = await self._to_phone.get()
        await self.signal.wait()
        assert told["type"] == "websocket.send", "the session hung up on a Phone"
        return str(told["text"])

    def close(self) -> None:
        self._closed = True
        self._to_session.put_nowait({"type": "websocket.disconnect", "code": 1000})

    async def _served(self, web: ASGIApp, path: str) -> None:
        scope = {"type": "websocket", "path": path, "query_string": b"", "headers": []}
        await web(scope, self._reaches_the_session, self._reach_the_phone)
        self._to_phone.put_nowait({"type": "websocket.close"})

    async def _reaches_the_session(self) -> Message:
        said = await self._to_session.get()
        await self.signal.wait()
        return said

    async def _reach_the_phone(self, message: Message) -> None:
        if self._closed:
            raise OSError("the Phone has gone")
        if message["type"] != "websocket.accept":
            self._to_phone.put_nowait(message)
