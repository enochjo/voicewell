"""Voicewell on the Mac: the Front desk and its sessions in one program, with RunPod faked, so nothing is rented or
paid for. Run it with scripts/run-on-the-mac, which builds the Phone page first."""

import asyncio
import contextlib
import errno
import logging
import socket
from collections.abc import AsyncIterator
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

import httpx2
import uvicorn
from starlette.applications import Starlette
from starlette.types import ASGIApp, Receive, Scope, Send

from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.adapter import SystemClock
from voicewell.group_voices import GroupVoices
from voicewell.candidates import TODAY
from voicewell.hearing.listener.fake import FakeListener
from voicewell.renting import SESSION, Card, Renting, Sessions
from voicewell.renting.code import packed_code
from voicewell.renting.runpod import RunPod
from voicewell.renting.runpod.fake import FakeRunPod
from voicewell.renting.front_desk_asks import FrontDeskAsk
from voicewell.settings import shipped_config
from voicewell.startups import log_to_output
from voicewell.startups.front_desk import CHECKOUT, PHONE_PAGE_FILES, front_desk
from voicewell.startups.session_gpu import session_gpu

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

FRONT_DESK_PORT = 8080
SESSION_PORT = 8081
# The Mac's own Owner pass, apart from the Front desk's on Fly: nothing on the Mac is reachable from other machines.
OWNER_PASS = "on-the-mac"


def main() -> None:
    """Serves the Front desk at http://localhost:8080 and the Session address at http://localhost:8081 until stopped.
    Each session rents from a fake RunPod and hears nothing. Nothing is reachable from other machines."""
    # Warnings alone, so a session's entry for every Shared trip doesn't bury them.
    log_to_output(logging.WARNING)
    # One server on both ports, so one Ctrl-C stops both. Each port listens on both of the Mac's own addresses,
    # since Safari reaches localhost at the IPv6 one only.
    listening = [
        listen(address, family, port)
        for port in (FRONT_DESK_PORT, SESSION_PORT)
        for address, family in (("127.0.0.1", socket.AF_INET), ("::1", socket.AF_INET6))
    ]
    print(f"Open http://localhost:{FRONT_DESK_PORT}/#owner={OWNER_PASS} to try Voicewell. Ctrl-C stops it.")
    asyncio.run(_serve(listening))


async def _serve(listening: list[socket.socket]) -> None:
    """Serves the Front desk and its sessions on `listening` until stopped, or until a session fails, which stops it."""
    clock = SystemClock()
    runpod = FakeRunPod([Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")], clock)
    async with SessionsOnTheMac.running(runpod, f"http://localhost:{SESSION_PORT}") as sessions:
        renting = Renting(runpod, clock, Sessions(sessions, TODAY.memory_gb))
        desk = front_desk(renting, PHONE_PAGE_FILES, OWNER_PASS, packed_code(CHECKOUT))

        async def by_port(scope: Scope, receive: Receive, send: Send) -> None:
            app = desk if scope["server"][1] == FRONT_DESK_PORT else sessions
            await app(scope, receive, send)

        await uvicorn.Server(uvicorn.Config(by_port, lifespan="off")).serve(sockets=listening)


class SessionsOnTheMac:
    """Renting's Session GPUs on the Mac, each rented on `runpod`: each session runs inside this program and hears
    nothing, and once it ends, its GPU on `runpod` ends with it, as RunPod deletes a GPU whose program exits. Called as
    a web app, it is the Session address, which reaches the newest session, as the real one does, and refuses all that
    arrives before the first and once it has ended."""

    def __init__(self, runpod: RunPod, session_address: str, running: asyncio.TaskGroup) -> None:
        self.session_address = session_address
        self._runpod = runpod
        # Each session still running, until it ends: a session that fails fails the program, as a GPU's would.
        self._running = running
        self._sessions: set[asyncio.Task[None]] = set()
        # Every session on the Mac is one Group's, kept in memory while the Mac runs.
        self._voices = GroupVoices.kept_in_memory()
        # The newest session started is the one the Session address reaches. Before the first, an app with no routes
        # refuses whatever arrives.
        self._newest: ASGIApp = Starlette()

    @classmethod
    @contextlib.asynccontextmanager
    async def running(cls, runpod: RunPod, session_address: str) -> AsyncIterator["SessionsOnTheMac"]:
        """The Session GPUs on the Mac, while the block runs; a session's failure ends the block with it, and every
        session still running ends as the block does."""
        async with asyncio.TaskGroup() as running:
            sessions = cls(runpod, session_address, running)
            try:
                yield sessions
            finally:
                for session in sessions._sessions:
                    session.cancel()

    async def start(self, card: Card, group: str, shared_secret: str, stop_at: datetime) -> str | None:
        gpu = await self._runpod.rent_to_run(card, SESSION, "session-gpu", {}, stop_at, lambda _request: None)
        if gpu is None:
            return None
        # A session on the Mac never listens, so never translates.
        clock = SystemClock()
        session = session_gpu(
            shared_secret,
            FakeListener([], ("the Listener's fake",)),
            clock,
            self._voices,
            FakeTranslator(clock, delay=0),
            stop_at,
            shipped_config(),
        )
        self._newest = session.web_interface

        async def run_until_ended() -> None:
            await session.ended()
            if self._newest is session.web_interface:
                self._newest = Starlette()
            await self._runpod.end(gpu)

        running = self._running.create_task(run_until_ended())
        self._sessions.add(running)
        running.add_done_callback(self._sessions.discard)
        return gpu

    async def ask[Answer: DataclassInstance](
        self, front_desk_ask: FrontDeskAsk[Answer], shared_secret: str
    ) -> Answer | None:
        # A connection of its own per ask, so no ask depends on another or on the event loop of one before it.
        return await front_desk_ask.make(self.session_address, shared_secret, httpx2.AsyncHTTPTransport())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._newest(scope, receive, send)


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
