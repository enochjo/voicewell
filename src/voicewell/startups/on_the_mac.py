"""Voicewell on the Mac: the Front desk and its sessions in one program, with RunPod faked, so nothing is rented or
paid for (issue #21). Run it with scripts/run-on-the-mac, which builds the Phone page first.
"""

# The Module map (scripts/module_map.py, its JOURNEYS_DRIVE) reads this file by its path, as the program the Phone
# page's journey tests drive, so moving it means updating that too.

import asyncio
import errno
import secrets
import socket
from decimal import Decimal

import uvicorn
from starlette.types import ASGIApp, Receive, Scope, Send

from voicewell.clock.adapter import SystemClock
from voicewell.renting import Card, FakeRunPod, Renting
from voicewell.renting.gpu_startup.adapter import FrontDeskEnd
from voicewell.startups.front_desk import PHONE_PAGE_FILES, front_desk
from voicewell.startups.session_gpu import session_gpu, session_hearing_nothing

FRONT_DESK_PORT = 8080
SESSION_PORT = 8081


def main() -> None:
    """Serves the Front desk at http://localhost:8080 and the Session address at http://localhost:8081 until stopped.

    Each session started rents a GPU from a fake RunPod and hears nothing; the Session address reaches the newest one's session, as the
    real one does (ADR 27). Nothing is reachable from other machines.
    """
    clock = SystemClock()
    runpod = FakeRunPod([Card("NVIDIA RTX A4000", Decimal("0.25"))], clock)
    session_gpus = FrontDeskEnd(f"http://localhost:{SESSION_PORT}", secrets.token_hex(32))
    desk = front_desk(Renting(runpod, session_gpus, clock, price_limit=Decimal("1")), PHONE_PAGE_FILES)
    sessions: dict[str, ASGIApp] = {}

    async def newest_session(scope: Scope, receive: Receive, send: Send) -> None:
        # Sessions aren't ended yet, so the newest GPU rented is the last one running.
        gpu = list(runpod.running)[-1]
        if gpu not in sessions:
            sessions[gpu] = session_gpu(session_gpus.shared_secret(gpu), session_hearing_nothing())
        await sessions[gpu](scope, receive, send)

    async def by_port(scope: Scope, receive: Receive, send: Send) -> None:
        app = desk if scope["server"][1] == FRONT_DESK_PORT else newest_session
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
