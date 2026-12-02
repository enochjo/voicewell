"""Voicewell on the Mac: the Front desk and its sessions in one program, with RunPod faked, so nothing is rented or
paid for (issue #21). Run it with scripts/run-on-the-mac, which builds the Phone page first.
"""

import asyncio
import errno
import logging
import secrets
import socket
from decimal import Decimal

import uvicorn
from starlette.applications import Starlette
from starlette.types import ASGIApp, Receive, Scope, Send

from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.fake import FakeListener
from voicewell.renting import Card, FakeRunPod, Renting
from voicewell.renting.front_desk_asks.adapter import FrontDeskEnd
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.startups import log_to_output
from voicewell.startups.front_desk import PHONE_PAGE_FILES, front_desk
from voicewell.startups.session_gpu import session_gpu

FRONT_DESK_PORT = 8080
SESSION_PORT = 8081
# The Mac's own Price limit, in dollars an hour, apart from the Front desk's on Fly and the Bench's: high enough for the
# fake RunPod's one Card, as nothing is paid for.
PRICE_LIMIT = Decimal("1")


def main() -> None:
    """Serves the Front desk at http://localhost:8080 and the Session address at http://localhost:8081 until stopped.

    Each session started rents a GPU from a fake RunPod and hears nothing; the Session address reaches the newest one's session, as the
    real one does (ADR 27). Nothing is reachable from other machines. Only the App log's warnings are shown, so a
    session's entry for every Shared trip doesn't bury them.
    """
    log_to_output(logging.WARNING)
    clock = SystemClock()
    runpod = FakeRunPod([Card("NVIDIA RTX A4000", Decimal("0.25"))], clock)
    session_gpus = FrontDeskEnd(f"http://localhost:{SESSION_PORT}", secrets.token_hex(32))
    sessions = SessionsOnTheMac(session_gpus)
    desk = front_desk(Renting(runpod, sessions, session_gpus, clock, price_limit=PRICE_LIMIT), PHONE_PAGE_FILES)

    async def by_port(scope: Scope, receive: Receive, send: Send) -> None:
        app = desk if scope["server"][1] == FRONT_DESK_PORT else sessions
        await app(scope, receive, send)

    # One server on both ports, so one Ctrl-C stops both. Each port listens on both of the Mac's own addresses,
    # since Safari reaches localhost at the IPv6 one only.
    listening = [
        listen(address, family, port)
        for port in (FRONT_DESK_PORT, SESSION_PORT)
        for address, family in (("127.0.0.1", socket.AF_INET), ("::1", socket.AF_INET6))
    ]
    print(f"Open http://localhost:{FRONT_DESK_PORT} to try Voicewell. Ctrl-C stops it.")
    asyncio.run(uvicorn.Server(uvicorn.Config(by_port, lifespan="off")).serve(sockets=listening))


class SessionsOnTheMac:
    """Renting's GpuStartup on the Mac: each session's GPU gets its session's program in this one, a session that hears
    nothing, holding the Shared secret `session_gpus` asks it with. Called as a web app, it is the Session address,
    which reaches the newest session, as the real one does (ADR 27), and refuses all that arrives before the first."""

    def __init__(self, session_gpus: FrontDeskEnd) -> None:
        self._session_gpus = session_gpus
        # Sessions aren't ended yet, so the newest started is the one the Session address reaches. Before the first,
        # an app with no routes refuses whatever arrives.
        self._newest: ASGIApp = Starlette()

    async def start(self, gpu: str) -> None:
        self._newest = session_gpu(self._session_gpus.shared_secret(gpu), session_hearing_nothing())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._newest(scope, receive, send)


def session_hearing_nothing() -> SessionApp:
    """A new session on the machine's own clock, held to English (ADR 60), that hears nothing, as a session on the Mac
    does, which never listens (ADR 24)."""
    return SessionApp(FakeListener([], ("the Listener's fake",), lambda _: "a Phone"), SystemClock(), ENGLISH)


def listen(address: str, family: socket.AddressFamily, port: int) -> socket.socket:
    """Listens at one of the Mac's own addresses; a port already in use, often by an earlier run still going, stops
    the run with a message saying so rather than a traceback."""
    try:
        return socket.create_server((address, port), family=family)
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"Port {port} is already in use, perhaps by scripts/run-on-the-mac still running elsewhere. "
            f"Stop whatever holds it (lsof -nP -iTCP:{port} -sTCP:LISTEN shows what), then try again."
        ) from None
