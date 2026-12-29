import asyncio
import errno
import socket
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass

import uvicorn
from starlette.types import ASGIApp

from voicewell.shared.tasks import WentWrong, started

type Listening = Sequence[socket.socket]


def listens(port: int) -> Listening:
    try:
        first = socket.create_server(("127.0.0.1", port))
        beside = _listens_on_ipv6(port_of([first]))
        return [first] if isinstance(beside, _NoIpv6) else [first, beside]
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"Port {port} is already in use. Stop whatever holds it: lsof -nP -iTCP:{port} -sTCP:LISTEN shows what."
        ) from None


@dataclass(frozen=True)
class _NoIpv6(WentWrong):
    pass


def _listens_on_ipv6(port: int) -> socket.socket | _NoIpv6:
    try:
        return socket.create_server(("::1", port), family=socket.AF_INET6)
    except OSError as error:
        if error.errno not in {errno.EAFNOSUPPORT, errno.EADDRNOTAVAIL}:
            raise
        return _NoIpv6()


def port_of(listening: Listening) -> int:
    return int(listening[0].getsockname()[1])


@asynccontextmanager
async def serving(app: ASGIApp, listening: Listening) -> AsyncGenerator[None, None]:
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="warning"))
    served = started(server.serve(list(listening)))
    try:
        yield
    finally:
        served.cancel()
        await asyncio.wait([served])
        if not served.cancelled():
            served.result()
        await server.shutdown(list(listening))
