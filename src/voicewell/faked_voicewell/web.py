import asyncio
import errno
import socket
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager

import uvicorn
from starlette.types import ASGIApp

from voicewell.shared.tasks import started


def listens(port: int) -> list[socket.socket]:
    try:
        first = socket.create_server(("127.0.0.1", port))
        if not socket.has_dualstack_ipv6():
            return [first]
        return [first, socket.create_server(("::1", first.getsockname()[1]), family=socket.AF_INET6)]
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"Port {port} is already in use. Stop whatever holds it: lsof -nP -iTCP:{port} -sTCP:LISTEN shows what."
        ) from None


def port_of(listening: Sequence[socket.socket]) -> int:
    return int(listening[0].getsockname()[1])


@asynccontextmanager
async def serving(app: ASGIApp, listening: Sequence[socket.socket]) -> AsyncGenerator[None, None]:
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
