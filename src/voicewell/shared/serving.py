import asyncio
import errno
import socket
import ssl
from collections.abc import AsyncGenerator, Generator, Sequence
from contextlib import asynccontextmanager, contextmanager
from typing import override

import uvicorn
from starlette.types import ASGIApp
from uvicorn.protocols.http.h11_impl import H11Protocol
from uvicorn.protocols.websockets.websockets_sansio_impl import WebSocketsSansIOProtocol

from voicewell.shared.tasks import started

type Listening = Sequence[socket.socket]

_CLOSES_WITHIN_SECONDS = 10
_WAITS_FOR_GOODBYES_SECONDS = 1
_LAST_PORT = 65535


def listens(port: int) -> Listening:
    first = _listens_at("127.0.0.1", port)
    return [first, *_listens_on_ipv6(port_of([first]))]


def listens_to_phones(port: int) -> Listening:
    return [_listens_at("", port)]


def free_port(usual: int) -> int:
    return next(port for port in range(usual, _LAST_PORT + 1) if _is_free(port))


def _is_free(port: int) -> bool:
    try:
        for host in ("", "127.0.0.1"):
            socket.create_server((host, port)).close()
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        return False
    return True


def _listens_at(host: str, port: int) -> socket.socket:
    try:
        return socket.create_server((host, port))
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"Port {port} is already in use. Choose another, or stop whatever holds it: "
            f"sudo lsof -nP -iTCP:{port} -sTCP:LISTEN shows what."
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


class _Phone(WebSocketsSansIOProtocol):
    @override
    def shutdown(self) -> None:
        is_leaving_already = self.transport.is_closing()
        if not is_leaving_already:
            super().shutdown()


class _Server(uvicorn.Server):
    @contextmanager
    @override
    def capture_signals(self) -> Generator[None, None, None]:
        yield


@asynccontextmanager
async def serving(app: ASGIApp, listening: Listening, *, tls: ssl.SSLContext | None) -> AsyncGenerator[None, None]:
    config = uvicorn.Config(
        app,
        ws=_Phone,
        lifespan="off",
        log_level="warning",
        timeout_graceful_shutdown=_CLOSES_WITHIN_SECONDS,
    )
    config.load()
    server = _Server(config)

    def someone_connects() -> H11Protocol:
        return H11Protocol(config, server.server_state, app_state={})

    doors = [
        await asyncio.get_running_loop().create_server(
            someone_connects,
            sock=each,
            ssl=tls,
            ssl_shutdown_timeout=None if tls is None else _WAITS_FOR_GOODBYES_SECONDS,
        )
        for each in listening
    ]
    served = started(server.serve([]))
    try:
        yield
    finally:
        served.cancel()
        await asyncio.wait([served])
        if not served.cancelled():
            served.result()
        for door in doors:
            door.close()
        await server.shutdown([])
