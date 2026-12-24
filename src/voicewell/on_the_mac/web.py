"""Serving a web app on this Mac, to this Mac alone."""

import asyncio
import errno
import socket
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

import uvicorn
from starlette.types import ASGIApp


def listens(port: int) -> list[socket.socket]:
    """Listens on both of the Mac's own addresses, since Safari reaches localhost at the IPv6 one only. A port already in use,
    often by an earlier run still going, stops the run with a message saying so rather than a traceback."""
    try:
        first = socket.create_server(("127.0.0.1", port))
        return [first, socket.create_server(("::1", first.getsockname()[1]), family=socket.AF_INET6)]
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"Port {port} is already in use. Stop whatever holds it: lsof -nP -iTCP:{port} -sTCP:LISTEN shows what."
        ) from None


def port_of(listening: Sequence[socket.socket]) -> int:
    """The port `listens` listens at."""
    return int(listening[0].getsockname()[1])


@asynccontextmanager
async def serving(app: ASGIApp, listening: list[socket.socket]) -> AsyncIterator[None]:
    """Serves `app` at `listening` until this ends, without waiting for whoever is still connected then."""
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="warning"))
    served = asyncio.create_task(server.serve(listening))
    try:
        yield
    finally:
        server.force_exit = server.should_exit = True
        await served
