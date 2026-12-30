import asyncio
import errno
import socket
import ssl
from collections.abc import AsyncGenerator, Generator, Sequence
from contextlib import asynccontextmanager, contextmanager
from typing import override

import uvicorn
from starlette.types import ASGIApp

from voicewell.shared.tasks import started, stopped

type Listening = Sequence[socket.socket]

_CLOSES_WITHIN_SECONDS = 10
_WAITS_FOR_GOODBYES_SECONDS = 1


def listens(port: int) -> Listening:
    first = _listens_at("127.0.0.1", port)
    return [first, *_listens_on_ipv6(port_of([first]))]


def listens_to_phones(port: int) -> Listening:
    return [_listens_at("", port)]


def _listens_at(host: str, port: int) -> socket.socket:
    try:
        return socket.create_server((host, port))
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"Port {port} is already in use. Stop whatever holds it: lsof -nP -iTCP:{port} -sTCP:LISTEN shows what."
        ) from None


def _listens_on_ipv6(port: int) -> Listening:
    try:
        return [socket.create_server(("::1", port), family=socket.AF_INET6)]
    except OSError as error:
        if error.errno not in {errno.EAFNOSUPPORT, errno.EADDRNOTAVAIL}:
            raise
        return []


def port_of(listening: Listening) -> int:
    return int(listening[0].getsockname()[1])


class _Server(uvicorn.Server):
    @contextmanager
    @override
    def capture_signals(self) -> Generator[None, None, None]:
        yield


@asynccontextmanager
async def serving(app: ASGIApp, listening: Listening, *, tls: ssl.SSLContext | None) -> AsyncGenerator[None, None]:
    config = uvicorn.Config(
        app,
        lifespan="off",
        log_level="warning",
        timeout_graceful_shutdown=_CLOSES_WITHIN_SECONDS,
        ssl_context_factory=None if tls is None else lambda _config, _usual: tls,
    )
    server = _Server(config)
    served = started(server.serve(list(listening)))
    try:
        yield
    finally:
        served.cancel()
        await asyncio.wait([served])
        if not served.cancelled():
            served.result()
        dropping = started(_drop_whoever_says_no_goodbye(server))
        await server.shutdown(list(listening))
        await stopped([dropping])


async def _drop_whoever_says_no_goodbye(server: uvicorn.Server) -> None:
    while True:
        await asyncio.sleep(_WAITS_FOR_GOODBYES_SECONDS)
        for connection in list(server.server_state.connections):
            if connection.transport.is_closing():
                connection.transport.abort()
