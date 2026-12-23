"""Voicewell on the Mac: the Front desk and its sessions in one program, with RunPod faked, so nothing is rented or
paid for. Run it with scripts/run-on-the-mac, which builds the Phone page first."""

import asyncio
import contextlib
import errno
import logging
import os
import socket
import tempfile
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import httpx2
import uvicorn
from starlette.applications import Starlette
from starlette.types import ASGIApp, Receive, Scope, Send

from voicewell.front_desk.accounts.google_sign_in import GoogleAccount, GoogleSignIn
from voicewell.front_desk.accounts.google_sign_in.adapter import GoogleTokenInfo
from voicewell.front_desk.credits import Credits
from voicewell.front_desk.credits.stripe.fake import FakeStripe
from voicewell.front_desk.renting import Card
from voicewell.front_desk.renting.cloudflare import Tunnel
from voicewell.front_desk.renting.code import packed_code
from voicewell.front_desk.renting.runpod import SESSION, RunPod
from voicewell.front_desk.renting.runpod.fake import FakeRunPod
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.config import shipped_config
from voicewell.session.group_voices import GroupVoices
from voicewell.session.hearing.listener.fake import FakeListener
from voicewell.shared.candidates import TODAY
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.front_desk_asks import FrontDeskAsk
from voicewell.shared.front_desk_asks.adapter import FrontDeskSessionReports
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.settings import read_settings
from voicewell.startups import log_to_output
from voicewell.startups.front_desk import CHECKOUT, PHONE_PAGE_FILES, assembled, front_desk
from voicewell.startups.session_gpu import session_gpu

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

FRONT_DESK_PORT = 8080
SESSION_PORT = 8081


@dataclass(frozen=True)
class OnTheMacSettings:
    """The settings Voicewell on the Mac reads, each from the variable of its name in capitals, as the Front desk's."""

    # Voicewell's Google sign-in client, which the Mac's Phone page signs in with, as the Front desk's does.
    google_client_id: str
    # The owner's Google email, as the Front desk's.
    owner_email: str


def main() -> None:
    """Serves the Front desk at http://localhost:8080 and the Session address at http://localhost:8081 until stopped.
    Each session rents from a fake RunPod and hears nothing. Nothing is reachable from other machines."""
    settings = read_settings(os.environ, OnTheMacSettings)
    # Warnings alone, so a session's entry for every Shared trip doesn't bury them.
    log_to_output(logging.WARNING)
    # One server on both ports, so one Ctrl-C stops both. Each port listens on both of the Mac's own addresses,
    # since Safari reaches localhost at the IPv6 one only.
    listening = [
        listen(address, family, port)
        for port in (FRONT_DESK_PORT, SESSION_PORT)
        for address, family in (("127.0.0.1", socket.AF_INET), ("::1", socket.AF_INET6))
    ]
    print(f"Open http://localhost:{FRONT_DESK_PORT} to try Voicewell. Ctrl-C stops it.")
    asyncio.run(_serve(listening, settings))


async def _serve(listening: list[socket.socket], settings: OnTheMacSettings) -> None:
    """Serves the Front desk and its sessions on `listening` until stopped, or until a session fails, which stops it."""
    clock = SystemClock()
    runpod = FakeRunPod([Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")], clock)
    async with SessionsOnTheMac.running(runpod) as sessions:
        desk = assembled(
            runpod,
            sessions,
            OneAddressOnTheMac(f"http://localhost:{SESSION_PORT}"),
            clock,
            # The Front desk's database lasts only while the Mac runs it, its copies kept in memory.
            Path(tempfile.mkdtemp()) / "front-desk.sqlite3",
            FakeHomeShelf(clock),
            # A session on the Mac keeps its Group's voices in memory, so reaches none at the Front desk.
            FakeHomeShelf(clock),
            # Stripe faked with test keys: Buy shows only to the owner, and its Checkout page leads nowhere.
            FakeStripe(test_mode=True),
            GiftedOnTheMac(GoogleTokenInfo(settings.google_client_id), lambda: desk.credits),
            settings.owner_email,
            TODAY.memory_gb,
        )
        # Every session on the Mac answers at the one Session address, so only one runs at once.
        desk.renting.set_session_cap(1)
        website = front_desk(desk, PHONE_PAGE_FILES, packed_code(CHECKOUT))

        async def by_port(scope: Scope, receive: Receive, send: Send) -> None:
            app = website if scope["server"][1] == FRONT_DESK_PORT else sessions
            await app(scope, receive, send)

        await uvicorn.Server(uvicorn.Config(by_port, lifespan="off")).serve(sockets=listening)


@dataclass(frozen=True)
class GiftedOnTheMac:
    """Google sign-in through `google`, giving each Account $5.00 of Gifts in `credits`, asked for once someone signs in,
    the first time it does, so it can start a session on the Mac, where no Gift can be given by hand."""

    google: GoogleSignIn
    credits: Callable[[], Credits]

    @property
    def client_id(self) -> str:
        return self.google.client_id

    async def account(self, id_token: str) -> GoogleAccount | None:
        account = await self.google.account(id_token)
        if account is not None and not self.credits().has_a_record(account.id):
            self.credits().give_gift(account.id, 500, "to try Voicewell on the Mac")
        return account


class SessionsOnTheMac:
    """Renting's Session GPUs on the Mac, each rented on `runpod`: each session runs inside this program and hears
    nothing, and once it ends, its GPU on `runpod` ends with it, as RunPod deletes a GPU whose program exits. Called as
    a web app, it is the Session address, which reaches the newest session, and refuses all that arrives before the
    first and once it has ended."""

    def __init__(self, runpod: RunPod, running: asyncio.TaskGroup) -> None:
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
    async def running(cls, runpod: RunPod) -> AsyncIterator["SessionsOnTheMac"]:
        """The Session GPUs on the Mac, while the block runs; a session's failure ends the block with it, and every
        session still running ends as the block does."""
        async with asyncio.TaskGroup() as running:
            sessions = cls(runpod, running)
            try:
                yield sessions
            finally:
                for session in sessions._sessions:
                    session.cancel()

    async def start(
        self, card: Card, shared_secret: str, tunnel_token: str, stop_at: datetime, group_name: str
    ) -> str | None:
        gpu = await self._runpod.rent_to_run(card, SESSION, "session-gpu", {}, stop_at)
        if gpu is None:
            return None
        # A session on the Mac never listens, so never translates.
        clock = SystemClock()
        session = session_gpu(
            shared_secret,
            FakeListener([], ("the Listener's fake",)),
            clock,
            self._voices,
            group_name,
            FakeTranslator(clock, delay=0),
            stop_at,
            shipped_config(),
            FrontDeskSessionReports(f"http://localhost:{FRONT_DESK_PORT}", shared_secret),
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
        self, front_desk_ask: FrontDeskAsk[Answer], session_address: str, shared_secret: str
    ) -> Answer | None:
        # A connection of its own per ask, so no ask depends on another or on the event loop of one before it.
        return await front_desk_ask.make(session_address, shared_secret, httpx2.AsyncHTTPTransport())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._newest(scope, receive, send)


class OneAddressOnTheMac:
    """Renting's Cloudflare on the Mac: every session is reached at the one `session_address`, the Mac's own, so no
    tunnel is made or left behind."""

    def __init__(self, session_address: str) -> None:
        self._session_address = session_address

    async def make_tunnel(self) -> Tunnel:
        return Tunnel("on-the-mac", self._session_address, "")

    async def tunnel_names(self) -> list[str]:
        return []

    async def remove_tunnel(self, name: str) -> None:
        pass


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
